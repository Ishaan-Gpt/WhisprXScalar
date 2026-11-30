---
name: video-replication
description: Ishaan's method for REPLICATING a reference video (or Short) as code, in two separate jobs. Job A (WHAT) decomposes a reference's frames into measured components and a machine-readable spec (geometry, palette, grade, fonts, light) so a builder can rebuild them ditto, then verifies the rebuild numerically and with a blind judge. Job B (WHY, not built yet) extracts the style principles. Use it whenever Ishaan sends a reference and says "replicate", "ditto", "copy it exactly", "pixel perfect", "same as this", or names a channel (for example Zack D. Films) to match. Trigger on "replicate", "ditto", "clone this reference", "rebuild this frame", "match this look", "extract the palette/font from".
---

# Video replication (job A: static frames + motion, v0.2.0)

Why it exists: replications kept scoring about 3/10 because sessions brute-forced the picture by eye (contact sheets, "measure at 10 fps"
in prose, a font guessed from memory, a palette chosen by taste) instead of decomposing it. This skill makes the decomposition a
pipeline of deterministic tools; an LLM only names things and judges. Read `references/method.md` first, `references/spec-schema.md`
before you build from a spec, `references/first-proof.md` for what the tools measured on a real Short and where they fail.

Two jobs, never mixed (see `ishaan-motion` why-not-what.md): **A = WHAT** (this skill's pipeline, a ditto copy of one reference).
**B = WHY** (principles, so a new film follows the style with new content; not built, ask Ishaan before starting it).
A replication copies the reference palette exactly by design; the ban on AI-default palettes applies to OUR new work only.

## Run it (Windows, Python 3.13 with numpy, opencv-python, Pillow, scipy, scikit-learn; no GPU needed)
```
PY=C:/Users/ISHAAN/AppData/Local/Programs/Python/Python313/python.exe   S=~/.claude/skills/video-replication/scripts
yt-dlp -f "bv*[height<=720]+ba/b[height<=720]" -o ref.mp4 <public url>      # public only, small temp folder, never committed
$PY $S/extract_frames.py ref.mp4 frames            # 1 fps + 5 fps for the first 2 s + a frame on every cut -> frames/index.json
$PY $S/palette.py frames/f00030.png                # whole-frame palette, OKLCH ramps, grade stats (no LLM)
$PY $S/fonts.py detect frames/f00030.png           # text boxes; YOU read the string, the tool measures face/size/tracking
$PY $S/fonts.py match frames/f00030.png --bbox 101 489 158 26 --text "heavy cream" [--fonts-dir <google/fonts clone>]
$PY $S/iterate.py frames/f00030.png out --texts texts.json   # segment -> spec -> rebuild from spec -> compare -> refine
$PY $S/judge_sheet.py frames/f00030.png out/f00030.rebuilt.png judge.png   # blind A/B sheet for the judge
$PY $S/grade.py fit <builder-render.png> <reference.png> look.cube          # measured LUT (needs a before and an after)
```
Motion (read `references/motion.md` first; every tool there has a known-answer test, run it after any change):
```
$PY $S/shots.py ref.mp4 shots.json                                  # shots, whips, hard cuts (then CHECK each boundary on a strip)
$PY $S/track.py ref.mp4 <start> <end> track.json --box name x y w h  # camera first, then objects by appearance (or --blobs)
$PY $S/easing.py track.json                                          # moves, holds, sub-frame timing, bezier/spring/named easing
$PY $S/solve_camera.py ref.mp4 <start> <end> cam.json                # 3D camera path + focal for Blender
$PY $S/synth_motion.py work/  ;  $PY $S/synth_camera.py work/       # known-answer tests
```
Outputs per frame: `<name>.spec.json` (the contract), `.rebuilt.png`, `.diff.png` (reference | rebuilt | colour-error heat), `.scores.json`.

## The bar (Ishaan, 2026-11-09)
**10/10, on the hardest reference.** The skill exists to replicate anything at 10/10: a blind judge cannot tell the copy from
the original at viewing size, and the FOREGROUND numbers pass (a flat background flatters full-frame SSIM: the molecules shot
read 0.96 full-frame and 0.66 on the spheres). Never swap the reference for an easier one and never lower the gate to 8. When
this PC cannot reach 10 (no NVIDIA GPU), name the fastest route that can (cloud GPU, same-class assets, measured lens, light
and motion), with its cost and time. "Pixel-identical" is claimed only when measured.

**Breadth-first, full video every round (Ishaan, 2026-11-09; replaces "show nothing under 95").** Bring every element (camera, set,
props, every person, motion, captions, light) to the same level together, then raise them all together (70, 80, 90...). Each
round ends with the FULL rendered video (480p in test rounds) and per-element scores sent to Ishaan. Never polish one element
past the others.

## The rules (each one exists because skipping it cost a score)
1. **Frame set first.** 1 fps, plus 5 fps for the first 2 s, plus every cut. Look at the sheet; list what KIND of picture is on screen
   (real footage / 3D / 2D / UI / text) before building. The medium of the reference is the medium of the copy.
2. **Name the components, then measure each.** `kind` is the one thing you or an LLM write (character3d, char2d, background, prop,
   motion-graphic, text, logo, ui); every number comes from a tool.
3. **Colour is measured, not chosen.** Palette per frame and per component, as OKLCH ramps, plus the grade; copy it exactly.
4. **Fonts are matched by rendering, with a confidence.** Below IoU 0.55 say "unknown" and ask for the font; never claim a face
   from a low match. With only the Windows fonts the match is weak: point `--fonts-dir` at a google/fonts clone for real coverage.
5. **A number is not a pass.** SSIM and colour delta are necessary, not sufficient: a vector trace of a photo can pass them and
   still look like a smear (first-proof.md shows it). The gate is: numbers AND a blind judge at 8/10 or more on the frame
   (judge_sheet.py, judge never told which is which). Do not claim pixel-perfect unless measured; say the numbers.
6. **Region budget.** The loop stops at 400 components or when SSIM stops improving; leftover error is texture, noise or soft
   shading that needs a procedural or asset answer in the builder (a gravel texture, a grain pass), not more polygons.
7. **Real footage stays real.** Where the reference shows a photographic or 3D-rendered picture that code cannot nail, say so, and
   either use the footage tools (`scripts/ref-footage.ts` in Moovi) or ask Ishaan; never draw a stand-in.
8. **Speed gate and disk.** Moovi films still pass `docs/agents/speed/preflight.mjs`. Reference media lives in a temp folder, is
   never committed, and nothing is deleted permanently.
9. Defaults here (pass gates in `compare.py` GATE, 5 softening sigmas, 14 start regions, 400-region budget) are starting numbers,
   not taste; Ishaan may change them.

## Optional upgrades, in order of payoff (see references/tools.md, the ranked list)
SAM 2 or MobileSAM masks in place of the k-means regions (segment.py only needs masks); PaddleOCR for the string; a google/fonts
clone for font coverage; LPIPS (compare.py uses it automatically if `lpips` is installed); Depth Anything V2 Small for layer order;
vtracer for clean vector outlines of flat shapes. Motion (job A's second phase) and job B are not built yet.
