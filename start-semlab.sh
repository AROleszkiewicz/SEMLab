#!/bin/sh
# SEMLab on macOS or Linux: first run creates .venv and installs the requirements (needs Python 3.10+).
#   ./start-semlab.sh            this computer only
#   ./start-semlab.sh --share    lab server on the network (set SEMLAB_USERS="name:password,..." first)
set -e
cd "$(dirname "$0")"
PY=${PYTHON:-python3}
if [ ! -x .venv/bin/python ]; then
  echo "First start: creating .venv (one minute)..."
  "$PY" -m venv .venv
fi
if [ ! -f .venv/.semlab-installed ] || [ backend/requirements.txt -nt .venv/.semlab-installed ]; then
  .venv/bin/python -m pip install -q --upgrade pip
  .venv/bin/python -m pip install -q -r backend/requirements.txt
  touch .venv/.semlab-installed
fi
exec .venv/bin/python backend/launch.py "$@"
