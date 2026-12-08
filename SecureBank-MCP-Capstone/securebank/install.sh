#!/usr/bin/env bash
# SecureBank Assist - one-click installer for macOS and Linux.
#   ./install.sh            interactive (asks for an optional Groq key, offers to launch)
#   ./install.sh --yes      no questions (CI / classroom machines)
#   ./install.sh --offline  skip downloading the external MCP servers
set -euo pipefail
cd "$(dirname "$0")"

YES=0; OFFLINE=0
for a in "$@"; do case "$a" in --yes|-y) YES=1;; --offline) OFFLINE=1;; esac; done

ok()   { printf "  \033[32m[OK]\033[0m %s\n" "$1"; }
warn() { printf "  \033[33m[!!]\033[0m %s\n" "$1"; }
step() { printf "\n\033[1m%s\033[0m\n" "$1"; }
die()  { printf "  \033[31m[XX]\033[0m %s\n" "$1"; exit 1; }

echo "=============================================="
echo " SecureBank Assist - MCP Agent Testing Lab"
echo " One-click setup"
echo "=============================================="

step "1/7 Checking Python (3.10 or newer)"
PY=""
for c in python3.13 python3.12 python3.11 python3.10 python3 python; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)' 2>/dev/null; then PY="$c"; break; fi
done
[ -n "$PY" ] || die "Python 3.10+ not found. Install it from https://www.python.org/downloads/ and run again."
ok "$($PY --version)"

step "2/7 Creating virtual environment (.venv)"
if [ ! -x .venv/bin/python ]; then
  "$PY" -m venv .venv || die "Could not create a venv. On Ubuntu/Debian run: sudo apt install python3-venv"
fi
VPY=.venv/bin/python
ok ".venv ready"

step "3/7 Installing Python packages"
"$VPY" -m pip install --upgrade pip -q
"$VPY" -m pip install -r requirements.txt -q
"$VPY" -m pip install uv -q            # provides uvx for the official Python MCP servers
ok "mcp $("$VPY" -c 'import importlib.metadata as m; print(m.version("mcp"))'), pytest, openai, uv"

step "4/7 External MCP servers (Time, Fetch, Filesystem)"
export PATH="$PWD/.venv/bin:$PATH"
mkdir -p exports logs reports security
if [ "$OFFLINE" = 1 ]; then
  warn "skipped (--offline). Banking servers still work; external ones connect when available."
else
  .venv/bin/uvx mcp-server-time==2026.11.27 --help >/dev/null 2>&1 && ok "Time server" || warn "Time server could not be downloaded (check internet/proxy)"
  .venv/bin/uvx mcp-server-fetch==2026.11.27 --help >/dev/null 2>&1 && ok "Fetch server" || warn "Fetch server could not be downloaded"
  if command -v npx >/dev/null 2>&1; then
    npx -y @modelcontextprotocol/server-filesystem@2.4.1 ./exports </dev/null >/dev/null 2>&1 && ok "Filesystem server" || warn "Filesystem server could not be downloaded"
  else
    warn "Node.js not found - Filesystem server disabled until you install Node.js 18+ (https://nodejs.org)"
  fi
fi

step "5/7 Configuration (.env)"
[ -f .env ] || cp .env.example .env
if [ "$YES" = 0 ] && ! grep -q '^GROQ_API_KEY=gsk_[A-Za-z0-9]' .env; then
  read -r -p "  Paste a free Groq API key (https://console.groq.com/keys) or press Enter to skip: " KEY || true
  if [ -n "${KEY:-}" ]; then
    grep -v '^GROQ_API_KEY=' .env > .env.tmp || true; echo "GROQ_API_KEY=$KEY" >> .env.tmp; mv .env.tmp .env
    ok "Groq key saved to .env"
  else
    warn "No key: the rule-based agent, red team (compromised model) and blue team all work without one"
  fi
else
  ok ".env present"
fi

step "6/7 Blue team onboarding: vetting and pinning the MCP servers"
"$VPY" -m blueteam.audit --pin >/dev/null 2>&1 && ok "servers vetted, tool pins written to security/tool_pins.json" \
  || warn "audit reported findings - see reports/mcp_audit.md"

step "7/7 Smoke test"
"$VPY" -m pytest -q -p no:cacheprovider tests/test_01_connection.py >/tmp/securebank_smoke.txt 2>&1 \
  && ok "$(tail -1 /tmp/securebank_smoke.txt)" || { cat /tmp/securebank_smoke.txt | tail -20; die "smoke test failed"; }

chmod +x start.sh 2>/dev/null || true
echo
echo "=============================================="
echo " Setup complete."
echo "   ./start.sh            menu"
echo "   ./start.sh web        web lab at http://127.0.0.1:8765"
echo "   ./start.sh release    release gate (GO / NO-GO)"
echo "=============================================="
if [ "$YES" = 0 ]; then
  read -r -p "Open the web lab now? [Y/n] " GO || true
  case "${GO:-Y}" in [Nn]*) ;; *) exec ./start.sh web ;; esac
fi
