# First proof (2026-11-09): one public Short, 8 frames, measured honestly

Reference: Zack D. Films Short "Making Butter With A Relay Baton" (public, 40 s, fetched at 360x640: yt-dlp offered only that size
without login; stored in a temp folder, never committed). 8 frames at 1 s, 3 s, 7 s, 11 s, 14 s, 18 s, 22 s, 26 s. Realistic 3D scenes with a bold
white caption (black outline) at the bottom. Run: `iterate.py` with the caption strings read by me.

| Frame | Regions | SSIM | PSNR dB | dE mean | dE p95 | Numeric gate | Caption face (best Windows match, IoU, confidence) |
|---|---|---|---|---|---|---|---|
| f00030 | 158 | 0.927 | 25.2 | 1.98 | 5.6 | pass | Candara Bold 0.73 medium |
| f00090 | 170 | 0.927 | 26.2 | 2.07 | 5.6 | pass | Pagul Bold 0.75 medium |
| f00210 | 424 | 0.866 | 21.9 | 2.72 | 10.1 | fail | Tahoma Bold 0.85 high |
| f00330 | 503 | 0.883 | 23.2 | 2.21 | 8.9 | fail | Verdana Bold 0.80 high |
| f00420 | 15 | 0.966 | 25.8 | 0.90 | 3.6 | pass | none (light ground, caption mask failed) |
| f00539 | 785 | 0.901 | 22.2 | 2.62 | 10.8 | fail | Harlow 0.44 low |
| f00659 | 896 | 0.792 | 21.4 | 2.96 | 10.1 | fail | Verdana Bold 0.85 high |
| f00779 | 692 | 0.784 | 24.4 | 2.32 | 6.8 | fail | Trebuchet Bold 0.72 medium |

Blind judge (a subagent that saw only an A/B sheet, order randomised): picked the real frame correctly on 4 of 4 sheets
(70-95% sure) and scored the copies **4, 2, 4, 6 out of 10** (f00030, f00420, f00659, f00779). Gate is 8. **Nothing here is
pixel-perfect and nothing passes the judge.**

## What this proves
- The pipeline runs end to end in 12-70 s a frame on CPU (no GPU), writes a spec, rebuilds from the spec alone, and scores it.
- Flat and soft areas (sky, tracksuit, shirt, jacket) trace well; the colours are right (dE about 2).
- **A passing number can hide a bad copy:** f00420 passed (SSIM 0.97) but the judge gave 2, because the caption was missing and the
  molecules were flat cut-outs. So the judge is a required gate, and text missing is a hard fail whatever SSIM says.

## What failed
1. **Fine detail and texture** (gravel, grass, hair, folds, facial features, "Facts" label text): region fills cannot hold them;
   shattering into more regions makes SSIM fall (stopped at the 400-region budget). They need textures or assets in the builder, or a
   real 3D character; the spec reports where (`texture.high_freq_energy`, failing components).
2. **Anatomy and objects are unnamed regions.** The k-means components cut a child into dozens of pieces. SAM 2 (or a
   VLM naming boxes) is the next upgrade; it needs a download and more disk, so it was not run here.
3. **Font identification is unreliable with only Windows fonts.** The same caption style matched five different faces in five frames, and the
   confidence label "high" was wrong on at least four of them (they cannot all be right). Treat font results as a
   shortlist until a google/fonts clone is used and the per-frame answers agree; a consistency check across frames is the quick win.
4. **Light-ground captions** (f00420) were not found by the mask; shadows are not measured; 3D perspective and mesh proportions are not measured.
5. LUT fit works when there is a true before and after (self-test dE 4.03 to 0.34 on unseen pixels) but gives nothing when fitted
   between a traced rebuild and the reference.
6. Source resolution is 360x640, so "pixel-perfect" at 720x1280 is impossible from this source anyway; ask for a higher-quality file.
