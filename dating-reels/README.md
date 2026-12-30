# Simran Ki Chandigarh Diaries: daily Reels system

One host, one look, one voice, one new tiny story per day (15 to 30 s). Audience: adults. Every tip is respectful: consent, honesty, meet in public, respect a no. Never pickup tricks, manipulation or sexual content.

Files: `episodes.json` (scripts, owned by content), `character.py` (drawing), `make_reels.py` (renderer).

## 1. Character model sheet: Simran
- Age/vibe: mid-20s adult woman, confident, fun, energetic, Punjabi-style, a little filmy.
- Face: warm brown skin, big expressive eyes with bold liner, small smile, arched brows.
- Hair: long black braid (parandi tassel in marigold) over the left shoulder.
- Outfit (never changes): marigold kurta, teal palazzo or jeans, pink phulkari-style dupatta, white sneakers, small jhumkas.
- Props: tiny cream sling bag. No logos, no brand names.
- Body: simple rounded, flat vector shapes, ink outline 4 px, 1:1.6 head-to-body (cute, not realistic).
- Signature: a wink and a "oye!" opener. Same voice every day: warm, upbeat Indian-English/Hindi female voice, medium-fast pace.

## 2. Fixed style and palette
Flat 2D vector, bold outlines, soft shadows, 9:16 (1080x1920), 24 fps.

| Role | Colour |
|---|---|
| Background / night sky | plum `#2B1240` |
| Accent, hearts, dupatta | pink `#FF3D7F` |
| Highlights, kurta, subtitle key words | marigold `#FFB000` |
| Water, trees, secondary | teal `#0FB5AE` |
| Subtitle text, cards | cream `#FFF4E0` |
| Outlines, text on cream | ink `#1C1A20` |

Rules: max 4 colours per scene plus ink; location backdrops are simple stylised silhouettes (not photos, no real shop signs).

## 3. Repeatable episode formula (about 45 to 60 spoken words)
1. Hook (0 to 3 s): "Oye!" plus a location line, wide shot, wave.
2. Mini-story (3 to 12 s): one relatable moment at the place.
3. Tip (12 to 22 s): one practical, respectful tip, medium to close.
4. Punch line (22 to 26 s): a short quotable line, close-up, heart or wink.
5. CTA (last 4 s): "Single and from Chandigarh? Follow, comment, like, share." Change the question daily, keep the four verbs.

Checklist: 4 to 5 lines + CTA, numbers as words, one tip only, no business claims, no pressure.

## 4. Voice and subtitle guide
- Script: `say` (Devanagari) is spoken by TTS; `text` (Hinglish) is the on-screen subtitle.
- Language: simple Hindi with Punjabi touches (oye, suno, yaar, badhiya, chak de). Short sentences.
- TTS: one female Hindi voice for all days; speed about 1.0 to 1.05; 0.3 s pause between lines.
- Subtitles: max two lines, about 28 characters per line, bottom third (above the Instagram UI), cream text with ink outline, current key word in marigold.
- Music: soft upbeat instrumental, 12 to 15 percent volume under the voice. Use only royalty-free tracks.

## 5. Animation cues
- Walk cycle: 8 frames per loop (contact, down, passing, up, each side), 2 px head bob, braid and dupatta lag one frame. Background slides opposite for walking shots.
- Gestures (`action`): `walk` stride, `wave` right hand raised, `point` arm toward the side or the landmark, `laugh` head back and squint, `talk` open palms and a small nod, `shrug` shoulders up, `heart` hands form a heart and pink hearts float, `think` finger on chin with a "..." bubble, `wink` one eye closed plus sparkle.
- Framing (`framing`): `wide` full body and landmark (hooks, finales), `medium` waist-up (stories), `close` face and shoulders (tips and punch lines). Change framing every line; slow 3 percent push-in on close shots.
- Transitions: 6 frame whip-pan or heart wipe in pink between lines.

## 6. The 7-day calendar
| Day | Location | Topic |
|---|---|---|
| 1 | sukhna_lake | Meet in public first |
| 2 | rock_garden | Be honest about what you want |
| 3 | sector17_plaza | No means no |
| 4 | elante_mall | Plan the date together |
| 5 | rose_garden | Ask before touching or photos |
| 6 | sector_cafe | Do not ghost, send a kind no |
| 7 | panjab_university | Go slow, build trust |

Post at the same time daily (for example 7 pm IST). Posting is manual or via your own approved process; this system posts nothing.

## 7. Adding day 8 onwards
1. Copy the last object in `episodes.json`, bump `day`, pick a location (the seven keys repeat; new keys need a backdrop in `character.py`).
2. Write 4 to 5 lines plus `cta`, 45 to 60 words, with a new hook and a new CTA question.
3. Add `caption` and 5 hashtags. Run `python make_reels.py`.

Pool of 30 further ideas (tip in brackets):
1. Safe first-date sharing of live location with a friend
2. Compliment the person, not the body
3. Phone away for the first coffee
4. Do not compare to your ex
5. Split the bill if both prefer
6. Reply honestly if busy, not silent
7. Ask open questions, listen fully
8. Green flags vs red flags checklist
9. Know your boundaries before the date
10. Do not rush "I love you"
11. Dating after a breakup: heal first
12. Meeting the family: when is right
13. Long-distance (Chandigarh to abroad) honesty
14. Apology that really says sorry
15. Jealousy: talk, do not control
16. Do not read their phone
17. Money talk early and kindly
18. Friend-zone: say it clearly and kindly
19. Online profile: use real photos
20. Verify the match with a video call before meeting
21. Arrive on time, text if late
22. Choose a lit, busy place for evening dates
23. Own your hobbies, do not change for anyone
24. Handling rejection gracefully
25. Do not pressure for a commitment label
26. Respect a person's different religion or culture
27. Disagree without shouting
28. Say what you need, do not hint
29. Take consent for photos and posting on social media
30. Self-love day: be your own best date

## 8. Run it
```
cd "/Users/adquark/Documents/test folder/chandigarh-dating-reels"
python make_reels.py
```
Reads `episodes.json`, renders one MP4 per episode into the output folder set in `make_reels.py`. Check that script's header for dependencies (for example Pillow, a TTS engine, ffmpeg) and options. The tool never posts anywhere and uses no paid API.

## 9. Producing the same character in an external AI video tool
Honest note: a text prompt alone does not give a video; you need a video tool. These prompts give you consistent output elsewhere. Use the same seed or reference image for every clip.

### Master prompt (copy-paste)
```
2D flat vector animated reel, vertical 9:16. Character: Simran, adult woman mid-20s, confident, fun, energetic Punjabi-style host. Warm brown skin, big expressive eyes with bold liner, long black braid with marigold tassel on left shoulder, marigold kurta, teal palazzo, pink phulkari-style dupatta, white sneakers, small jhumkas, cream sling bag. Bold ink outlines (#1C1A20), flat colours only from palette: plum #2B1240, pink #FF3D7F, marigold #FFB000, teal #0FB5AE, cream #FFF4E0. She walks through the location, talks straight to camera with lively hand gestures and a wink, smooth 8-frame walk cycle. Same character, outfit and style in every shot. No logos, no text in the scene, no real brands, wholesome tone. Duration 5 to 8 seconds per clip.
```

### Per-location scene prompts (add after the master prompt)
- sukhna_lake: "Sunrise at a calm lake promenade, teal water, hazy hills, boats as simple shapes, she walks along the railing and waves."
- rock_garden: "Whimsical garden of stacked stone figures and arches in warm marigold light, she walks through an arch and laughs."
- sector17_plaza: "Open pedestrian plaza with fountain and generic shop fronts (no signs), evening, pink and marigold lights, she points around."
- elante_mall: "Modern glass mall interior, escalators, plum and pink neon, generic shops, she strolls and thinks, then smiles."
- rose_garden: "Rows of pink and red roses, pergolas, golden hour, falling petals, she makes a heart with her hands."
- sector_cafe: "Cosy neighbourhood cafe with a small table, two steaming chai cups, cream and marigold tones, she shrugs, then talks warmly."
- panjab_university: "Tree-lined campus avenue, red-brick style buildings, teal leaves, she walks slowly, then looks at camera calmly."

Add the day's spoken line in the tool's voice or lip-sync field using the `say` text, and finish the ending card: "Single and from Chandigarh? Follow, comment, like, share."
