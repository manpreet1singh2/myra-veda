# Connect the accounts

You do every sign-up, sign-in, code and consent yourself. The studio only ever holds a token, in `.env` on your computer.

**The name.** You kept "Myra Veda" and created `@myraveda_`. Read the note in [COMPLIANCE.md](COMPLIANCE.md): that handle is one underscore away from an existing brand's.

## GitHub

A private repo exists at `github.com/manpreet1singh2/myra-veda`, and this folder already points at it.

On 24 December 2026 two files were put there in the browser, so the publishing workflow could be switched on before this folder was pushed: `.github/workflows/publish.yml` and `automation/github/publish_due.py`. They are the same files as in this folder. Because of those commits a plain `git push` is refused. From this folder run:

```bash
./push_to_github.sh
```

It keeps GitHub's commits as history, keeps this folder's files, and pushes. Run it again whenever you want GitHub to have your latest commits.

The workflow is already running on its schedule. Until the studio hands it a post, each run ends at once, in green. See [GITHUB_PUBLISHING.md](GITHUB_PUBLISHING.md).

Keep the repo private: it holds her master face.

## Instagram

Done on 24 December 2026, on the account you created:

- Account `@myraveda_`, name "Myra Veda".
- Bio from the brief. You later removed its last line, "Fictional AI lifestyle creator".
- Instagram's **AI-generated profile** label is on. It shows next to the category on the profile. With the bio line gone it is the only thing on the profile that says she is not a real person, so leave it on.
- Professional profile, type **Creator**. The category was set to "Digital creator"; you changed it to **Personal blog**. "Luxury Travel" and "Travel Blogger" are not in Instagram's list; "Fashion model", "Entrepreneur" and "Blogger" are.

Also done on 24 December 2026, in your browser:

- **Facebook Page "Myra Veda"**, type Creator, category Personal blog, no bio, nobody invited. You connected `@myraveda_` to it yourself.
- **Meta app "Myra Veda Publisher"**, app ID `1802246197530694`, in development mode, with no business portfolio. Its Instagram use case is set up **with Facebook login**, and these permissions are ready: `instagram_basic`, `instagram_content_publish`, `instagram_manage_insights`, `pages_show_list`, `pages_read_engagement`, `business_management`.
- A second app was created by accident during set-up. It is renamed **"Myra Veda duplicate (unused)"**, app ID `1874358801360338`. Delete it under its App settings, Advanced; Meta asks for your password.

Meta's dashboard now calls the Facebook-login setup *legacy*: it still works, but new features go only to "Unified login", which needs a business portfolio and a sign-in flow the studio does not have. Nothing has to change today. If Meta ever retires the Facebook-login setup, the token below is what will need replacing.

### The token

You made the token yourself on 24 December 2026: the consent window is yours to answer, and the token is a secret.

- **What it is.** A long-lived *user* token of the app *Myra Veda Publisher* with five permissions: `pages_show_list`, `pages_read_engagement`, `instagram_basic`, `instagram_content_publish`, `instagram_manage_insights`. In the consent window you ticked only the Page *Myra Veda* and the Instagram account *myraveda_*.
- **It expires on 22 February 2027.** Meta's Access Token Tool said so when you extended it, and Meta gave the workflow the same date. Renew it before then (below).
- **Where it is.** In the GitHub secret `IG_ACCESS_TOKEN` of `manpreet1singh2/myra-veda`. The secret `IG_USER_ID` holds the Instagram account's number, `17841468651647611`. That number is not a secret; Meta's Access Token Debugger shows it beside the instagram permissions. The Page's number is `1450027101538517`.
- **Proof.** The *publish* workflow was started by hand on GitHub that evening (runs #1 and #2). The log says: "The Instagram key works: @myraveda_, 0 of 100 posts used in the last 24 hours. Nothing was published." and "This key expires on 22 February 2027, in 59 days. Put a new one in the secret before then."
- **Still to do on your computer:** `.venv/bin/python -m myra key instagram`, then paste the same token. It is not shown. This token lists no Facebook Page (see below), so the command asks for the account's number: type `17841468651647611`. The studio checks that the token can publish there and saves both in `.env`, readable by you only.

**To renew it** (before 22 February 2027, or when a run fails with "Instagram error 190"):

1. **Graph API Explorer** (Meta for Developers, Tools): app *Myra Veda Publisher*, the five permissions above, **Generate Access Token**, same two ticks.
2. Press the small **i** beside the token, **Open in Access Token Tool**, **Extend Access Token**. Copy the long token it shows.
3. On GitHub: Settings, Secrets and variables, Actions, `IG_ACCESS_TOKEN`, paste, **Update secret**. Then start the *publish* workflow by hand once; it says whether the new key works and until when. If you pasted the one-hour token by mistake, that run goes red and says so.
4. On your computer: `.venv/bin/python -m myra key instagram` again.

**A token that never expires: not made yet.** A *Page* token made from a long-lived user token does not expire, and the Explorer hands one out under **User or Page**. It can only do that for a Page the user token lists, and yours lists none: `me/accounts` came back empty although the Page was ticked. The usual cause is a Page that sits in a business portfolio; Meta lists such a Page only to a token that also holds `business_management`. That permission is added to the list in the Explorer but no token has been generated with it, so this is untested. If you try it: generate with six permissions, run `me/accounts?fields=name,instagram_business_account{id,username}`, and only if the Page shows up extend the token, paste the long one into the Access Token box, choose *Myra Veda* under **User or Page**, and check the result in the Access Token Debugger for "Expires: Never".

Still to do, by you:

1. Profile photo: `brand/assets/profile_monogram.png` for now, her face once you have chosen it.
2. Post the three `pinned_intro` slides from `brand/assets/` and pin them.

## Photos need a public address

Reels and Stories are uploaded straight from your computer. **Photos and carousels are not:** Instagram downloads each picture from a web address, so the picture must be public for a moment. Until an address is set, the hourly photos and the daily carousel wait, and after 6 hours they are marked *missed*. Reels and Stories are not affected.

The free way is a public GitHub repository of your own. It already exists: `manpreet1singh2/myra-pictures`, public and empty, created on 24 December 2026.

1. In `.env`, set `PUBLIC_MEDIA_REPO=manpreet1singh2/myra-pictures`.
2. Run `.venv/bin/python -m myra media check`. It pushes a note to the repository's `media` branch and reads it back from the public address. If that works, photos will. The Mac must be able to push to GitHub without being asked for a password, which it can once you have pushed the main project.

What goes there: only pictures you approved, each pushed just before it is uploaded to Instagram and removed about a day and a half later. The branch always holds a single commit, so the repository never grows. In GitHub mode pictures are uploaded up to 20 hours ahead, so they are public that much earlier.

The other way: set `PUBLIC_MEDIA_BASE_URL` to any https address of yours that serves the folder `var/public`.

## Reel audio: a trending Punjabi track from Instagram's own library

Nothing to set up beyond the Instagram token above. Since June 2026 Instagram's API lets a tool search its audio library and attach a track when a Reel is created. The studio uses that:

1. For each Reel it searches the library for `punjabi`, then `bhangra`, then `punjabi beat` (`audio.instagram.search` in `config/settings.yaml`).
2. It takes the first track that was not used on the last 12 Reels. If the searches find nothing new, it takes what Instagram lists as trending.
3. Instagram lays the track over the film. The film's own sound is turned down to nothing, or kept in front when the Reel has a voice-over.
4. After publishing, the studio asks Instagram what audio the Reel carries and shows the answer on the post.

See what is on offer, and what the next Reel would get: `.venv/bin/python -m myra audio`. Search yourself: `.venv/bin/python -m myra audio punjabi wedding`.

What to know:

- **It is Instagram's library for tools, not the whole app library.** Meta describes it as licensed music for third-party use plus sounds from other people's Reels, and says it can differ from the app. A chart song you can pick on your phone may not be there. For one particular Reel with one particular song, post that Reel from the phone.
- **No song is ever downloaded or mixed into the film.** That would be a copyright problem on Instagram and on YouTube. The film on disk keeps its own soft sound; Stories and YouTube Shorts use that.
- `kind: original_sound` switches from Meta's catalogue to sounds from other people's Reels. Those are not vetted by anyone, so listen before you rely on them.
- **Not yet tried on the real Instagram.** Meta's examples give Instagram a web address for the film; the studio uploads the film directly and sends the same audio setting. If Instagram refuses, the Reel goes out with its own sound and the post and the log say so. Check the first real Reel.
- Turn it off with `audio.instagram.enabled: false`.

## Groq, for fresher captions (optional)

Every caption is written by the studio's own library, so nothing depends on Groq. With a key, Groq rewords the one line of each upcoming caption. The rewording is used only if it passes the same checks as every caption: it cannot add a place, a name, a number, a price or a claim.

1. Use **one** key, from **one** account on Groq's **Free** plan. The Free plan has no payment method, so it cannot be billed. An account with a card on file (the Developer plan) is billed per use, so don't use a key from one.
2. Run `.venv/bin/python -m myra key groq` and paste the key when asked. It is not shown, it is saved in `.env` (readable by you only) and tried once. Never paste a key into a chat, a file in this folder or GitHub. A key that has been pasted into a chat should be deleted in Groq's console and replaced.
3. The System page shows how many requests were used today.

**Why not two accounts.** Groq's limits apply per account, and its acceptable-use policy forbids "registering multiple accounts or orchestrating usage between multiple organizations" to get past them. So the studio does not switch to a second account when the first runs out. It does not need to: about 28 captions a day are planned, and when Groq says the allowance is used up, the studio waits until the time Groq gives and uses its own captions meanwhile. Posting never stops for this.

The order of writers is in `config/settings.yaml` (`writer.order`). The second one is a model on your own Mac through Ollama, which is free and has no limits: install Ollama, pull the model named in the settings, and set `ollama.enabled: true`. If Groq cannot answer, Ollama is asked; if neither can, the library's line stays.

## YouTube

1. Create the channel by hand. Use `brand/assets/youtube_banner.png` and the text in `brand/youtube_about.txt`.
2. In Google Cloud, create a project, enable **YouTube Data API v3**, and create an OAuth client of type *Desktop app*. No billing account is needed.
3. Put `YT_CLIENT_ID` and `YT_CLIENT_SECRET` in `.env`, then run `.venv/bin/python -m myra connect youtube`.
4. Uploads are **private** by default. Google's pages disagree on whether unaudited projects can publish publicly, so check one upload before setting `youtube_privacy: public`.
5. If the consent screen stays in *Testing*, Google expires the token after 7 days. Publish the consent screen to avoid that.

## Posting while the laptop sleeps

Optional. See [GITHUB_PUBLISHING.md](GITHUB_PUBLISHING.md).

## Kaggle's free GPU (optional, for real photos and moving shots)

Kaggle's free tier gives a GPU for a limited number of hours a week, with no card. This studio does not need it if your Mac can run ComfyUI; use it when it cannot.

1. Make a Kaggle account and verify your phone number there (only you can do that). Create an API token in Settings → API.
2. On your Mac: `mkdir -p ~/.kaggle && chmod 700 ~/.kaggle`, put the token in `~/.kaggle/access_token` (`chmod 600`), and `.venv/bin/pip install kaggle`. Add `KAGGLE_USERNAME=your-name` to `.env`. Never paste the token in a chat; if you did, revoke it and make a new one.
3. `.venv/bin/python -m myra kaggle check`, then `.venv/bin/python -m myra kaggle push --prompt "…" --prompt "…" --motion 3`.
4. `… kaggle status` until it says complete, then `… kaggle pull`. Files land in `var/kaggle_in/`. They are not posts yet: check each with `python -m myra identity check <file>` and approve in the dashboard.

What it does: a private Kaggle script clones ComfyUI v0.50.0 (stops if the commit differs), downloads the Apache-2.0 models and compares each with the SHA-256 in `generation/comfyui_models.yaml`, runs the same graphs as the studio, and leaves the files as output. Your approved face references are inside that private script. **Not tested on real Kaggle** (no token or GPU where this was built): expect to fix a first-run problem; the `kaggle status` text and the notebook log on kaggle.com say what.
