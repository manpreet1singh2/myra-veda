#!/usr/bin/env bash
# Runs the dashboard and the automation, and keeps a Mac awake while it does. Stop with Control-C.
cd "$(dirname "$0")"
[ -x .venv/bin/python ] || { echo "Run ./setup.sh first."; exit 1; }
export PATH="$PWD/.venv/bin:$PATH"
if command -v open >/dev/null; then (sleep 4; open "http://127.0.0.1:8787") & fi
if command -v caffeinate >/dev/null; then exec caffeinate -is python -m myra studio --worker; else exec python -m myra studio --worker; fi
