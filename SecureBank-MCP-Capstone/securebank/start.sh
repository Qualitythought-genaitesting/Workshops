#!/usr/bin/env bash
# SecureBank Assist launcher:  ./start.sh  (menu)  or  ./start.sh web|chat|groq|test|redteam|weaken|blueteam|alerts|release|doctor|setkey
cd "$(dirname "$0")"
[ -x .venv/bin/python ] || { echo "Not installed yet. Run ./install.sh first."; exit 1; }
export PATH="$PWD/.venv/bin:$PATH"
exec .venv/bin/python launcher.py "$@"
