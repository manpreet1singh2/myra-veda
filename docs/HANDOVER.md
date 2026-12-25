# Handover

Status on 24 December 2026. "Built" means written and tested in the build workspace. "Not run" means the code exists but needs your computer or your accounts to run for real.

## The 20 deliverables

| # | Deliverable | Status | Where |
|---|---|---|---|
| 1 | GitHub repository | Code complete. The private repo `manpreet1singh2/myra-veda` holds the publish workflow and its script; the rest arrives when you run `./push_to_github.sh` | This folder |
| 2 | Character profile | Done | `identity/identity_profile.json` |
| 3 | Approved master face | **Not done.** Needs your Mac's GPU and your choice | Dashboard, Identity |
| 4 | Brand design system | Done. The name is an open question | `brand/BRAND_GUIDE.md` |
| 5 | Instagram profile assets | Done: bio, profile picture, 8 highlight covers, 3 Story frames, pinned intro, YouTube banner | `brand/assets/` |
| 6 | Destination library | Done: 41 places | `destinations/destinations.yaml` |
| 7 | Fashion intelligence | Done: 32 looks, 19 brand sources, verified-product records, product study posts | `fashion/`, `myra/products.py` |
| 8 | RSS integration | Done: 2 feeds verified and on, 7 off until you check them. Themes steer the plan | `rss/feeds.yaml`, `myra/rss.py` |
| 9 | Daily content generator | Done: daily schedule, 20 formats, a photo every hour, 30-day calendar of 842 posts | `myra/world.py`, `myra/planner.py`, `content/calendar_30_days.csv` |
| 10 | Image workflow | Built. mflux on Macs: not run. ComfyUI: installed and started for real, graph accepted by ComfyUI's own validation, model not run | `myra/backends.py`, `myra/comfy.py`, `generation/flux2_klein_image.api.json` |
| 11 | Video workflow | Films from photos: built and tested. Real motion through ComfyUI: graph accepted by ComfyUI, the path around it tested, model not run | `myra/video.py`, `myra/pipeline.py`, `generation/wan22_ti2v_5b.api.json` |
| 12 | n8n workflows | Built, not imported into n8n | `automation/n8n/` |
| 13 | Publishing | Built: Reels with a track from Instagram's audio library, Stories, photos, carousels, Shorts, weekly film. Tested against simulated Instagram and YouTube, not real accounts | `myra/publisher.py`, `myra/igaudio.py`, `myra/cloud.py` |
| 14 | Dashboard | Done | `./start.sh` |
| 15 | Database | Done | `database/schema.sql` |
| 16 | Test results | Done | `docs/TEST_RESULTS.md` |
| 17 | Deployment instructions | Done | `README.md`, `docs/CONNECT_ACCOUNTS.md`, `docs/GITHUB_PUBLISHING.md` |
| 18 | Maintenance | Done | `docs/MAINTENANCE.md` |
| 19 | Cost check | ₹0 spent. Every outside host is on a free list. What leaves the computer is listed in `docs/LIMITS_AND_COST.md` | `python -m myra cost` |
| 20 | Known limits | Done | `docs/LIMITS_AND_COST.md` |

## What is left, in order

1. **The name is your call, and you made it:** you kept "Myra Veda" and created `@myraveda_`. The risk is in `docs/COMPLIANCE.md`.
2. **Push the code** to the GitHub repo: `./push_to_github.sh` from this folder.
3. **Run `./setup.sh`, then `./setup_comfyui.sh` if you want real motion, then `./start.sh`** on the computer that will make the pictures.
4. **Make and choose her face.** Everything after that is automatic until posts reach Review.
5. **Approve the samples**: 10 photos and 3 films.
6. **Instagram:** the account, its profile, the Facebook Page, the Meta app, the token and the two GitHub secrets are set up. Left: `python -m myra key instagram` on your computer, profile photo, pinned intro, and a new token before 22 February 2027. **YouTube:** create the channel and connect it.
7. **Pictures repository:** `manpreet1singh2/myra-pictures` exists. Put its name in `.env` and run the check. Photos and carousels wait until you do.
8. **Optional: one Groq key** for fresher captions: `.venv/bin/python -m myra key groq`.
9. **Go live.**

## Added since the first handover

- Feed themes now steer the plan. Before, they were only shown.
- Six more formats: schedule Stories, hotel concepts, window-shopping diaries, product study posts, reflections, and a Sunday film.
- The Sunday film is built and queued for YouTube without a command.
- After you choose the face, the reference set and pass marks are made for you.
- Samples must show variety before *Go live* unlocks.
- An always-visible "AI-generated character" mark on every film.
- One command renames the character everywhere.
- Optional publishing from GitHub, so posts go out while the laptop sleeps.
- The face-check models are fetched from their official sources, with a checksum-pinned mirror as fallback. The fallback was run for real in the build workspace.
- The image model runner installs into its own environment, and switches to its low-memory mode on Macs with less than 24 GB.
- The face-check library is pinned to the tested version, which sends nothing off the computer. The dashboard and the audit both show it.
- Long journeys are night flights, with a departure the evening before and a morning in the air.
- Every place has 8 or more photo ideas (the home city 12). An idea that names a season only comes up in that season, and no idea is used twice in one day.
- The Today page shows each post beside the moment it shows.

## Added on your request (24 December, afternoon)

- **A photo every hour.** 16 single-photo posts a day on the hour, 08:00 to 23:00, each with the small AI mark. They need a public address for the pictures; a free one through a public GitHub repository of yours is built in.
- **Groq as a caption writer, with a fallback chain.** Groq, then a local Ollama model, then the studio's own library. If one cannot answer, the next takes over, and posting never waits for any of them.
- **Not built: switching between two Groq accounts.** Groq's policy forbids using several accounts to get past its limits, so the studio uses one key and waits when Groq says so. See `docs/CONNECT_ACCOUNTS.md`.
- The two keys you pasted into the chat were not written into any file. Delete them in Groq's console and make a fresh one.

## Added on your request (24 December, evening)

- **ComfyUI, from the repository you gave.** `./setup_comfyui.sh` installs release v0.50.0 of `github.com/Comfy-Org/ComfyUI` next to the studio and checks it is the code the studio was tested with. The studio starts and stops it by itself: this computer only, paid partner nodes off, no custom nodes. Guide: `docs/COMFYUI.md`.
- **Real motion in Reels**, made by ComfyUI from an approved photo, face-checked like everything else. It can never delay or lose a Reel: a slow or failed shot is cancelled and its photo is used.
- **Photos through ComfyUI** for PCs with an NVIDIA card. Macs keep mflux.
- **Model files with a paper trail.** Names, sizes, licences and checksums for all six files are in `generation/comfyui_models.yaml`. Nothing is downloaded before you have seen the licence and size and this computer has been checked, and every file is compared with its checksum afterwards.
- **A trending Punjabi track on every Reel**, through Instagram's own Audio API. The studio searches Instagram's library and Instagram attaches the track. See "Reel audio" in `docs/CONNECT_ACCOUNTS.md` for what that library does and does not hold.
- **Not built: downloading songs and mixing them into the films.** That is a copyright problem on both platforms.
- **The Groq key** now goes in with one command that hides it: `python -m myra key groq`. The key you pasted into the chat again was not written into any file. Delete it in Groq's console and type a fresh one into that command.
- **Not done: generating her real photos and films, and going live.** That needs your computer's GPU, her face, and the Instagram token. None of them can be reached from the build workspace.

## Accounts, tokens and the GitHub workflow (24 December, night)

Done in your browser, at your request:

- Facebook Page **Myra Veda** created (Creator, Personal blog, no bio, no invitations). You connected `@myraveda_` to it.
- Meta app **Myra Veda Publisher** created (app ID `1802246197530694`) with the Instagram permissions the studio needs. Creating it repeated your agreement to Meta's Platform Terms and Developer Policies, the same ones your other apps are under.
- A second, empty app appeared during set-up. It is renamed "Myra Veda duplicate (unused)" and is yours to delete.
- **The publish workflow is on GitHub and switched on.** Its file and its script were committed to `manpreet1singh2/myra-veda` through GitHub's own editor (commits `ba4cf27`, `e165d88` and `36a3597`). Each was compared with this folder's copy by checksum before it was committed. GitHub lists the workflow as *publish*.
- GitHub's billing pages were read first. Actions budget: $0, usage blocked. Private-repo minutes used in December: $2.21 of $12.00. This workflow adds about $6.70 a month. Nothing can be charged.

Done in the project:

- `./push_to_github.sh` pushes this folder even though GitHub already holds the commits made in the browser. A plain `git push` would be refused.
- A run of the workflow that you start by hand now checks the two secrets against Instagram, prints when the key expires, and publishes nothing.
- The workflow uses the current `actions/checkout` (v7). The version it had, v4, runs on a Node release GitHub is retiring.
- `python -m myra key instagram` takes the token without showing it and finds the Instagram account behind it. For a token that lists no Page, like yours, it asks for the account's number and checks that the token can publish there.

The token, the secrets and the first real run:

- **You made the token** in the Graph API Explorer and extended it. It is a long-lived user token and **expires on 22 February 2027**.
- **Both GitHub secrets are set.** You pasted the token into `IG_ACCESS_TOKEN`. `IG_USER_ID` was filled in with the account's number, read from Meta's Access Token Debugger.
- **Runs #1 and #2 of *publish* were started by hand and came back green.** The log: "The Instagram key works: @myraveda_, 0 of 100 posts used in the last 24 hours. Nothing was published." and "This key expires on 22 February 2027, in 59 days. Put a new one in the secret before then."
- One thing was said wrongly on the way: that this token would not work, because Meta listed no Facebook Page for it. It lists no Page and it works. Only the route to a token that never expires is closed for now; see `docs/CONNECT_ACCOUNTS.md`.

Not done, and why:

- **The push of the whole project.** This workspace has no access to your GitHub account, and the chat is not linked to your computer. From the unzipped folder: `./push_to_github.sh`.
- **The token on your computer.** `python -m myra key instagram` there, with the same token.
- **The `tests` workflow has never run on GitHub.** It starts by itself at your first push and takes about 12 minutes. The same tests pass here on Python 3.12 and 3.13; whether GitHub's machine has everything they need is not known until that run.
- **A real post from GitHub.** Nothing exists to post until your computer has made her photos and you have approved them.
- **A token that never expires.** Not possible until a token lists the Page. Untested idea in `docs/CONNECT_ACCOUNTS.md`.
- **The YouTube token.** Its last step is a sign-in that only works on the computer where the studio runs.
- **Meta now calls this app's sign-in setup "legacy".** It works. `docs/CONNECT_ACCOUNTS.md` says what that means.

## Corrections to the first handover

- The brand name was not checked for conflicts. It should have been, and it has one.
- The first handover said the SFace model matched OpenCV's official file. That had not been verified then. It has been now: the checksum matches the one OpenCV publishes.
- The first handover put the image model download at roughly 8 GB. It is about 16 GB.
- A third of the planned posts were timed before the moment their caption named: a Reel saying "11:45 a.m." went out at 11:20. The posting times now follow her day, the planner only shows moments that are already over, and the continuity check tests for it.
- On travel days the morning was set at the destination, before the journey there. She now wakes up where she went to sleep, and the place changes when she arrives.
- The handover said the ComfyUI graphs were "built from its own templates" but they had never met ComfyUI. They have now: ComfyUI 0.50.0 accepts both, and the studio's calls were moved to the `/api/...` addresses that ComfyUI now asks for.
- The motion step could fail a whole Reel if ComfyUI was not running. It now falls back to the photo.
- Set-up used to install the newest MediaPipe, not the one the tests ran with. The newest builds report usage statistics to Google. Set-up now installs the tested version, 0.10.32, which does not. See `docs/LIMITS_AND_COST.md`.
