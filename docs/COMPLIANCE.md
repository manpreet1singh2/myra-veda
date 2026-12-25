# Disclosure, rules and the name

This is working information gathered on 24 December 2026, not legal advice. Check anything that matters with a lawyer.

## Decide the name before any account exists

**"Myra Veda" is already a brand.** Myra Veda (also "Myra Veda Luxury Essentials" and "Myra Veda Luxury Origins") is an Indian beauty and wellness company founded by Eesha Bhatia and sold on several Indian marketplaces. Its Instagram account is `@myraveda`, with about 11,500 followers.

A fictional "Indian luxury lifestyle" creator with the same name, posting skincare and wellness content from handles such as `@myravedaluxe`, could easily be taken for that company. That risks a trademark or passing-off complaint and an impersonation report on Instagram. Neither is worth building a following on.

- A rename is one command: `python -m myra rename "First Last"`, then `python brand/build_assets.py`.
- Two ideas whose plain handles showed no public profile on 24 December 2026: **Myra Vireya** (`@myravireya`) and **Myra Vaidehi** (`@myravaidehi`). A web search found no brand under either name. Neither has had a trademark search.
- Three others were already taken as handles: `@myravarenya`, `@myravaani`, `@myravanya`.
- If you keep "Myra Veda", get a trademark opinion first.

**Update, 24 December 2026.** You kept the name and created the Instagram account `@myraveda_`. That handle differs from the brand's `@myraveda` by one underscore, which makes an impersonation or trademark report more likely to succeed. What is in place to keep the two apart: Instagram's "AI-generated profile" label is on, and no post names or shows a product without a verified record. The bio line "Fictional AI lifestyle creator" was there too; you removed it later the same day, so the label is now the only statement on the profile itself. An Instagram username can be changed later in the app; the studio's `rename` command changes the rest.

The invented company names in `content/universe.yaml` have not been trademark-checked either. They appear in no post.

## What the studio does on every post

| Layer | Where |
|---|---|
| Instagram's own "AI info" label | `is_ai_generated=true` on every upload |
| YouTube's altered-content label | `containsSyntheticMedia: true` on every upload |
| A sentence in the caption | "… is a fictional, AI-generated character. Scenes are imagined." A caption without it cannot be saved or published |
| A mark on the film itself | "AI-generated character", visible for the whole film (`video.ai_tag`) |
| A mark on every photo | The same words, bottom left of each photo post and carousel slide (`image.ai_tag`) |
| Profile | Instagram's "AI-generated profile" label, and the pinned intro post once you post it. The bio no longer says it |
| Alt text | Starts "AI-generated image of the fictional character …" |

Captions are also refused if they claim a brand deal, a purchase, a price or a discount, or name a brand with no verified product record.

## India: AI-content rules (IT Amendment Rules, 2026)

- Notified on 10 February 2026, in force from 20 February 2026.
- They define "synthetically generated information": AI-made or AI-altered audio or video that appears real.
- Large social platforms must ask users to declare synthetic content before posting, check the declaration, and label the content.
- The label must be prominent. The final rules set no fixed size. Law-firm summaries say a later proposal for continuous display had not been notified.
- The summaries describe no penalty in the Rules for a user who fails to declare, but platforms can remove content or suspend accounts for a false declaration.

What that means here: keep the declaration flags on (they cannot be switched off in this program) and keep the on-film mark on. The mark is the part that survives a repost or a download.

Sources:
- https://chambers.com/articles/who-must-label-ai-content-in-india-it-rules-2026
- https://www.nishithdesai.com/research-and-articles/hotline/technology-law-analysis/ai-generated-content-and-combating-deepfakes-what-indias-new-rules-mean-for-global-platforms-15532
- https://www.businesstoday.in/technology/story/govt-tightens-rules-on-ai-generated-content-mandates-labels-and-faster-takedowns-515505-2026-02-10

## India: advertising (ASCI influencer guidelines)

- ASCI's guidelines cover "virtual influencers": fictional computer-generated people with realistic human features.
- A virtual influencer must tell people upfront that they are not dealing with a real human.
- Any material connection with a brand needs a clear ad label. A platform's own disclosure tool is not enough by itself, and a disclosure only in the bio or at the end of a caption is likely to be missed.
- ASCI is a self-regulatory body. Its guidelines bind its members and are treated as the benchmark.

What that means here: today there are no brand deals, and the program blocks language that implies one. If you ever accept one, put "Ad" or "Paid partnership" at the start of the caption, use Instagram's paid-partnership label, and remove the matching phrases from `never_say` on purpose, not by accident.

Sources:
- https://www.ascionline.in/social/wp-content/uploads/2025/04/ASCI-Influencer-Guidelines.pdf
- https://chambers.com/articles/keeping-social-media-influence-in-check-asci-guidelines

## Platform rules that shape the design

- **You create the accounts.** Instagram's terms do not allow accounts to be created by automated means, so sign-up is done by hand.
- **Official APIs only.** No password bots, no scraping. Posting stays under the published daily limits.
- **Feeds.** Only headline, link, date and publisher are stored. No article text or pictures.
- **Products.** A product can be mentioned only after its official page has been read, and it is never drawn: an AI picture of a real product would get its shape and logo wrong.
- **Music.** A Reel's track comes only from Instagram's own audio library, attached by Instagram through its API. No song is downloaded, and none is mixed into a film. Films carry an original sound made by the studio.
