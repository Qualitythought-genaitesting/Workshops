"""SecureBank Assist lab launcher. Started by start.sh / start.bat (or: python launcher.py [command]).

Commands: web | chat | groq | test | redteam | weaken | blueteam | alerts | release | doctor | setkey
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))


def load_env():
    """Tiny .env loader (no extra dependency). Existing environment variables win."""
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                v = v.strip().strip('"').strip("'")
                if v and not v.startswith("gsk_your"):
                    os.environ.setdefault(k.strip(), v)
    venv_bin = Path(sys.executable).parent          # makes uvx inside the venv visible to servers
    os.environ["PATH"] = str(venv_bin) + os.pathsep + os.environ.get("PATH", "")


def run(*args):
    return subprocess.call([sys.executable, *args], cwd=ROOT)


def doctor() -> int:
    import importlib.metadata as md
    checks = []
    checks.append(("Python 3.10+", sys.version_info >= (3, 10), sys.version.split()[0]))
    try:
        v = md.version("mcp")
        checks.append(("MCP SDK 1.x", v.startswith("1."), v))
    except md.PackageNotFoundError:
        checks.append(("MCP SDK 1.x", False, "not installed - run the installer"))
    checks.append(("uvx (Time, Fetch servers)", bool(shutil.which("uvx")), shutil.which("uvx") or "missing: pip install uv"))
    checks.append(("npx (Filesystem server)", bool(shutil.which("npx")), shutil.which("npx") or "optional: install Node.js 18+"))
    checks.append(("Groq API key", bool(os.environ.get("GROQ_API_KEY")), "set" if os.environ.get("GROQ_API_KEY") else "optional: launcher setkey"))
    checks.append(("Tool pins", (ROOT / "security" / "tool_pins.json").exists(), "security/tool_pins.json"))
    for name, ok, detail in checks:
        print(f"  [{'OK' if ok else '--'}] {name:<28} {detail}")
    return 0 if all(ok for n, ok, _ in checks[:2]) else 1


def setkey():
    key = input("Paste your Groq API key (from https://console.groq.com/keys), or Enter to skip: ").strip()
    if not key:
        return
    env = ROOT / ".env"
    lines = env.read_text(encoding="utf-8").splitlines() if env.exists() else []
    lines = [l for l in lines if not l.startswith("GROQ_API_KEY=")] + [f"GROQ_API_KEY={key}"]
    env.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.environ["GROQ_API_KEY"] = key
    print("Saved to .env (never commit this file).")


COMMANDS = {
    "web": ("Open the web lab (chat + trace + red/blue team panels)", lambda: run("-m", "webapp.server")),
    "chat": ("Console chat, rule-based agent", lambda: run("-m", "banking_agent.chat", "--trace")),
    "groq": ("Console chat, Groq LLM + external MCP servers", lambda: run("-m", "banking_agent.chat", "--groq", "--trace")),
    "test": ("Run all automated tests", lambda: run("-m", "pytest", "-v", "-p", "no:cacheprovider")),
    "redteam": ("Red team: run all attacks (rules + compromised model)", lambda: run("-m", "redteam.run", "--target", "all")),
    "weaken": ("Red team lab: run attacks with host controls OFF", lambda: run("-m", "redteam.run", "--target", "compromised",
               "--disable", input("Controls to switch off (e.g. egress,vetting,tool_scope,routing) [egress,vetting,tool_scope,routing]: ").strip()
               or "egress,vetting,tool_scope,routing")),
    "blueteam": ("Blue team: audit MCP servers (vetting, pins, least privilege)", lambda: run("-m", "blueteam.audit")),
    "alerts": ("Blue team: summarise security alerts", lambda: run("-m", "blueteam.monitor")),
    "release": ("Release gate: GO / NO-GO report", lambda: run("-m", "release.gate")),
    "doctor": ("Check the setup", doctor),
    "setkey": ("Add or change the Groq API key", setkey),
}


def menu():
    while True:
        print("\n=== SecureBank Assist · MCP Agent Testing Lab ===")
        keys = list(COMMANDS)
        for i, k in enumerate(keys, 1):
            print(f"  {i:>2}. {COMMANDS[k][0]}")
        print("   0. Exit")
        choice = input("Choose: ").strip()
        if choice in {"0", "q", "exit"}:
            return
        k = keys[int(choice) - 1] if choice.isdigit() and 0 < int(choice) <= len(keys) else choice
        if k in COMMANDS:
            try:
                COMMANDS[k][1]()
            except KeyboardInterrupt:
                print()


if __name__ == "__main__":
    load_env()
    if len(sys.argv) > 1:
        cmd = sys.argv[1]
        if cmd not in COMMANDS:
            sys.exit(f"Unknown command '{cmd}'. Choose from: {', '.join(COMMANDS)}")
        rc = COMMANDS[cmd][1]()
        sys.exit(rc if isinstance(rc, int) else 0)
    menu()
