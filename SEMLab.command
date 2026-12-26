#!/bin/sh
# Double-click in Finder. Keep the terminal open while using SEMLab.
cd "$(dirname "$0")" || exit 1
if ! command -v "${PYTHON:-python3}" >/dev/null 2>&1; then
  echo 'Install Python 3.11 or newer from python.org, then open SEMLab.command again.'
elif sh ./start-semlab.sh "$@"; then
  exit 0
fi
echo 'SEMLab stopped. Press Return to close this window.'
read -r reply
