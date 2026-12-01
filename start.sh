#!/usr/bin/env bash
# DorkLab launcher for Linux and macOS.
set -e
cd "$(dirname "$0")"
PY=python3
command -v $PY >/dev/null 2>&1 || PY=python
$PY -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" || { echo "Python 3.10 or newer is required."; exit 1; }
[ -x venv/bin/python ] || { echo "[1/3] Creating the virtual environment..."; $PY -m venv venv; }
echo "[2/3] Checking packages..."
venv/bin/python -m pip install --disable-pip-version-check -q -r requirements.txt
if [ ! -f instance/dorklab.db ]; then echo "[3/3] Creating the database and demo account..."; venv/bin/python seed.py --demo; fi
DORKLAB_OPEN_BROWSER=1 venv/bin/python app.py
