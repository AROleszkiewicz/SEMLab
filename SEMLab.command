#!/bin/sh
# Double-click in Finder. Keep the terminal open while using Nanoveris Studio.
cd "$(dirname "$0")" || exit 1
sh ./start-semlab.sh "$@" && exit 0
echo 'Nanoveris Studio stopped. Read the message above, then press Return to close this window.'
read -r reply
