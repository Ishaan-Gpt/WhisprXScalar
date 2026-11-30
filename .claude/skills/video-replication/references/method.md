# Method: the WHAT pipeline (static frames)

```
video ──extract_frames──> frames + index (1 fps, dense first 2 s, every cut)
frame ──palette────────> global OKLCH palette + ramps + grade stats
      ──segment────────> components: mask, bbox, rotated rect, polygon outline (holes), OKLab plane fill, light direction,
                         edge softness, texture energy, per-component palette
      ──fonts──────────> per text box: face, size_px, tracking_px, ink colour, outline, IoU + confidence
      ──spec_build─────> <frame>.spec.json  (iterate.py writes it)
spec  ──rebuild────────> pixels drawn from the spec ALONE (proves the spec is sufficient)
      ──compare────────> SSIM, PSNR, OKLab dE (x100; 1 is about a just-noticeable difference), per-component, LPIPS if installed
      ──refine─────────> split failing components, re-render; stop at the region budget or when SSIM falls
      ──judge_sheet────> blind A/B for a judge subagent; gate 8/10
builder reads the spec ──> three.js / canvas / Remotion rebuild  ──> same compare + judge loop on the builder's render
```

## What each step is, and its limit
- **Sampling** is by the clock and by cuts (histogram distance in HSV, threshold 0.45). Dissolves and whip pans can hide a cut: look at the sheet.
- **Palette**: k-means in OKLab (perceptual, so a dark red and a bright red do not merge), roles by weight and hue distance
  (dominant, support 40 deg or more away, accent under 10 percent and most chromatic, neutrals under chroma 0.03). Ramps keep each
  hue and clip chroma into sRGB per lightness step.
- **Grade stats**: black and white point (1st and 99th percentile of OKLab L), contrast (std of L), saturation (mean and p95 chroma),
  tint in shadows, mids and highs (mean a,b). **LUT**: a LUT needs a before and an after. `grade.py fit` maps the BUILDER's
  neutral render to the reference. Self-test on a known grade: error 4.03 down to 0.34 on pixels the fit never saw.
  Fitting a LUT between a rebuilt trace and the reference gives no gain (the error there is shape, not grade).
- **Components** are spatially compact k-means regions in OKLab (L weighted 1.4) plus position. Good for flat and softly shaded
  surfaces (sky, wall, shirt); weak on fine texture (gravel, grass, hair) and on a character's anatomy: it will cut one character
  into many regions with no names. A semantic mask (SAM 2) is the upgrade; the spec keeps the same fields.
- **Geometry**: position (centroid, bbox), size, rotation (rotated rect), outline polygons with holes at epsilon 1 px, and a colour
  PLANE per component (OKLab value = c0 + gx*dx + gy*dy). Light direction = the direction in which lightness rises across the
  component (image degrees, 0 right, 90 down); None if flat. Perspective, mesh proportions and 3D pose are NOT measured by
  this version: for a 3D character or prop use the reference's frames as the target for a three.js rig and compare with the same loop.
- **Fonts**: the string is supplied (an LLM or OCR reads it), the face is measured by rendering every candidate at the size that
  matches the ink height, solving the tracking that matches the width, and taking mask IoU. Weight is the file's. Shadow and
  outline: outline is detected (dark ring), shadow is not yet.
- **Verification** is where the old process was blind. Numbers catch drift; the judge catches smear. Both are required.

## Reading the numbers
SSIM at or above 0.90 and mean dE at or below 2.5 (p95 at or below 6) is the starting frame gate; it means "closely traced",
not "indistinguishable". See first-proof.md for frames that pass and look wrong.

## Not built yet (ask Ishaan)
Motion (per-component paths, easing, camera), 3D mesh and perspective recovery, depth layers, shadow and glow parameters,
a Remotion/three.js builder that reads the spec, and job B (why).
