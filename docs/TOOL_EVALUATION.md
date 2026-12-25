# Phase 1: hardware audit and free-tool check

## Hardware

Run `python -m myra audit` on the computer that will make the pictures. It reports the chip, memory, free disk and what that machine can do.

| Machine | Result |
|---|---|
| The cloud workspace this was built in | 2 CPU cores, 7.8 GB memory, no GPU. Enough for planning, the face gate, film assembly and tests. Not enough to generate photos |
| Your Mac | Not audited: it has not been reachable from this workspace |

Rules of thumb used by the audit: about 16 GB of memory for photos, 24 to 32 GB for generated motion, and 25 GB of free disk (the image model alone is a 16 GB download).

## Tools

"Run here" means it was executed in the build workspace. "Read" means its licence, options and file formats were checked from the package or its documentation, but it has not been run.

| Tool | Job | Licence | Cost | Decision | Checked |
|---|---|---|---|---|---|
| FLUX.2 klein 4B | Photos, with reference images holding the face | Apache 2.0 | Free | Chosen | Read |
| mflux 0.25.0 | Runs FLUX.2 on Apple Silicon | MIT | Free | Chosen for Macs | Read: options checked against its source |
| ComfyUI 0.50.0 | Runs the photo model on NVIDIA cards and the motion model everywhere | GPL 3.0. The studio talks to it as a separate program | Free. Its paid partner nodes are switched off | Chosen for motion; for photos on PCs | **Run here**, on the CPU: installed by `./setup_comfyui.sh`, both graphs passed its own validation, pictures and films made the round trip. No model was run |
| Wan 2.2 TI2V-5B | Turns a photo into moving video | Apache 2.0 | Free | Optional, slow on laptops | Read: file names, sizes and checksums from its Hugging Face pages. Not run |
| SFace (OpenCV Zoo) | Says whether two faces are the same person | Apache 2.0 | Free | Chosen | Run here. File matches OpenCV's own checksum |
| MediaPipe Face Landmarker | Finds the face, its pose and proportions | Apache 2.0 | Free | Chosen | Run here |
| FFmpeg, OpenCV | Film assembly, frames | LGPL/GPL, Apache 2.0 | Free | Chosen | Run here |
| SQLite, Flask, feedparser | Database, dashboard, RSS | Public domain, BSD, BSD | Free | Chosen | Run here |
| Kokoro | Voice-over | Apache 2.0 | Free | Optional, off | Read |
| Ollama | Rewording captions locally | MIT | Free | Optional, off | Read |
| n8n, self-hosted | Optional scheduler | Sustainable Use License: free for your own use, not open source | Free | Optional | Read: workflows written, not imported |
| GitHub Actions | Tests, optional publishing | Service | Free on public repos; 2,000 minutes a month on private ones | Used lightly | Read |
| Instagram Graph API | Publishing | Service | Free | Chosen | Simulated |
| Instagram Audio API | A track from Instagram's own library on each Reel | Service, since 1 June 2026, Facebook Login only | Free | Chosen | Simulated. Written from Meta's documentation |
| YouTube Data API v3 | Uploads | Service | Free quota | Chosen | Simulated |

## Rejected

| Option | Why |
|---|---|
| FLUX.2 klein 9B, FLUX.1 dev | Non-commercial licences |
| InstantID, PuLID, IP-Adapter FaceID, ArcFace "buffalo" models | They depend on InsightFace models released for non-commercial research |
| Wav2Lip | Its published weights are for research and personal use only |
| Any paid image, video or voice API | Zero-cost rule |
| Generating on GitHub's runners | No free GPU there |
| Downloading songs and baking them into the films | Copyright. Instagram mutes or removes such Reels, and YouTube claims them. Instagram's own audio library does the job without a music file ever being on this computer |
| ComfyUI custom nodes and GGUF model files | More code from more authors, for no need: ComfyUI's own nodes cover both graphs |

## Not solved

**Talking to camera.** No free lip-sync option fits a laptop. Wan 2.2 has a speech-to-video model under Apache 2.0, but at 14 billion parameters it is far too heavy. Voice-over on silent footage is supported instead.
