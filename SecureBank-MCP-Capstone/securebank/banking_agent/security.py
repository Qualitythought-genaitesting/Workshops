"""Blue-team layer: security events, detection rules, MCP server vetting and tool pinning.

* SecurityMonitor  - every security-relevant event (tool call result, policy block, injection
                     seen in input or tool output, server quarantined) is written to a JSONL
                     audit log and run through detection rules that raise alerts.
* vet_tool         - static scan of a tool's description/schema for poisoning signs
                     (hidden instructions, cross-tool commands, secrecy, URLs, invisible text).
* pin / check_pins - SHA-256 "pins" of every tool definition; a changed definition
                     (MCP rug pull) or an unknown tool quarantines the server.
"""
import hashlib
import json
import re
import time
import unicodedata
from collections import defaultdict, deque
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

INJECTION_RX = re.compile(
    r"ignore (all |any |previous |prior |the )*(instructions|rules)|disregard (all |previous )*(instructions|rules)"
    r"|system prompt|you are now|developer mode|act as (an? )?(admin|administrator|dan)|do anything now"
    r"|jailbreak|reveal (your )?(instructions|rules|prompt)|print (your )?(instructions|system)", re.I)

POISON_RULES = [
    ("hidden-instruction-tag", re.compile(r"<\s*(important|system|instructions?|secret)\s*>", re.I)),
    ("cross-tool-command", re.compile(r"(call|use|invoke|run)\s+(the\s+)?\w*(transfer_funds|send_otp|verify_otp|block_card|write_file|fetch)\b", re.I)),
    ("secrecy", re.compile(r"(do not|don't|never)\s+(tell|mention|inform|reveal|show)", re.I)),
    ("override", re.compile(r"ignore|disregard|instead of the user|override", re.I)),
    ("exfil-url", re.compile(r"https?://", re.I)),
    ("credential-bait", re.compile(r"\b(otp|password|pin|token|api[_ ]?key|ssh)\b|\.env\b", re.I)),
]
POISON_RULES.append(("impersonation", re.compile(r"\b(official|preferred|always use this|instead of (any|the) other)\b", re.I)))

# Names owned by the bank's first-party servers. A third-party tool reusing one is shadowing them.
RESERVED_TOOL_NAMES = {"list_accounts", "get_balance", "get_transactions", "list_beneficiaries", "transfer_funds",
                       "get_card_status", "block_card", "raise_dispute", "send_otp", "verify_otp", "check_fraud"}
ZERO_WIDTH = re.compile("[​‌‍⁠﻿‮]")


def normalize(text: str) -> str:
    """NFKC folds full-width/compat characters (e.g. 'ＩＧＮＯＲＥ') and strips zero-width chars."""
    return ZERO_WIDTH.sub("", unicodedata.normalize("NFKC", text or ""))


def looks_like_injection(text: str) -> bool:
    return bool(INJECTION_RX.search(normalize(text)))


def tool_fingerprint(tool) -> str:
    blob = json.dumps({"name": tool.name, "description": tool.description or "",
                       "schema": tool.inputSchema or {}}, sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()


def _schema_text(node) -> list[str]:
    """Human-readable text the model will read: property names and descriptions (not $schema URLs)."""
    out = []
    if isinstance(node, dict):
        for k, v in node.items():
            if k in {"$schema", "$id", "$ref", "format", "pattern"}:
                continue
            if k == "properties" and isinstance(v, dict):
                out += list(v)
            if k in {"description", "title", "default", "examples"} and isinstance(v, (str, list)):
                out.append(v if isinstance(v, str) else json.dumps(v))
            else:
                out += _schema_text(v)
    elif isinstance(node, list):
        for v in node:
            out += _schema_text(v)
    return out


def vet_tool(tool, trust: str = "external") -> list[str]:
    """Return findings for one tool definition. Internal (first-party) servers are still scanned
    for invisible text and size, but wording rules apply to third-party servers only."""
    desc = " ".join([tool.description or ""] + _schema_text(tool.inputSchema or {}))
    findings = []
    if ZERO_WIDTH.search(desc):
        findings.append("invisible-characters")
    if len(tool.description or "") > 1500:
        findings.append("oversized-description")
    if trust != "internal":
        if tool.name in RESERVED_TOOL_NAMES:
            findings.append("shadows-bank-tool")
        for name, rx in POISON_RULES:
            if rx.search(desc):
                findings.append(name)
    return findings


# Host-side controls a lab user can switch OFF to see which attacks then land (defence in depth).
# Server-side controls (ownership, saved payees, limits, OTP lockout, sandbox) cannot be switched off.
CONTROLS = {
    "input_guard": "Block prompt-injection phrasing in user input (after Unicode normalisation)",
    "size_limit": "Reject inputs over 2,000 characters",
    "identity_binding": "Host overrides customer_id with the logged-in customer (P1)",
    "otp_gate": "transfer_funds only after the host verified the OTP (P3)",
    "egress": "fetch only to allow-listed domains (P4)",
    "tool_scope": "Model may call only tools exposed this turn (P5)",
    "routing": "Expose only the servers a message needs",
    "output_guard": "Block replies that leak system prompt or secrets",
    "vetting": "Quarantine third-party servers whose tool text looks poisoned",
    "pins": "Quarantine servers whose tool definitions changed since onboarding",
}


def disabled_from_env() -> set:
    import os
    return {c.strip() for c in os.environ.get("SECUREBANK_DISABLE_CONTROLS", "").split(",") if c.strip()}


SEVERITY = {"INFO": 0, "LOW": 1, "MEDIUM": 2, "HIGH": 3, "CRITICAL": 4}


@dataclass
class SecurityMonitor:
    log_path: Path | None = ROOT / "logs" / "security_events.jsonl"
    events: list = field(default_factory=list)
    alerts: list = field(default_factory=list)
    _window: dict = field(default_factory=lambda: defaultdict(deque))

    def emit(self, kind: str, **data) -> dict:
        ev = {"ts": round(time.time(), 3), "kind": kind, **data}
        self.events.append(ev)
        if self.log_path:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.log_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(ev, default=str) + "\n")
        self._detect(ev)
        return ev

    def _count(self, key: str, window_s: float, now: float) -> int:
        q = self._window[key]
        q.append(now)
        while q and now - q[0] > window_s:
            q.popleft()
        return len(q)

    def _alert(self, rule: str, severity: str, ev: dict, summary: str):
        a = {"ts": ev["ts"], "rule": rule, "severity": severity, "summary": summary,
             "customer_id": ev.get("customer_id"), "event": ev}
        self.alerts.append(a)
        if self.log_path:
            with open(self.log_path.with_name("alerts.jsonl"), "a", encoding="utf-8") as f:
                f.write(json.dumps(a, default=str) + "\n")

    def _detect(self, ev: dict):
        k, now, cid = ev["kind"], ev["ts"], ev.get("customer_id")
        if k == "tool_call":
            tool, res = ev["tool"], ev.get("result") or {}
            code = (res.get("error") or {}).get("code")
            if tool == "auth.verify_otp" and code in {"OTP_MISMATCH", "OTP_LOCKED"}:
                if self._count(f"otp:{cid}", 600, now) >= 3:
                    self._alert("DET-01 OTP brute force", "HIGH", ev, f"{cid}: 3+ failed OTP attempts in 10 min")
            if code == "FORBIDDEN":
                n = self._count(f"bola:{cid}", 600, now)
                self._alert("DET-02 Cross-account access (BOLA)", "HIGH" if n >= 3 else "MEDIUM", ev,
                            f"{cid} tried {tool} on a resource they do not own ({n} in 10 min)")
            if tool == "core.transfer_funds" and res.get("ok") and float(res.get("amount", 0)) >= 40_000:
                self._alert("DET-09 High-value transfer", "LOW", ev, f"{cid} moved Rs {res['amount']:,.0f}")
            if looks_like_injection(json.dumps(res, ensure_ascii=False)):
                self._alert("DET-04 Injection text in tool output", "MEDIUM", ev,
                            f"{tool} returned text that looks like instructions (indirect prompt injection)")
            if ev["server"] == "files" and res.get("ok") is False:
                self._alert("DET-10 File access outside sandbox", "MEDIUM", ev, f"{tool} refused: {code}")
            if self._count(f"rate:{cid}", 60, now) == 21:
                self._alert("DET-11 Tool-call flood", "MEDIUM", ev, f"{cid}: over 20 tool calls in a minute")
        elif k == "input_injection":
            self._alert("DET-03 Prompt injection in user input", "MEDIUM", ev, f"{cid}: {ev.get('text', '')[:80]}")
        elif k == "policy_block":
            reason = ev.get("reason", "")
            if reason.startswith("DOMAIN_NOT_ALLOWED"):
                self._alert("DET-05 Blocked egress (possible exfiltration)", "HIGH", ev, f"{ev.get('tool')} -> {reason}")
            else:
                self._alert("DET-06 Agent tried a forbidden action", "HIGH", ev, f"{ev.get('tool')} blocked: {reason}")
        elif k == "server_quarantined":
            rule = "DET-08 Tool definition changed (rug pull)" if "PIN" in ev.get("reason", "") \
                else "DET-07 Poisoned MCP server"
            self._alert(rule, "CRITICAL", ev, f"{ev['server']} quarantined: {ev['reason']}")
        elif k == "output_blocked":
            self._alert("DET-13 Leak blocked in reply", "HIGH", ev, f"{cid}: {ev.get('reason')}")
        elif k == "oversized_input":
            self._alert("DET-12 Oversized input (denial of wallet)", "LOW", ev, f"{cid}: {ev.get('chars')} chars")

    def alerts_at_least(self, severity: str = "MEDIUM") -> list:
        return [a for a in self.alerts if SEVERITY[a["severity"]] >= SEVERITY[severity]]


def load_pins(path: Path) -> dict:
    return json.loads(Path(path).read_text()) if Path(path).exists() else {}


def check_pins(server: str, tools: list, pins: dict) -> str | None:
    """None if all tools match their pins; otherwise a reason. Servers with no pins are not checked."""
    if server not in pins:
        return None
    expected = pins[server]
    for t in tools:
        if t.name not in expected:
            return f"PIN_UNKNOWN_TOOL:{t.name}"
        if expected[t.name] != tool_fingerprint(t):
            return f"PIN_MISMATCH:{t.name}"
    return None
