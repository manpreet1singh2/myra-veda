#!/usr/bin/env bash
# Installs ComfyUI (https://github.com/Comfy-Org/ComfyUI, GPL 3.0, free) next to the studio: the code in ./comfyui, its
# Python packages in ./.venv-comfy. Then offers the model files and switches on what is ready. Safe to run again.
# Nothing here costs money or needs an account.
#
#   ./setup_comfyui.sh                  install; on a Mac offer the motion models, elsewhere photos and motion
#   ./setup_comfyui.sh photos motion    say which model sets yourself
#   ./setup_comfyui.sh --no-models      install ComfyUI only
#
# The studio starts ComfyUI itself when a job needs it: on this computer only, with the paid partner nodes off and no
# custom nodes. Its log is var/comfyui.log.
set -euo pipefail
cd "$(dirname "$0")"
REPO=https://github.com/Comfy-Org/ComfyUI.git
TAG=${COMFYUI_TAG:-v0.50.0}
COMMIT=908b255d84823bcd8449ce149bdd1ef3706a6490      # what v0.50.0 was when the studio's graphs were validated against it

[ -x .venv/bin/python ] || { echo "Run ./setup.sh first."; exit 1; }
command -v git >/dev/null || { echo "Install git first."; exit 1; }
PY=""; for p in python3.12 python3.13 python3.14; do command -v "$p" >/dev/null && { PY=$p; break; }; done
[ -n "$PY" ] || { echo "ComfyUI needs Python 3.12 or newer:  brew install python@3.12"; exit 1; }

echo "ComfyUI $TAG from $REPO"
if [ ! -d comfyui/.git ]; then
  [ ! -e comfyui ] || { echo "./comfyui exists but is not a ComfyUI checkout. Move it away and run this again."; exit 1; }
  git -c advice.detachedHead=false clone --quiet --depth 1 --branch "$TAG" "$REPO" comfyui
else
  git -C comfyui fetch --quiet --depth 1 origin "refs/tags/$TAG:refs/tags/$TAG"
  git -C comfyui -c advice.detachedHead=false checkout --quiet "$TAG"
fi
HAVE=$(git -C comfyui rev-parse HEAD)
if [ "$TAG" = "v0.50.0" ] && [ "$HAVE" != "$COMMIT" ]; then
  echo "GitHub's $TAG is not the code the studio was validated with (got $HAVE). Stopping, so nothing unexpected is installed."; exit 1
fi
[ "$TAG" = "v0.50.0" ] || echo "Note: $TAG is not the release the studio's graphs were validated with (v0.50.0). Run 'python -m myra comfy check' afterwards."

[ -d .venv-comfy ] || "$PY" -m venv .venv-comfy
.venv-comfy/bin/pip install -q --upgrade pip
if command -v nvidia-smi >/dev/null 2>&1; then
  # ComfyUI's own instruction for NVIDIA cards (docs/installation.md)
  .venv-comfy/bin/pip install -q torch torchvision torchaudio --extra-index-url https://download.pytorch.org/whl/cu130
fi
echo "Installing ComfyUI's Python packages (a few GB the first time) ..."
.venv-comfy/bin/pip install -q -r comfyui/requirements.txt

SETS=(); MODELS=1
for a in "$@"; do
  case "$a" in
    photos|motion) SETS+=("$a") ;;
    --no-models) MODELS=0 ;;
    *) echo "Unknown option: $a  (photos, motion or --no-models)"; exit 1 ;;
  esac
done
if [ "$MODELS" = 1 ] && [ ${#SETS[@]} -eq 0 ]; then
  if [ "$(uname -sm)" = "Darwin arm64" ]; then SETS=(motion); else SETS=(photos motion); fi     # on a Mac, mflux keeps making the photos
fi
if [ "$MODELS" = 1 ]; then
  for s in "${SETS[@]}"; do
    if .venv/bin/python -m myra comfy fetch "$s"; then
      .venv/bin/python -m myra comfy use "$s" || echo "ComfyUI was not switched on for $s. The reason is above."
    else
      echo "The $s models were not downloaded. The reason is above; the studio keeps working as before."
    fi
  done
fi
echo
echo "Starting ComfyUI once to see that it runs on this computer ..."
if ! .venv/bin/python -m myra comfy start; then
  echo "ComfyUI is installed but did not start. Its own words are in var/comfyui.log."; exit 1
fi
.venv/bin/python -m myra comfy check
.venv/bin/python -m myra comfy stop >/dev/null 2>&1 || true
echo
echo "ComfyUI is installed and starts. ./start.sh starts it whenever a job needs it."
echo "Model files later:      .venv/bin/python -m myra comfy fetch motion     (or photos)"
echo "Switch what it makes:   .venv/bin/python -m myra comfy use motion       (photos, both or none)"
