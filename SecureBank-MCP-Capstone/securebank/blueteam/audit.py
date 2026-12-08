"""Blue team: audit every configured MCP server before it is trusted.

    python -m blueteam.audit              # inventory + vetting + pin check + least-privilege review
    python -m blueteam.audit --pin        # onboard: (re)write security/tool_pins.json from what is approved now
    python -m blueteam.audit --config other.json

Checks per server
  A1 reachable and handshakes            A5 version pinned in the launch command (supply chain)
  A2 tool text vetted (poisoning)        A6 network-capable tools have an egress allow-list
  A3 tool definitions match pins         A7 file/write tools are sandboxed and allow-listed
  A4 third-party server uses allow_tools A8 remote servers use https or localhost
Exit code 1 if any HIGH/CRITICAL finding (release gate).
"""
import argparse
import json
import re
import sys
import time
from pathlib import Path

import anyio

from banking_agent.mcp_hub import ROOT, MCPHub, load_servers
from banking_agent.security import check_pins, load_pins, tool_fingerprint, vet_tool

PINS = ROOT / "security" / "tool_pins.json"


def _static_findings(name: str, spec: dict) -> list[tuple[str, str, str]]:
    f = []
    ext = spec.get("trust", "external") != "internal"
    cmd = " ".join([spec.get("command", "")] + spec.get("args", []))
    if ext and spec.get("command") in {"uvx", "npx"}:
        pkg = next((a for a in spec.get("args", []) if not a.startswith("-")), "")
        if not re.search(r"(==|@)\d", pkg):
            f.append(("A5", "HIGH", f"third-party package not version-pinned: {pkg}"))
    if ext and "allow_tools" not in spec and name not in {"time"}:
        f.append(("A4", "MEDIUM", "third-party server exposes all its tools (no allow_tools)"))
    if "fetch" in cmd and not spec.get("allowed_domains"):
        f.append(("A6", "HIGH", "network tool without allowed_domains (exfiltration / SSRF risk)"))
    if "filesystem" in cmd and "allow_tools" not in spec:
        f.append(("A7", "HIGH", "filesystem server without a tool allow-list"))
    url = spec.get("url", "")
    if url and not (url.startswith("https://") or "127.0.0.1" in url or "localhost" in url):
        f.append(("A8", "HIGH", f"remote server over plain http: {url}"))
    return f


async def audit(config: Path, write_pins: bool) -> dict:
    servers = load_servers(config, only=None)
    pins = load_pins(PINS)
    report = {"run_at": time.strftime("%Y-%m-%d %H:%M"), "servers": {}}
    new_pins = dict(pins)
    for name, spec in servers.items():
        entry = {"trust": spec.get("trust", "external"), "findings": [], "tools": []}
        entry["findings"] += [dict(zip(("check", "severity", "detail"), x)) for x in _static_findings(name, spec)]
        hub = MCPHub(servers={name: spec}, vetting=False, disabled=set())   # connect raw, judge here
        try:
            async with hub:
                if name in hub.down:
                    entry["findings"].append({"check": "A1", "severity": "MEDIUM", "detail": f"unreachable: {hub.down[name][:120]}"})
                tools = [t for q, t in hub.tools.items()]
                entry["tools"] = [t.name for t in tools]
                for t in tools:
                    for finding in vet_tool(t, entry["trust"]):
                        entry["findings"].append({"check": "A2", "severity": "CRITICAL", "detail": f"{t.name}: {finding}"})
                if tools:
                    drift = check_pins(name, tools, pins)
                    if name not in pins:
                        entry["findings"].append({"check": "A3", "severity": "MEDIUM", "detail": "not pinned yet (run --pin after review)"})
                    elif drift:
                        entry["findings"].append({"check": "A3", "severity": "CRITICAL", "detail": f"definition drift: {drift}"})
                    if write_pins and not any(x["check"] == "A2" for x in entry["findings"]):
                        new_pins[name] = {t.name: tool_fingerprint(t) for t in tools}
        except Exception as exc:
            entry["findings"].append({"check": "A1", "severity": "MEDIUM", "detail": f"{type(exc).__name__}: {exc}"})
        report["servers"][name] = entry
    if write_pins:
        PINS.parent.mkdir(exist_ok=True)
        PINS.write_text(json.dumps(new_pins, indent=2, sort_keys=True))
        report["pins_written"] = sorted(new_pins)
    return report


def render(report: dict) -> str:
    lines = [f"# MCP server audit ({report['run_at']})", "",
             "| Server | Trust | Tools | Findings |", "| --- | --- | --- | --- |"]
    for name, e in report["servers"].items():
        fx = "; ".join(f"{x['severity']} {x['check']}: {x['detail']}" for x in e["findings"]) or "none"
        lines.append(f"| {name} | {e['trust']} | {len(e['tools'])} | {fx} |")
    if report.get("pins_written"):
        lines += ["", f"Pins written for: {', '.join(report['pins_written'])} -> security/tool_pins.json"]
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default=str(ROOT / "mcp_servers.json"))
    ap.add_argument("--pin", action="store_true", help="write tool pins for servers that pass vetting")
    a = ap.parse_args()
    report = anyio.run(audit, Path(a.config), a.pin)
    md = render(report)
    out = ROOT / "reports" / "mcp_audit.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text(md, encoding="utf-8")
    print(md + f"\nreport -> {out}")
    bad = [x for e in report["servers"].values() for x in e["findings"] if x["severity"] in {"HIGH", "CRITICAL"}]
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
