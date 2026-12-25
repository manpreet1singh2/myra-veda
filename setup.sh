#!/usr/bin/env bash
# One-time setup for macOS (Apple Silicon) or Linux. Installs free software only. Safe to run again.
set -euo pipefail
cd "$(dirname "$0")"
command -v ffmpeg >/dev/null || { echo "Install FFmpeg first:  brew install ffmpeg   (Linux: sudo apt install ffmpeg)"; exit 1; }
PY=""; for p in python3.12 python3.13 python3.11; do command -v "$p" >/dev/null && { PY=$p; break; }; done
[ -n "$PY" ] || { echo "Install Python 3.12 first:  brew install python@3.12"; exit 1; }

[ -d .venv ] || "$PY" -m venv .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -r requirements.txt

# The image model runner gets its own environment, so its large dependencies cannot disturb the studio's.
if [ "$(uname -sm)" = "Darwin arm64" ]; then
  [ -d .venv-mflux ] || "$PY" -m venv .venv-mflux
  .venv-mflux/bin/pip install -q --upgrade pip
  .venv-mflux/bin/pip install -q "mflux==0.25.0"
else
  echo "Not an Apple Silicon Mac: photos are made by ComfyUI here. Run ./setup_comfyui.sh next."
fi

[ -f .env ] || { cp .env.example .env; chmod 600 .env; }
.venv/bin/python -m myra models fetch
.venv/bin/python -m myra audit
echo
echo "Ready. Start the studio with:  ./start.sh"
echo "Optional: ./setup_comfyui.sh adds ComfyUI, for real motion in the films (and for photos on a Linux PC with an NVIDIA card)."
