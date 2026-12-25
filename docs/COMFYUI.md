# ComfyUI

ComfyUI is the free program (GPL 3.0) that runs the open image and video models. The studio uses it for two jobs:

| Job | Model | Who should use it |
|---|---|---|
| **Real motion** in Reels: an approved photo becomes a few seconds of moving video | Wan 2.2 TI2V-5B | An NVIDIA card with 8 GB or more, or an Apple Silicon Mac with 32 GB of memory (24 GB may work, slowly) |
| **Photos** | FLUX.2 klein 4B | Linux PCs with an NVIDIA card (on Windows, inside WSL). On a Mac, mflux keeps making the photos: it is the same model and needs less memory |

## Install

```bash
./setup.sh              # the studio itself, if you have not run it yet
./setup_comfyui.sh      # ComfyUI, then the model files, then switches on what is ready
```

What the second command does:

1. Downloads ComfyUI **v0.50.0** from `https://github.com/Comfy-Org/ComfyUI` into `./comfyui` and checks it is the exact code the studio was tested with.
2. Installs its Python packages into `./.venv-comfy`, separate from the studio's. A few GB.
3. Shows each model set's licence and size, checks this computer can use it, and asks before downloading. On a Mac it offers the motion models; elsewhere photos and motion.
4. Starts ComfyUI once to see that it runs here, prints a report, and stops it.

Choose yourself with `./setup_comfyui.sh motion`, `./setup_comfyui.sh photos motion` or `./setup_comfyui.sh --no-models`.

After that there is nothing to start by hand. `./start.sh` starts ComfyUI when a job needs it and stops it when the studio stops. Its log is `var/comfyui.log`.

## How it is run

- **On this computer only.** It listens on `127.0.0.1`.
- **Paid nodes off.** ComfyUI ships "partner nodes" that call paid services. The studio starts it with `--offline`, which leaves them out. Checked on the real program: 723 node types loaded, none of them a partner node.
- **No custom nodes.** `--disable-all-custom-nodes`: only ComfyUI's own code runs.

## The model files

All Apache 2.0, free, no account. Sizes and checksums were read from each file's Hugging Face page on 24 December 2026 and are kept in `generation/comfyui_models.yaml`. After a download the studio compares every file with its checksum.

| Set | File | Size | From |
|---|---|---|---|
| motion | `wan2.2_ti2v_5B_fp16.safetensors` | 10.0 GB | `Comfy-Org/Wan_2.2_ComfyUI_Repackaged` |
| motion | `umt5_xxl_fp8_e4m3fn_scaled.safetensors` | 6.7 GB | same |
| motion | `wan2.2_vae.safetensors` | 1.4 GB | same |
| photos | `flux-2-klein-4b-fp8.safetensors` | 4.1 GB | `black-forest-labs/FLUX.2-klein-4b-fp8` |
| photos | `qwen_3_4b.safetensors` | 8.0 GB | `Comfy-Org/flux2-klein-4B` |
| photos | `flux2-vae.safetensors` | 0.3 GB | `Comfy-Org/flux2-klein-4B` |

Motion is 18.1 GB, photos 12.5 GB. The photo decoder (`flux2-vae`) is taken from the Apache-licensed repository on purpose: ComfyUI's own template links a copy inside the FLUX.2 dev repository, which carries a non-commercial licence tag.

## Real motion, and why it never holds a Reel up

A Reel is made from photos first. With motion on, its opening photo is then turned into a moving shot (`wan_shots_per_reel: 1`; raise it on a fast GPU). Each moving shot goes through the same face check as the film, and a shot whose face drifts is dropped in favour of its photo.

Motion is slow on a laptop, so it is treated as a bonus:

- A shot that takes longer than `wan_max_minutes` (45) is cancelled inside ComfyUI, and the photo is used.
- After a cancelled or failed shot, motion rests for `wan_rest_hours` (6). Reels meanwhile are made from photos.
- The studio measures how long a shot takes on this computer. A Reel whose posting time is closer than that is made from photos without trying.

So five Reels a day still go out whatever ComfyUI does. The System page shows whether motion is on, resting, and how long a shot takes here.

## Commands

| Command | What it does |
|---|---|
| `python -m myra comfy check` | Installed? Running? Which version? Every model file present and matching its checksum? Every node the graphs use available? |
| `python -m myra comfy fetch motion` (or `photos`) | Download one model set. Shows licence and size and asks first |
| `python -m myra comfy use motion` (or `photos`, `both`, `none`) | Switch what ComfyUI makes. Refused, with the reason, if it is not ready. The choice is saved in `config/local.yaml`, which belongs to this computer and is not committed |
| `python -m myra comfy start` / `stop` | Start or stop it by hand |

To use a ComfyUI you run yourself, set `comfyui.url` and `autostart: false` in `config/settings.yaml`. The studio then cannot switch its paid nodes off; start it with `--offline` yourself. One on another computer must also be reachable over https and be added to `config/allowed_hosts.yaml`, because the studio refuses any address that is not on that list.

## What was tested, and what was not

Tested on 24 December 2026 in the build workspace, with the real ComfyUI 0.50.0 running on its CPU:

- `./setup_comfyui.sh` end to end: download, code check, packages, a start by the studio, the report, a stop.
- Both graphs (`generation/flux2_klein_image.api.json` with 0 and 3 face references, `generation/wan22_ti2v_5b.api.json`) passed ComfyUI's own validation.
- The studio's side of the conversation with graphs that need no model: a picture uploaded, processed and fetched back; a 704×1280 film made by the same last three nodes as the motion graph, fetched back and read by the film maker; an overrunning job cancelled, with ComfyUI's queue empty afterwards; refusals turned into plain sentences.

Run those tests yourself against your own install: `COMFYUI_LIVE=http://127.0.0.1:8188 .venv/bin/python -m pytest tests/test_comfyui_live.py -v`.

**Not tested: any picture or film from the real models.** The workspace has no GPU and cannot reach Hugging Face, so no model file was downloaded there and nothing was generated. The download command, the checksums and the speed on your computer are all unproven until you run them. FLUX.2 klein through ComfyUI on an Apple GPU has not been tried at all, which is why Macs keep mflux for photos.

## Updating ComfyUI

ComfyUI changes weekly. The studio stays on the release it was tested with. To move: `COMFYUI_TAG=v0.51.0 ./setup_comfyui.sh --no-models`, then `python -m myra comfy check` and the live tests above. If a node the graphs use has changed, the check names it.
