#!/bin/sh
command -v python3 >/dev/null 2>&1 || { echo 'Python 3 was not found on this computer. Install Python 3 first, then run this again.'; exit 1; }
python3 "$(dirname "$0")/program/deploy_setup.py" "$@"
