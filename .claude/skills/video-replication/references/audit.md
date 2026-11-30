# Audit: how Moovi sessions replicate videos today (2026-11-09)

Read: `scripts` ref-intake / ref-footage / ref-why, `ishaan-motion` references (why-not-what, backtracking "Copy it exactly",
lessons.md, ratchet, taste, checklist, look), the shared notes (3D Eye reference, police-ranks status), and the logged scores.

## What exists
| Piece | What it does | Where |
|---|---|---|
| `ref-intake.ts` | download, cut times (ffmpeg scene > 0.25), 1 fps contact sheets, 2 fps frames, voice, word timings | packages/engine/scripts |
| `ref-footage.ts` | fetches stock clips where the reference cuts to real footage (stops drawn stand-ins) | same |
| `ref-why.ts`, why-not-what.md | the WHY card (intent, beat logic, hierarchy, restraint, rule + variation test) | same, skill refs |
| backtracking.md "Copy it exactly" | first build is an exact copy: formation numbers, measure at 10 fps, pacing and sound copied, `?grid=` stills beside the reference | skill refs |
| quality ratchet, blind judge | a new film ships only above the best earlier film, judged blind; nothing under 8/10 | ratchet.md, checklist |
| speed gate (`preflight`, `grab`, `export`) | cost and render discipline | docs/agents/speed |
| rule sets from corrections | 0.6 palette, caption presets, "same silhouette" characters, 3D stays 3D, simple-nailed | lessons.md, taste.md |

## Where it is plain brute force
1. **Looking, not measuring.** Reference frames go to a model as contact sheets; "measure at 10 fps" is prose, done by eye. No tool
   returns a number for position, size, rotation, light or softness.
2. **No colour picker.** Colours are read from the picture by eye, or chosen by taste (rule 0.6 pushes toward a *new* palette even
   when the brief is "ditto"). No per-component palette, no measured grade, no LUT.
3. **Fonts are guessed.** The only method written down (c01, 2026-10-18) is zoom 5x and compare glyphs by eye, then ask Ishaan.
4. **No component inventory.** The reference is never split into character / scene / props / graphics / text, so one builder
   hand-builds everything and the weakest piece sets the score (character plateau at 5/10, 2026-10-23).
5. **Verification is by eye at film level.** Side-by-side stills and a blind judge on the finished film; no per-frame numeric
   compare (SSIM, colour delta), so a drifted blue or a 3 px shifted caption is never caught before the film is shown.
6. **Sampling is sparse and fixed.** 1 fps sheets and 2 fps frames, one pass; the first 2 s and cut frames get no extra density.

## Top failure causes of the 3/10 replications (from logged corrections)
1. **Interpreting instead of copying** (D1 card sky 2/10: a sphere of cards became a loose cloud; R-films re-skinned; Lincoln built in
   a new medium). Rebuild first, change later.
2. **Wrong picture kind** (a designed card replaced a real screen, 0/10; drawn stand-ins where the reference had footage; 3D
   references rebuilt in flat 2D; a ranks lineup read as a "day as" story).
3. **Wrong face and wrong colour from memory** (fonts, palettes re-derived by taste; "a reference's colour is a swatch" was
   then written as a rule, which fights ditto replication). The skill must separate "replicate" (copy the palette) from "new work" (new palette).
4. **Character and 3D craft below the reference** (blind scores 4-5 against 7.5 for the viral originals): decal eyes, stiff hands,
   rigs reused from the nearest film, no per-part comparison against the reference's crop.
5. **Complexity beyond what code can nail** (crowds, vast scenes, many sets) so every shot lands at 6-7.
6. **No numeric loop**, so errors surface only when Ishaan looks: hazy frames, captions off the safe area, a band of luma never measured.
7. **Access and format surprises**: yt-dlp refused with HTTP 429 on one Short (frames then read in the browser, 2 s apart,
   360x640 source); the brief's format and the reference's format disagreed and nobody wrote the essence in one line first.

## What the new skill changes
Components first, numbers for geometry and colour, a measured font match with a confidence, an always-on colour picker, a spec
a builder reads, and a render-compare-judge loop per frame. What it still lacks is listed in the skill's method.md ("Not built yet").
