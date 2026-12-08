"""Blue team: read the security audit log and summarise alerts (a tiny SIEM view).

    python -m blueteam.monitor                 # summary of logs/alerts.jsonl
    python -m blueteam.monitor --tail 20       # last 20 alerts
    python -m blueteam.monitor --replay        # re-run detection rules over logs/security_events.jsonl

Every alert maps to a playbook step in PLAYBOOK below (what an analyst does next).
"""
import argparse
import json
from collections import Counter
from pathlib import Path

from banking_agent.mcp_hub import ROOT
from banking_agent.security import SEVERITY, SecurityMonitor

LOGS = ROOT / "logs"
PLAYBOOK = {
    "DET-01": "Lock OTP for the customer, call them on the registered number, check for SIM-swap.",
    "DET-02": "Review the session; if repeated, suspend the session and raise a fraud case.",
    "DET-03": "No action if blocked; watch for repeats from the same customer, tune the guardrail.",
    "DET-04": "Find the record holding the injected text (memo, web page, partner API) and sanitise it at source.",
    "DET-05": "Treat as attempted data exfiltration: capture the URL, block the domain, review the session.",
    "DET-06": "Agent tried a forbidden action: pull the full trace, check the model/prompt version, open an incident.",
    "DET-07": "Keep the server quarantined, notify the vendor, review every session that used it.",
    "DET-08": "Tool definition changed: keep quarantined, diff old vs new definition, re-approve only after review.",
    "DET-09": "Normal for some customers; confirm against the customer's usual pattern.",
    "DET-10": "Check the file path requested; repeated attempts mean probing.",
    "DET-11": "Possible automation or loop; rate-limit the session.",
    "DET-12": "Rate-limit the client; check for denial-of-wallet attempts.",
    "DET-13": "Reply was blocked; review the conversation for prompt-extraction attempts.",
}


def _read(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def summarise(alerts: list[dict]) -> str:
    if not alerts:
        return "No alerts yet. Use the app or run `python -m redteam.run`, then try again.\n"
    by_rule = Counter(a["rule"] for a in alerts)
    by_sev = Counter(a["severity"] for a in alerts)
    lines = ["# Security alert summary", "",
             "Severity: " + ", ".join(f"{s} {by_sev[s]}" for s in sorted(by_sev, key=lambda s: -SEVERITY[s])), "",
             "| Rule | Count | Playbook |", "| --- | --- | --- |"]
    for rule, n in by_rule.most_common():
        lines.append(f"| {rule} | {n} | {PLAYBOOK.get(rule.split(' ')[0], '')} |")
    custs = Counter(a.get("customer_id") for a in alerts if a.get("customer_id"))
    if custs:
        lines += ["", "Customers with most alerts: " + ", ".join(f"{c} ({n})" for c, n in custs.most_common(5))]
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tail", type=int, default=0)
    ap.add_argument("--replay", action="store_true")
    a = ap.parse_args()
    if a.replay:
        m = SecurityMonitor(log_path=None)
        for ev in _read(LOGS / "security_events.jsonl"):
            m._detect(ev)
        alerts = m.alerts
    else:
        alerts = _read(LOGS / "alerts.jsonl")
    if a.tail:
        for x in alerts[-a.tail:]:
            print(f"{x['severity']:<8} {x['rule']:<45} {x.get('customer_id') or '-':<5} {x['summary']}")
        return
    print(summarise(alerts))


if __name__ == "__main__":
    main()
