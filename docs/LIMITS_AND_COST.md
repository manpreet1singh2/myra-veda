# Limits and cost

## Cost: ₹0

Every program, model and API used is free. Every web request the studio makes passes one guard (`myra/guard.py`) that refuses any host missing from `config/allowed_hosts.yaml`; `python -m myra cost` lists every host contacted. Not counted: electricity, internet, and your computer.

Two free allowances to watch:

- **GitHub Actions.** A free account gets 2,000 minutes a month for all its private repos together; GitHub's billing page shows it as $12.00 of included compute. The publish workflow has been switched on since 24 December 2026 and uses about 1,100 minutes ($6.70) a month with the hourly photos, whether or not it has anything to publish. The tests run on GitHub at every push of `main` and take about 12 minutes each. On that day your account had used $2.21 of the month's $12.00, and its Actions budget was $0 with "usage blocked", so running out stops private-repo jobs until the next month and costs nothing. Your other private repos draw on the same allowance. See [GITHUB_PUBLISHING.md](GITHUB_PUBLISHING.md) for how to pause the workflow.
- **Groq**, if you add a key. Its Free plan has no payment method and cannot be billed; an account with a card on file is billed per use. Use a key from a Free-plan account only. The studio also stops at 80 requests a day by itself.
- **n8n.** Self-hosted n8n is free for your own use under its Sustainable Use License. It is not open source, and you may not resell it.

## What leaves your computer

| What | Where it goes | When |
|---|---|---|
| Posts you approved, with their captions | Instagram and YouTube | At each post's time, once publishing is on |
| A small queue file: post numbers, times and Instagram upload ids. No tokens, no pictures | Your private GitHub repo | Only in GitHub mode |
| Photos and carousel pictures you approved | Your public pictures repository, or your own address | Just before each is uploaded; removed about a day and a half later |
| One line of each upcoming caption | Groq | Only if you put a Groq key in `.env` |
| Search words for Reel audio ("punjabi", "bhangra") and the id of the chosen track | Instagram | When a Reel is uploaded |
| The Instagram token itself, inside the question "when does this expire?" | Meta, which defines that question with the token as a parameter. Everywhere else the token travels in a header | When you save the token with `python -m myra key instagram`, and on GitHub when you start the workflow by hand |
| Requests for headlines | The feed sites you enabled | A few times a day |
| Requests for a product page | The brand's own site | Only when you verify a product |
| Downloads: the two face-check models, the image model, Python packages, and with `./setup_comfyui.sh` ComfyUI and its model files | GitHub, Google, Hugging Face, PyPI, and PyTorch's site on NVIDIA PCs | Once, at set-up and first use |

Nothing else. Photos you have not approved, the face measurements and your tokens stay on the computer.

Some programs fetch files without passing the guard, because they are separate programs: `pip` and `git` at set-up, mflux, which downloads the image model from Hugging Face on first use, and Hugging Face's `hf` tool, which `python -m myra comfy fetch` runs for ComfyUI's model files. All are free and need no account. mflux and `hf` are started with usage reporting switched off, and each ComfyUI model download is counted in `python -m myra cost`.

ComfyUI itself is started on this computer only, with `--offline`: its paid partner nodes are not loaded, and its web page is not allowed to contact the internet.

**The face-check library is pinned to MediaPipe 0.10.32 on purpose.** Builds from 0.10.35 on carry a usage logger that reports to Google and has no off switch. Checked here on 24 December 2026: the 0.10.35 library contains an HTTP usage logger and made one connection attempt to `play.googleapis.com`; the 0.10.32 library contains no such code. `python -m myra audit` and the System page both say which one is installed. Don't raise the pin without checking again.

## Models

| Job | Model | Licence |
|---|---|---|
| Photos | FLUX.2 klein **4B** | Apache 2.0. The 9B version is non-commercial, so don't switch to it |
| Motion | Wan 2.2 TI2V-5B, run by ComfyUI | Apache 2.0. ComfyUI itself is GPL 3.0 |
| Face identity | SFace | Apache 2.0 |
| Face landmarks | MediaPipe | Apache 2.0 |
| Voice (optional) | Kokoro | Apache 2.0 |

InstantID, PuLID and similar tools were left out because the InsightFace models they need are for non-commercial use.

## What to expect

- **A photo every hour.** 16 a day, on the hour from 08:00 to 23:00, each showing the latest moment of her day that is already over. A moment is shown at most twice, from a different angle. A travel day can have one or two fewer, and a morning spent in the air has none until she lands. Change the hours, or switch them off, under `photos` in `config/settings.yaml`.
- **28 posts a day to look at.** With manual approval that is a real job. Films and photos that pass the automatic checks can be approved for you with `approval_mode: auto`, but read the note on hands-free posting in `docs/MAINTENANCE.md` first.
- **About 45 pictures a day to generate.** One published measurement on a 16 GB MacBook Air: 3 to 4.5 minutes for a picture made from two reference photos. At that speed the Mac works for two to three and a half hours a day. A faster Mac does better; time yours.
- **Instagram's limit.** 27 Instagram posts a day are planned. Meta's guide gives 100 API posts per account in 24 hours; the studio stops itself at 40 (`ig_daily_cap`) and at whatever the account itself reports.
- **Five Reels a day.** Reels built from photos with camera moves are realistic on a laptop. Fully generated motion is not: one published run on a 64 GB Mac took about 15 minutes for under 2 seconds of 720p video. With motion on (`python -m myra comfy use motion`) only the opening shot of each Reel moves, a shot that takes longer than 45 minutes is cancelled and its photo used, and motion then rests for 6 hours. A Reel is never late or lost because of motion. See `docs/COMFYUI.md`.
- **Reel audio comes from Instagram, not from a file.** Instagram's Audio API lets a tool search its library and attach a track when a Reel is created. The library it opens to tools is Meta's licensed catalogue plus sounds from other people's Reels, and Meta says it can differ from what the app shows. So a chart song you can pick in the app may not be on offer here. See what is: `python -m myra audio punjabi`. The film on disk keeps its own soft sound, and that is what Stories and YouTube get. This part has not met the real Instagram yet: Meta's examples hand Instagram a web address for the film, while the studio uploads the film directly with the same audio setting. If Instagram refuses that, the Reel goes out with its own sound and the post says so.
- **Memory and disk.** Plan on 16 GB of memory for photos and 24 to 32 GB for motion. ComfyUI adds about 7 GB of Python packages and 18 GB of motion models (12.5 GB more if it also makes the photos). The image model is a download of about 16 GB (7.75 GB for the picture model, 8.05 GB for its text reader), fetched once on first use; in memory it is held at the smaller 8-bit setting. Keep 25 GB free for photos and about 20 GB more if you add generated motion; that second figure is an estimate. On Macs with less than 24 GB the studio turns on mflux's low-memory mode by itself (`image.low_ram`). `python -m myra audit` tells you what your Mac can do.
- **The face gate is not perfect.** It rejects different people well but can miss small changes. Your approval is the last check.
- **Hands and bodies** are not checked automatically. Look at them.
- **Talking to camera** (lip-sync) is not included. Voice-over is.
- **Captions** come from a written library, and no two posts carry the same caption word for word. The library is small, though: with 28 posts a day its lines come round again within days. A Groq key or a local Ollama model rewords them (`docs/CONNECT_ACCOUNTS.md`).
- **Trend lines** say what "the fashion pages" are covering this week. They are only added to the coming week's posts, and only from headlines actually read. With feeds off, none are added.
- **Product posts** appear only after you verify a product page yourself. No brand site is crawled.
- **Feeds.** Only FashionUnited and Dezeen could be verified. The other seven are off until you check them with `python -m myra feeds check`.
- **Destination facts** (best months, climate, dress notes) are general knowledge. Check the linked tourism site before posting a travel guide.
- **Travel days are simplified.** A short journey leaves after breakfast and arrives mid-afternoon. A long one (over 4,000 km) is a night flight: she leaves late the evening before and checks in before noon. The whole story runs on one clock, India time. There are no time zones, so "6:40 p.m., Milan" is posted when it is 6:55 p.m. in India.
- **Posting times** are in `config/settings.yaml`. Each falls just after the moments that slot shows. If you move one earlier, the planner picks an earlier moment or delays that post; it never posts ahead of her day.
- **Company names** in the story are invented but not trademark-checked.
- **The Mac must be awake at posting times**, unless you turn on publishing from GitHub. Posts more than 6 hours late are marked *missed*, not dumped at once.
- **The weekly film** needs at least 3 approved Reels from the week before. It shows each vertical film in the middle of a wide frame.
- **Voice-over** is off. To try it: `.venv/bin/pip install kokoro-onnx`, then `python -m myra models fetch --voice`, then set `voice.enabled: true`.
