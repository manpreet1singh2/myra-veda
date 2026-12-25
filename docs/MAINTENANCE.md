# Maintenance

| When | Do |
|---|---|
| Daily | Approve posts in **Review** (about 28 a day with the hourly photos). Look at **Needs attention** |
| Weekly | Approve the Sunday film when it appears in **Review**. It needs 3 approved Reels from the week before |
| Monthly | `python -m myra identity verify`, read the log, delete old folders in `var/media` |
| Before 22 February 2027, then every 60 days | Make a new Instagram token and put it in the GitHub secret and in `.env` (docs/CONNECT_ACCOUNTS.md, "To renew it"). The current one expires that day |
| After any token change | On GitHub, start the *publish* workflow by hand once. Its first step says whether the new key works |
| Before 29 July 2028 | Raise `graph_version`; Meta retires v25.0 that day |

**Back up** `identity/`, `.env` and `var/myra.db`. If `identity/` is lost, Myra's face is lost.

**Something wrong?** *Emergency stop* turns publishing off and starts nothing new. An upload already accepted by Instagram may still finish. *Resume* clears the stop, but publishing stays off until you press *Go live* again.

| Message | Meaning |
|---|---|
| "none of 4 tries matched Myra closely enough" | Press *Regenerate*. If it keeps happening, train the LoRA (`identity/character_lora/README.md`) |
| "is missing or was changed" | An identity file was altered. Restore it from your backup |
| "Blocked: … is not an approved zero-cost host" | The cost guard worked. Add the host only if it is free |
| "Google sign-in expired" | Run `python -m myra connect youtube` again |
| "GitHub still has the old queue" | GitHub mode only. The stop or change did not reach GitHub. Check your connection, or disable the "publish" workflow there |
| "approve samples with more variety" | Approve posts from different times of day and settings before going live |
| "No public address for pictures is set" | Photos and carousels need `PUBLIC_MEDIA_REPO` or `PUBLIC_MEDIA_BASE_URL` in `.env`. See `docs/CONNECT_ACCOUNTS.md` |
| "The picture was sent … but cannot be opened at its public address" | The pictures repository is private. Make it public |
| "Groq's free allowance is used up for now" | Nothing to do. The built-in captions are used until the time shown |
| "Groq refused the key in .env" | The key was deleted or mistyped. Put a working one in `.env`, or remove the line |
| "real motion did not work" or "real motion is resting" | ComfyUI was too slow, ran out of memory or lacks a model file. The Reel was made from photos. The log line gives ComfyUI's own reason; `python -m myra comfy check` shows what is missing |
| "ComfyUI stopped while starting" | Its own words are at the end of `var/comfyui.log`. Running `./setup_comfyui.sh` again repairs a broken install |
| "This token lists no Facebook Page with an Instagram account on it" | Meta did that with the first real token too, and the token still worked. Type the account's number when the command asks (docs/CONNECT_ACCOUNTS.md, "The token") |
| The *publish* run on GitHub is red after you started it by hand | Open the run: the step "Check the Instagram key" says which secret is missing, malformed or refused. Fix the secret under Settings, Secrets and variables, Actions, and start it again |
| `git push` is refused ("fetch first" or "non-fast-forward") | GitHub holds commits this folder lacks, such as the two files added in the browser. Use `./push_to_github.sh` |
| "Instagram error 190" or "Invalid OAuth access token" | The token expired or was withdrawn. Make a new Page token (docs/CONNECT_ACCOUNTS.md, "The token"), run `python -m myra key instagram`, and replace the `IG_ACCESS_TOKEN` secret on GitHub |
| "Instagram did not accept the track" | That Reel went out with its own sound. If every Reel says so, Instagram is refusing audio on films uploaded directly; see "Reel audio" in `docs/CONNECT_ACCOUNTS.md` |
| "Instagram's audio library could not be read" | The token lacks a permission, or the Audio API is not open to this account yet. Reels go out with their own sound; it is asked again an hour later |
| "mflux failed" with a memory message | Set `image.low_ram: true` in `config/settings.yaml`, or lower `image.width` and `image.height` |

**Changing her name.** `python -m myra rename "First Last"`, then `python brand/build_assets.py`. It rewrites the disclosure, hashtag, bio and family names, and clears planned posts so they are written again. Do it before launch: films already made keep the old name on screen.

**Updating Python packages.** `requirements.txt` holds the versions the tests ran with. MediaPipe is pinned to 0.10.32 because later builds report usage statistics to Google (see `docs/LIMITS_AND_COST.md`). After any update run `python -m pytest -q`; one test fails if the installed face-check library is not the pinned one.

**ComfyUI** lives in `./comfyui` with its packages in `.venv-comfy`. It stays on the release the studio was tested with. To move to a newer one, see the last section of `docs/COMFYUI.md`. Choices such as "ComfyUI makes the motion" are kept in `config/local.yaml`, which is this computer's own file and is not committed.

**The image model runner** lives in `.venv-mflux`. To update it, change the version in `setup.sh` and run `./setup.sh` again. For LoRA training use `.venv-mflux/bin/mflux-train`.

**Hands-free posting.** `approval_mode: auto` posts whatever passes the automatic checks. Those checks don't cover hands or subtle face changes, so run it only after weeks of clean manual reviews.
