# Brand guide

> **The name is not settled.** "Myra Veda" is already an Indian beauty brand with its own Instagram account. Read `docs/COMPLIANCE.md` before creating any account. Everything here follows the name in `identity/identity_profile.json`; `python -m myra rename "First Last"` and `python brand/build_assets.py` redo it.

**Idea:** quiet luxury, modern Indian elegance. For the initials M and V the mark is an M that already contains the V. Other initials are set in the serif.

**In one paragraph:** a fictional, AI-generated young woman from a Chandigarh business family, shown through unhurried mornings, private lessons, careful dressing and travel she plans around light and season. She notices craft and proportion, never price. She is always labelled as fictional.

| Colour | Hex | Use |
|---|---|---|
| Warm ivory | `#F8F3EA` | Main background |
| Champagne | `#E9DCC7` | Second background |
| Espresso | `#2B1D15` | Text, dark backgrounds |
| Soft gold | `#B08D57` | The V in the mark. Nowhere else |
| Deep black | `#14100D` | Rare, for contrast |

**Type:** Bodoni Moda for headlines, Hanken Grotesk for everything else. Both are free (SIL Open Font License).

**Photos:** real skin, window light, one clear subject, unbranded clothes. No filters, glitter or stacked text.

**Feed layout:** the grid reads in rows of three. In each row: one portrait, one place or room, one detail (hands, fabric, a table). Never two portraits with the same crop side by side. Carousels open on the widest picture. The three intro slides stay pinned at the top.

**Voice:** short, dry, warm. She notices things and rarely gives advice. No exclamation marks, no emojis in captions.

**Always:** say she is fictional and AI-generated. **Never:** real sponsorships, purchases, prices or visits.

## Assets (`brand/assets/`)

- `profile_monogram.png`: use until the master face is chosen, then switch to her portrait
- `youtube_banner.png`: text sits inside the area visible on phones
- `pinned_intro_1` to `3`: the first post. It says plainly that she isn't real
- `highlight_*`: eight covers
- `story_*`: three frames with a transparent photo window

Rebuild them all with `python brand/build_assets.py`.
