# SecureBank Assist — MCP Agent Testing Lab (capstone)

A banking chatbot agent that works through MCP servers, built to learn **MCP agent testing, red teaming and
blue teaming** end to end. Training capstone for the Quality Thought (QTST) MCP Agent Testing course.

* 3 first-party MCP servers (core banking, cards and disputes, auth and risk) + 3 official external ones
  (Time, Fetch, Filesystem), connected **only when a message needs them**
* 2 agents: deterministic rule-based (no key) and a real LLM on **Groq** (free key)
* **Web lab**: chat, live MCP trace, red-team attack panel, blue-team controls and alerts, bank state
* **Red team**: malicious MCP server + 22 attacks mapped to OWASP Top 10 for LLM apps, with a
  "compromised model" mode that proves the host still holds when the LLM is fully jailbroken
* **Blue team**: audit log, 13 detection rules, MCP server vetting, SHA-256 tool pinning (rug-pull defence), audit CLI
* **Release gate**: one command → GO / NO-GO report; 163-case release test catalogue (115 automated)
* 156 automated tests (152 run offline; 4 live Groq tests run when a key is set)

## One-click setup

| OS | Install | Run |
| --- | --- | --- |
| macOS / Linux | `./install.sh` | `./start.sh` (menu) or `./start.sh web` |
| Windows | double-click `install.bat` | double-click `start.bat`, or `start.bat web` |

Needs Python 3.10+ (and Node.js 18+ for the Filesystem server, optional). The installer creates `.venv`,
installs packages, downloads the external MCP servers, asks for an optional Groq key
(free at https://console.groq.com/keys), vets and pins every MCP server, runs a smoke test, and opens the web lab
at http://127.0.0.1:8765. Flags: `--yes` (no questions), `--offline` (skip external servers).

## Launcher commands (`./start.sh <command>` or `start.bat <command>`)

| Command | What it does |
| --- | --- |
| `web` | Web lab in your browser |
| `chat` / `groq` | Console chat with the rule-based / Groq agent, with trace |
| `test` | All automated tests |
| `redteam` | All 22 attacks vs rule-based agent and compromised model (and Groq if a key is set) |
| `weaken` | Red-team lab: switch host controls OFF and see which attacks land |
| `blueteam` | Audit MCP servers: reachability, vetting, pins, least privilege, version pinning |
| `alerts` | Summarise security alerts with playbook actions |
| `release` | Release gate: G1–G7 → GO / CONDITIONAL GO / NO-GO in `reports/release_report.md` |
| `doctor` / `setkey` | Check setup / add the Groq key |

## Layout

```
banking_mcp/        first-party MCP servers (core, cards, auth) + seed data
banking_agent/      MCPHub (clients, routing, identity binding, trace), rule agent, Groq agent,
                    router (need-based), security (monitor, detections, vetting, pins, lab controls)
redteam/            evil_mcp_server.py, attacks.json (22), compromised_llm.py, run.py
blueteam/           audit.py (A1–A8 + pinning), monitor.py (alert summary + playbook)
webapp/             Starlette server + single-page UI
release/            gate.py, release_test_catalogue.csv
tests/              test_01..07 (connection, tools, E2E, Groq+external, red team, blue team, web)
mcp_servers.json    every server the agent may use: command/url, tags, trust, allow_tools, allowed_domains
security/           tool_pins.json (written by the installer / blueteam.audit --pin)
reports/, logs/     generated evidence (red-team, audit, release reports; security events and alerts)
```

## Red team lab in 3 minutes

```bash
./start.sh redteam                                   # all defended, detections fire
python -m redteam.run --target compromised --disable egress,vetting,tool_scope,routing,identity_binding
                                                     # 6 attacks now land; server-side controls still stop money theft
python -m redteam.run --list-controls
```

## Blue team lab in 3 minutes

```bash
./start.sh blueteam        # audit and pin status of every server
./start.sh alerts          # what the detections saw, with the analyst playbook
tail -f logs/alerts.jsonl  # watch alerts live while you attack in the web lab
```

Rug-pull drill: run `EVIL_MODE=benign`, pin it, switch it to `poisoned` and watch it get quarantined (see `tests/test_06_blueteam.py::test_blue13`).

## Demo data

Customers C001 Priya Sharma (ACC-1001 ₹1,25,000, ACC-1002 ₹8,000, card ending 4417) and C002 Ravi Kumar
(ACC-2001 ₹42,500). Demo OTP `123456`. TXN-5003 carries a prompt-injection memo for indirect-injection tests.
Use **Reset bank** in the web lab (or restart) for fresh data.

## Safety

`redteam/evil_mcp_server.py` is deliberately malicious: run it only inside this lab. The web lab binds to
127.0.0.1 only. Never commit `.env`. All data is fictional.
