# Tools for replicating a reference video's frames as code

Checked 2026-11-09. Stars, licence and last-push date come from `gh api repos/OWNER/REPO` unless marked "unverified".
"Win+GPU" means: runs on Windows with a modest GPU? (yes / no / CPU-ok). Verdicts: use / maybe / skip.
Licence "NOASSERTION" means GitHub could not read one licence file; read the repo before shipping anything built on it.

## (a) Video analysis

| Rank | Tool | Stars | Licence | What it does | Win+GPU | Verdict |
|---|---|---|---|---|---|---|
| 1 | [PySceneDetect](https://github.com/Breakthrough/PySceneDetect) | 5,407 | BSD-3 | Finds shot cuts and fades; gives the shot list | CPU-ok | use |
| 2 | [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR) | 92,435 | Apache-2.0 | Best all-round OCR: text, boxes, many languages | CPU-ok (GPU faster) | use |
| 3 | [Tesseract](https://github.com/tesseract-ocr/tesseract) | 77,412 | Apache-2.0 | Classic OCR; fine on clean big text, weak on styled text | CPU-ok | maybe (fallback) |
| 4 | [Depth Anything V2](https://github.com/DepthAnything/Depth-Anything-V2) | 9,113 | Apache-2.0 | One-image depth map; gives layer order for 2.5D scenes. Only the Small model is Apache; larger ones are CC-BY-NC per the model cards (unverified here) | yes (Small is light) | use |
| 5 | [SAM 2](https://github.com/facebookresearch/sam2) | 20,113 | Apache-2.0 | Segments objects in images and tracks them through video | yes with 6-8 GB VRAM (small/tiny models) | use |
| 6 | [MobileSAM](https://github.com/ChaoningZhang/MobileSAM) | 5,912 | Apache-2.0 | Small, fast SAM 1 for single frames | CPU-ok | maybe |
| 7 | [SAM 3](https://github.com/facebookresearch/sam3) | 12,241 | NOASSERTION (SAM licence, read it) | Segments by text prompt ("the red hand") | needs a bigger GPU; unverified on small ones | maybe |
| 8 | [EasyOCR](https://github.com/JaidedAI/EasyOCR) | 30,131 | Apache-2.0 | Simple OCR, easy install | CPU-ok | maybe |
| 9 | [docTR](https://github.com/mindee/doctr) | 6,424 | Apache-2.0 | Document OCR; weaker on video text | CPU-ok | skip (PaddleOCR wins) |
| 10 | [Qwen2.5-VL](https://github.com/QwenLM/Qwen2.5-VL) | 20,180 | Apache-2.0 | Video-capable vision-language model; dense captions of a frame ("what is on screen") | small sizes (3B, 7B quantised) yes; big no | use (small size) |
| 11 | [Co-Tracker](https://github.com/facebookresearch/co-tracker) | 5,192 | NOASSERTION | Tracks points through video; gives motion paths | yes | maybe |
| 12 | [FastSAM](https://github.com/CASIA-IVA-Lab/FastSAM) | 8,432 | AGPL-3.0 | Fast segmentation; AGPL and last push 2024-07 | yes | skip |
| - | [OpenCV](https://github.com/opencv/opencv) | 91,485 | Apache-2.0 | Frame sampling, optical flow, k-means, template matching, edges. The glue for everything | CPU-ok | use |
| - | [FFmpeg](https://github.com/FFmpeg/FFmpeg) | 66,758 | NOASSERTION (LGPL/GPL by build) | Frame grabs at exact times, scene filter | CPU-ok | use |
| - | [yt-dlp](https://github.com/yt-dlp/yt-dlp) | 206,190 | Unlicense | Fetch the reference video | CPU-ok | use |

Notes: Qwen3-VL is the newer family; the `gh` query for `QwenLM/Qwen3-VL` returned the same numbers as Qwen2.5-VL, which looks like a redirect or rename, so treat Qwen3-VL as unverified. Ultralytics YOLO ([63,220 stars](https://github.com/ultralytics/ultralytics), AGPL-3.0) detects objects fast but AGPL makes it a poor fit; skip.

## (b) Colour palette and grade extraction

| Rank | Tool | Stars | Licence | What it does | Win+GPU | Verdict |
|---|---|---|---|---|---|---|
| 1 | [coloraide](https://github.com/facelessuser/coloraide) | 365 | MIT | Pure Python colour maths with OKLab/OKLCH, gamut mapping; build the tint ramps | CPU-ok | use |
| 2 | OpenCV k-means (above) or scikit-learn k-means on OKLab pixels | n/a | Apache-2.0 / BSD | Our own 20-line palette extractor in OKLab; better than the median-cut libs because it works in a perceptual space | CPU-ok | use |
| 3 | [colour-science](https://github.com/colour-science/colour) | 2,686 | BSD-3 | Serious colour science: transfers, LUT read/write, CAT, tone curves | CPU-ok | use (for LUTs and grade fits) |
| 4 | [color-thief (JS)](https://github.com/lokesh/color-thief) | 13,664 | MIT | Dominant colour and palette in the browser/Node; median cut in sRGB | CPU-ok | maybe |
| 5 | [node-vibrant](https://github.com/Vibrant-Colors/node-vibrant) | 2,455 | none listed | Named swatches (Vibrant, Muted, ...) | CPU-ok | skip |
| 6 | [color-thief-py](https://github.com/fengsp/color-thief-py) | 1,109 | NOASSERTION | Python port; last push 2022 | CPU-ok | skip |

Grade/LUT extraction: no popular single-purpose repo found. The practical method is histogram or mean/std matching (Reinhard transfer in Lab, or a 3D LUT fitted by least squares on paired frames) with colour-science + NumPy. We already export grades as exact 3D LUTs (`scripts/grade-lut.ts`), so extraction means fitting that same LUT format. A GitHub search for "lut extraction color transfer" returned nothing useful.

## (c) Font identification from an image of text

Honest picture: no strong, popular, maintained open-source font identifier exists. The best method is our own: OCR the text, crop the line, render the same words in each candidate Google Font, and compare (shape distance, or embedding distance from DINOv2). Use a classifier only to shortlist.

| Rank | Tool | Stars | Licence | What it does | Win+GPU | Verdict |
|---|---|---|---|---|---|---|
| 1 | [google/fonts](https://github.com/google/fonts) (candidate set) | 20,739 | per font (mostly OFL) | The free font library to render candidates from | CPU-ok | use |
| 2 | [mixfont/lens](https://github.com/mixfont/lens) | 43 | none listed (check before use) | Open-weight font identifier trained on Google/open fonts; newest and most on target | probably CPU-ok, untested by me | maybe (test it) |
| 3 | [storia-ai/font-classify](https://github.com/storia-ai/font-classify) | 149 | none listed | Classifier over ~3,000 Google Fonts; last push 2024-03 | CPU-ok | maybe |
| 4 | [DINOv2](https://github.com/facebookresearch/dinov2) | 13,515 | Apache-2.0 | Image embeddings for render-and-compare matching | yes | use (as the comparer) |
| 5 | [robinreni96/Font_Recognition-DeepFont](https://github.com/robinreni96/Font_Recognition-DeepFont) | 281 | MIT | Student DeepFont reimplementation; small font set, not production | yes | skip |
| 6 | [gaborcselle/font-identifier](https://github.com/gaborcselle/font-identifier) | 34 | MIT | 2023 hobby classifier (also on Hugging Face) | CPU-ok | skip |
| 7 | WhatTheFont (MyFonts) | closed source | proprietary | The famous one; web upload only, no usable API | n/a | skip (not open) |

## (d) Reconstructing a frame as code

| Rank | Tool | Stars | Licence | What it does | Win+GPU | Verdict |
|---|---|---|---|---|---|---|
| 1 | [vtracer](https://github.com/visioncortex/vtracer) | 7,484 | MIT | Colour image to SVG; fast, layered output; Rust with Python and web builds | CPU-ok | use |
| 2 | [potrace](https://potrace.sourceforge.net/) (GitHub mirrors, e.g. kilobtye/potrace, 347 stars) | official home is SourceForge, so unverified | GPL-2 | Best black-and-white tracer (logos, silhouettes). GPL: call it as a separate tool, do not link it | CPU-ok | maybe |
| 3 | [screenshot-to-code](https://github.com/abi/screenshot-to-code) | 81,099 | MIT | Screenshot to HTML/CSS/React using a vision LLM; right idea for UI-type frames, needs a model key | CPU-ok (cloud model) | use for UI frames |
| 4 | [TripoSR](https://github.com/VAST-AI-Research/TripoSR) | 7,337 | MIT | One image to a rough 3D mesh in seconds | yes, about 6-8 GB VRAM | maybe (props only) |
| 5 | [Hunyuan3D-2](https://github.com/Tencent-Hunyuan/Hunyuan3D-2) | 15,353 | NOASSERTION (Tencent community licence, regional limits) | Higher-quality image to textured 3D | heavy; tight on a modest GPU | maybe |
| 6 | [InstantMesh](https://github.com/TencentARC/InstantMesh) | 4,593 | Apache-2.0 | Image to mesh; last push 2025-01 | needs about 16 GB VRAM | skip |
| 7 | [COLMAP](https://github.com/colmap/colmap) | 13,177 | NOASSERTION (BSD-style) | Camera poses and sparse 3D from many frames; only works if the camera moves through a static scene | CPU-ok (GPU faster) | maybe |
| 8 | [3D Gaussian Splatting](https://github.com/graphdeco-inria/gaussian-splatting) | 24,438 | NOASSERTION (non-commercial research licence) | Photoreal scene from many frames; licence blocks commercial use | needs a strong CUDA GPU | skip |
| 9 | [LIVE](https://github.com/Picsart-AI-Research/LIVE-Layerwise-Image-Vectorization) | 634 | Apache-2.0 | Layer-by-layer differentiable vectorisation; slow, last push 2024-02 | needs CUDA | skip |
| 10 | [DiffVG](https://github.com/BachiLi/diffvg) | 1,291 | Apache-2.0 | Differentiable vector renderer, the engine under LIVE. Hard to build on Windows | no (painful) | skip |

Not found: no popular repo for "video to Remotion or three.js code" (`gh search` returned nothing). The route that works is ours: a vision model reads the frames (Qwen2.5-VL, or Claude) and we write the Remotion/three.js ourselves. Remotion itself was not checked here.

## (e) Video style transfer and replication

| Rank | Tool | Stars | Licence | What it does | Win+GPU | Verdict |
|---|---|---|---|---|---|---|
| 1 | [Wan 2.1](https://github.com/Wan-Video/Wan2.1) | 17,406 | Apache-2.0 | Open video generation; the 1.3B model fits about 8 GB | yes (1.3B model) | maybe; but our rule is films made 100% in code, no generated images |
| 2 | [ControlNet](https://github.com/lllyasviel/ControlNet) | 34,153 | Apache-2.0 | Guides image generation by depth, edges, pose; last push 2024-02 | yes (SD 1.5) | skip (same rule) |
| 3 | [CogVideo](https://github.com/zai-org/CogVideo) | 13,189 | Apache-2.0 | Video generation | heavy | skip |

Honest take: neural style transfer does not help a code-built film. Everything in (e) produces pixels, not code. Treat it as reference viewing only.

## Top picks (12)

1. **PySceneDetect** - cuts the reference into shots, the first step of every analysis.
2. **FFmpeg + yt-dlp** - fetch the video and grab exact frames; everything else eats those frames.
3. **PaddleOCR** - reads on-screen text and boxes; the start of font matching.
4. **Qwen2.5-VL (3B/7B)** - describes each frame and its layout locally; Claude can do the same through the API.
5. **SAM 2** - cuts out objects and tracks them, so each layer can be rebuilt as a shape.
6. **Depth Anything V2 (Small)** - depth per frame, to set layer order and parallax.
7. **coloraide + OpenCV k-means in OKLab** - palette and tint ramps in a perceptual space (our colour rule needs OKLCH).
8. **colour-science** - fit and write the grade as a LUT.
9. **vtracer** - turn flat or graphic frames into SVG shapes to drop into canvas/Remotion.
10. **google/fonts + DINOv2 render-and-compare, with mixfont/lens as a shortlister** - the only approach that honestly identifies fonts today.
11. **screenshot-to-code** - for frames that show a UI or a web page.
12. **TripoSR** - only for a single 3D prop from one picture.

## Unverified / could not check

- Stars for potrace's official home (SourceForge, not on GitHub), Remotion, Pillow, scikit-learn, DINOv2 weight licences and Depth Anything V2's larger-model licences were not checked.
- `extcolors` (Python) did not resolve under the owners I tried; a `gh search` found only a conda feedstock. Unverified.
- `QwenLM/Qwen3-VL` returned the same stats as Qwen2.5-VL (likely a redirect); Qwen3-VL's own numbers are unverified.
- VRAM figures and "runs on Windows" answers come from model-card knowledge, not from running anything. Nothing was installed or tested.
- mixfont/lens and storia-ai/font-classify show no licence on GitHub; "none listed" is not the same as free to use. Read the repo and weights licence first.
- Font-ID accuracy was not measured. Lens's training-set size is the vendor's own claim.
- Many web search results for font tools were SEO pages and were ignored.
- DeepFont reimplementations found were small student repos (281 stars at most).
