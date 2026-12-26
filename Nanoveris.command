#!/bin/sh
cd "$(dirname "$0")" || exit 1
echo 'Nanoveris Studio | Keep this window open while using the microscope workspace.'
exec sh ./SEMLab.command "$@"
