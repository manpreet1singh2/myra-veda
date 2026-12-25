# Myra Veda (working name)

A studio that runs a **fictional, AI-generated** Indian luxury lifestyle creator. It plans her days, makes her photos and films on your own computer, checks that every face is hers, and posts through the official Instagram and YouTube APIs. Running cost: ₹0.

## Where it stands

| | |
|---|---|
| **Built and tested** | Story planner, captions, face check, film assembly, publishing logic, dashboard, the link to ComfyUI. 82 automated tests pass, and 6 more passed against a real ComfyUI. The publish workflow is switched on in your GitHub repo, and its first run reached the real Instagram account |
| **Needs your computer** | Her face, her reference set and the sample photos and films. Nothing here could make them: the build machine had no GPU |
| **Needs you** | The accounts, the sign-ins and the choice of her face |
| **Decide first** | The name. "Myra Veda" is already an Indian beauty brand. See [docs/COMPLIANCE.md](docs/COMPLIANCE.md) |

## Start

```bash
brew install ffmpeg python@3.12
./setup.sh
./start.sh          # opens http://127.0.0.1:8787
```

Optional, for real motion in the films (and for photos on a Linux PC with an NVIDIA card): `./setup_comfyui.sh`. It installs [ComfyUI](docs/COMFYUI.md) next to the studio, offers the model files and switches on what is ready. The studio starts ComfyUI by itself after that.

1. **Name.** Keep it or change it: `.venv/bin/python -m myra rename "First Last"`.
2. **Identity**: press *Make 12 candidates*. The first run downloads the free image model, about 16 GB, so start it on a good connection.
3. Run a reverse image search on the face you like, so it doesn't resemble a real person. Then choose it. It is locked for good.
4. The studio then builds her reference set, sets the face-check pass marks and starts making posts. No command needed.
5. **Review**: check the face and hands on each post, then approve or regenerate.
6. Connect the accounts, and give photos a public address: [docs/CONNECT_ACCOUNTS.md](docs/CONNECT_ACCOUNTS.md).
7. **System**: *Go live* unlocks after 10 approved photos and 3 approved films that cover at least 3 looks, 2 kinds of light and 2 kinds of place.

The story begins on 1 January 2027 (`epoch` in `content/universe.yaml`).

## What it makes each day

A photo on the hour from 08:00 to 23:00 (16 a day), 5 Reels, 5 Stories, 1 carousel and 1 YouTube Short, plus one longer film on Sundays. The first Story of the day is her schedule. Nothing is posted before it happens in her day, and she is never in two places at once: a travel day starts where she slept, and a long journey is a night flight.

Each Reel also gets a track from Instagram's own audio library: the studio searches it for Punjabi tracks first, then takes what is trending, and Instagram attaches the track when the Reel is created. If Instagram offers none, the Reel keeps its own soft sound.

There are 20 formats, from morning diaries to hotel concepts and window-shopping notes. Captions come from a written library; a Groq key or a local model can reword them, and every rewording passes the same checks.

Headlines from the fashion feeds steer the coming week: they tilt her schedule, pick the Reel that fits and add one original line to its caption. A product is mentioned only after its official page has been verified, and it is never drawn.

## Where things are

| Folder | What it holds |
|---|---|
| `identity/` | Character profile, master face, references, face-check results |
| `brand/` | Design guide, fonts, bio, 16 finished assets |
| `content/` | Her fictional world and the 30-day calendar (842 posts) |
| `destinations/`, `fashion/`, `rss/` | 41 places with 8 or more ideas each, 32 looks, brand sources, feeds |
| `generation/` | ComfyUI workflows for photos and motion, and the list of model files with their sizes, licences and checksums |
| `automation/` | Four n8n workflows; the GitHub publishing job |
| `myra/` | The program: planner, captions, face gate, video, ComfyUI, Reel audio, publishing, dashboard |
| `comfyui/`, `.venv-comfy/` | ComfyUI itself, once `./setup_comfyui.sh` has run. Not committed |
| `models/` | The two small face-check models, fetched by `./setup.sh` |
| `database/`, `config/`, `tests/`, `docs/` | Schema, settings, tests, guides |

`./start.sh` runs all the automation by itself. n8n is optional: import the four files, add one *Header Auth* credential (`X-Myra-Token` = `DASHBOARD_TOKEN` from `.env`), then run `python -m myra studio` without `--worker`.

## Read next

- [Handover](docs/HANDOVER.md): every deliverable, its status, and what is left
- [Test results](docs/TEST_RESULTS.md): what was proven, and what wasn't
- [Disclosure, rules and the name](docs/COMPLIANCE.md)
- [Limits and cost](docs/LIMITS_AND_COST.md)
- [ComfyUI](docs/COMFYUI.md): real motion, model files, what was tested
- [Publishing from GitHub](docs/GITHUB_PUBLISHING.md): so posts go out while the laptop sleeps
- [Tool check](docs/TOOL_EVALUATION.md) and [maintenance](docs/MAINTENANCE.md)
