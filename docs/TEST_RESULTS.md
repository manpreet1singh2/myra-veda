# Test results, 24 December 2026

82 of 82 automated tests pass (`python -m pytest -q`, about 9 minutes on 2 CPU cores), on Python 3.12 and on Python 3.13. Six more tests talk to a real ComfyUI and are skipped unless you point them at one; here they were run against ComfyUI 0.50.0 and passed.

## Proven in the build workspace

| Area | Result |
|---|---|
| Story continuity | 365 days and 10,168 posts: she wakes up where she went to sleep, the place changes only on arrival after a journey, every trip is in season, every post is set where she is at that moment, and none goes out before the moment its caption names |
| Plan | 30 days = 478 photos (one an hour, bar two travel hours), 150 Reels, 150 Stories, 30 carousels, 30 Shorts and 4 weekly films. No two captions are identical. A Short repeats its Reel word for word |
| Hourly photos | On the hour and after their moment. A moment is shown at most twice, never from the same angle. 1080×1350 with the AI mark. While no public address is set they wait; they are not sent and do not fail |
| Picture hosting | A picture is pushed to a stand-in for your public repository as a single commit, its address is handed to Instagram, and it is dropped after a day and a half. A repository that cannot be read publicly is reported in plain words |
| Caption writers | Groq rewords upcoming captions. Rewordings that add a name, a number, a price, a purchase, a brand deal or a hashtag are thrown away. When Groq says the allowance is used up, the studio waits exactly as long as Groq says and asks nobody else's account. A refused key is not tried again. A local model takes over when Groq cannot answer. The key never reaches a log or the database |
| Headline themes | Three headlines make a theme; one does not. Lookalike words don't count ("shows to watch", "fashion house"). Themes reach only the coming week, one post a day, and no line runs twice |
| Products | No verified page, no product post. One post per product in three weeks. A stale record blocks it again. The photo never shows the product |
| Words | Missing disclosure, brand deals, purchases, prices, discounts and unverified brands are all refused |
| Rename | One command changes the disclosure, hashtag, family home and bio. Refused after posts exist, unless forced |
| Films | 1080×1920 H.264 with AAC sound; the schedule Story; the always-on AI mark; the 1920×1080 weekly film |
| Face gate in the pipeline | Wrong face rejected 4 of 4 times; mid-clip face change rejected; altered master file detected; reference set built and pass marks set before the first post |
| Publishing from this computer | Lost connection, temporary error, six simultaneous workers: one post each time |
| Publishing from GitHub | Uploads ahead; the cloud job publishes once; a second run is harmless; the stop switch reaches the cloud; an unreachable GitHub is reported and the post is left unchanged. With no queue branch yet, a run ends at once without touching the secrets. The workflow file in the project is exactly what the settings generate |
| The key check on GitHub (stand-in Instagram) | A run started by hand names the account behind the two secrets and the posts used in 24 hours, and publishes nothing, even with an upload waiting. A refused key, a missing secret and a name where the number belongs each turn the run red with the reason. A key pasted with a line break at its end still works; one broken in the middle is refused before anything is sent. It prints how long Meta says the key lasts: a key with under two days left turns the run red, and Meta declining to say does not. The key appears in no output |
| The push script | A folder is pushed to a repository that already holds commits made in the browser: those stay as history and the folder's files are the ones kept. A later edit on GitHub is merged. When both sides changed the same line nothing is sent and the message says how to go back. An empty repository and a folder with no address are handled too |
| The Instagram key command | The token is read hidden; the account is found from a Page token or a user token; two accounts behind one token are asked about. A token that lists no Page, like the first real one, is accepted once the account's number is typed and the token proves it can publish there; with no number, or a number it cannot reach, nothing is saved and the reason is given. The expiry date Meta reports is kept, and the audit shows it, with a warning in the last 10 days |
| Go-live gate | Needs the face, 10 photos, 3 films, and variety across looks, light and places |
| Safety | Emergency stop, pause, late posts, changed files, placeholder images: nothing published |
| Cost and secrets | Unknown hosts and redirects blocked; tokens hidden in logs and absent from the GitHub queue; no keys in the repo |
| Model download | Official source first, mirror only if its checksum matches. Run for real: here both files came from the mirror and matched |
| Set-up | The installed face-check library is the pinned one and cannot report usage. Macs with less than 24 GB get the image maker's low-memory mode |
| Fresh copy | A clean clone was set up with `./setup.sh` on Linux (Python 3.12), the whole test suite passed inside it, and `./start.sh` served the dashboard with no browser errors |
| ComfyUI, the real program | `./setup_comfyui.sh` ran end to end on Linux: it downloaded v0.50.0 from `github.com/Comfy-Org/ComfyUI`, matched the pinned commit, installed its packages, and the studio started it, questioned it and stopped it. With `--offline`, 723 node types loaded and none was a paid partner node. Run on the CPU, with no model |
| ComfyUI, the graphs | ComfyUI's own validation accepted the photo graph (with 0 and with 3 face references) and the motion graph. Every node type they use exists in 0.50.0 |
| ComfyUI, the conversation | With graphs that need no model: a picture was uploaded, processed and fetched back; a 704×1280 H.264 film came back from the same last three nodes as the motion graph and the film maker read it; an overrunning job was cancelled and ComfyUI's queue was empty afterwards; a missing model file and a bad input came back as plain sentences |
| ComfyUI in the pipeline (stand-in) | A Reel made with ComfyUI as photo maker and motion maker: references ride along, the moving shot and the finished film each pass the face check. A slow job, a failed job, a missing model file and a posting time that is too close each end in a finished Reel made from photos, with the reason in the log |
| ComfyUI's model files (stand-in download tool) | Nothing is downloaded for a computer that cannot use it, or without a yes. Each file is checked by size and SHA-256; a changed file and a cut-off download are both reported. No room on the disk, no download |
| Starting and stopping | The studio starts its own ComfyUI on `127.0.0.1` with the paid nodes and custom nodes off, does not start a second copy, stops it, and never touches a process that is not its ComfyUI. A ComfyUI that cannot start is quoted from its log |
| Reel audio (stand-in Instagram) | The studio searches Instagram's audio library for Punjabi tracks, attaches the first one not used lately, falls back to what is trending, and leaves the film file untouched. A refused track, a Reel Instagram cannot process with the track, and an unreadable library each end in a published Reel with its own sound. After publishing it asks Instagram what audio the Reel carries and records a mismatch |
| The Groq key command | The key is read hidden, saved to `.env` readable by you only, tried once, and appears in no log or answer |

In those tests Instagram (its audio library included) and YouTube were **simulated**, and a folder on disk stood in for GitHub. The face used was a public-domain NASA portrait in a temporary folder, never the character.

## Run for real on GitHub and Instagram, 24 December 2026

| What | Result |
|---|---|
| The two files on GitHub | `automation/github/publish_due.py` and `.github/workflows/publish.yml` were committed through GitHub's editor (`ba4cf27`, `e165d88`; the script again in `36a3597`). Before each commit the text in the editor was compared with this folder's file, character for character and by SHA-256 |
| GitHub accepts the workflow | It is listed under Actions as *publish*, with its schedule and its **Run workflow** button |
| Run #1, started by hand | Green in 17 seconds, on `actions/checkout@v7`. Log of the key check: "The Instagram key works: @myraveda_, 0 of 100 posts used in the last 24 hours. Nothing was published." Log of the look-up: "No publish-queue branch yet: the studio has not handed any post over. Nothing to do." The two publishing steps were skipped |
| Run #2, after the expiry line was added | Green in 14 seconds. The same first line, then: "This key expires on 22 February 2027, in 59 days. Put a new one in the secret before then." That is Meta's own answer about the key in the secret, and it matches what Meta's Access Token Tool showed you |
| What that proves | GitHub can run the workflow, read both secrets, reach the real Instagram account with the token you made, and read its publishing allowance, which needs the right to publish. The secret holds the long-lived token, not the one-hour one |
| What it does not prove | That a post goes out. No post, upload or track has been sent to the real Instagram by anything in this project |

## How good is the face gate?

Measured on 50 faces found in ComfyUI's sample images (`identity/identity_test_results/gate_benchmark.json`), pass mark 0.58:

- Different people: 3 of 1,212 pairs were wrongly accepted (0.2%).
- Same person before and after an edit: 11 of 13 accepted. The other two scored 0.27 and 0.38.
- **Weak spot:** a jaw widened by 12% still scored 0.92 and passed. The proportions check adds little for changes that small.

So the software catches a different woman. Only your eye catches a slightly different version of her.

## Not tested

- **Real photos or motion of the character.** The workspace has no GPU and cannot reach Hugging Face, so no image or video model was downloaded or run, by mflux or by ComfyUI. ComfyUI accepted both graphs and started the jobs; they stopped, as expected, at the first model file, which was an empty placeholder. The mflux options were checked against mflux 0.25.0's source and the LoRA settings against mflux's documented FLUX.2 example.
- **ComfyUI on a GPU, and on a Mac at all.** Speed, memory use and FLUX.2 klein on an Apple GPU are unknown. `./setup_comfyui.sh` was run on Linux only.
- **The real model downloads.** The six file names, sizes and checksums were each read twice from Hugging Face's pages; the download command itself (`hf download`) was run only against a stand-in.
- **Instagram's Audio API.** Written from Meta's documentation of 2026. Unknown until your token exists: what a search for "punjabi" returns, and whether Instagram accepts the audio setting on a film uploaded directly (Meta's examples use a web address). If it does not, Reels go out with their own sound.
- **The 10 sample photos and 3 sample films.** They need her face first. *Go live* stays locked until you approve them.
- **Real Instagram and YouTube accounts, and GitHub Actions itself.**
- **Groq itself.** No real request was made: the workspace cannot reach Groq, and the keys pasted into the chat were deliberately not used or stored. The request format follows Groq's OpenAI-compatible API; the model is chosen from the list Groq returns for your key.
- **A real picture address.** Pushing to GitHub and Instagram fetching a picture from `raw.githubusercontent.com` were simulated. Run `python -m myra media check` once on your Mac.
- **Live feed reading by this program.** The two enabled feeds were fetched and parsed with a different tool; the workspace blocks them for the program itself.
- **Product pages on brand sites.**
- **Google's own copy of the face-landmark model**, which the workspace could not reach.
- **`./setup.sh` on a Mac**, LoRA training, voice-over and n8n.
