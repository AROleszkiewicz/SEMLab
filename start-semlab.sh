#!/bin/sh
# Nanoveris Studio on macOS or Linux: first run creates .venv and installs the requirements (needs Python 3.11+).
#   ./start-semlab.sh            this computer only
#   ./start-semlab.sh --share    lab server on the network (set SEMLAB_USERS="name:password,..." first)
set -e
cd "$(dirname "$0")"
recent() { "$1" -c 'import sys; sys.exit(sys.version_info < (3, 11))' >/dev/null 2>&1; }
# An environment made by an older Python cannot be repaired by installing again: remove it.
if [ -e .venv ] && ! recent .venv/bin/python; then
  echo "Removing a private environment made with an unsupported Python..."
  rm -rf .venv
fi
if [ ! -x .venv/bin/python ]; then
  PY=
  for p in "$PYTHON" python3 python3.14 python3.13 python3.12 python3.11; do
    if [ -n "$p" ] && command -v "$p" >/dev/null 2>&1 && recent "$p"; then PY=$p; break; fi
  done
  if [ -z "$PY" ]; then
    echo "Nanoveris Studio needs Python 3.11 or newer, and this computer has none on its path."
    echo "Install the current Python from https://www.python.org/downloads/ and start Nanoveris again."
    exit 3
  fi
  echo "First start: creating a private Python environment with $("$PY" --version 2>&1)..."
  "$PY" -m venv .venv
fi
if ! cmp -s backend/requirements.txt .venv/semlab-requirements.txt; then
  echo "Installing Nanoveris components (about 700 MB, one to three minutes, needs internet access)..."
  if ! .venv/bin/python -m pip install --upgrade pip >.venv/install.log 2>&1 ||
     ! .venv/bin/python -m pip install --progress-bar off -r backend/requirements.txt >>.venv/install.log 2>&1; then
    echo "The installation failed. The last lines of .venv/install.log:"
    tail -n 12 .venv/install.log
    exit 4
  fi
  cp backend/requirements.txt .venv/semlab-requirements.txt
fi
exec .venv/bin/python backend/launch.py "$@"
