#!/usr/bin/env bash
# Sets ScrapeDesk up the first time, then starts it.
set -e
cd "$(dirname "$0")"
PYTHON=$(command -v python3 || command -v python || true)
if [ -z "$PYTHON" ] || ! "$PYTHON" -c 'import sys; sys.exit(sys.version_info < (3, 11))'; then
  echo "Please install Python 3.11 or newer from https://www.python.org/downloads/"
  exit 1
fi
exec "$PYTHON" launch.py
