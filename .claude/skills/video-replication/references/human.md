# Humans: rebuilding a reference CG person on a CPU (the hard core of replication)

Everything here runs on Ishaan's PC (no NVIDIA GPU): MediaPipe (CPU), numpy/scipy, Blender 5.2 + MPFB (MakeHuman, CC0 assets).
No SMPL/FLAME (non-commercial licences). No reference pixels end up in the film; they are only the target of the fits.

## Pipeline (scripts/)
1. `face_landmarks.py` - 478 landmarks + 52 expression scores per reference frame (pick sharp, frontal, well-lit frames; 2-4 of them).
2. `blender_head.py basis` - build the MPFB head (macro: gender, age, race mix, weight), render it frontally, export head vertices and
   EVERY face target (head, forehead, brows, eyes, nose, mouth, cheek, chin, ears, neck = 290) plus the 34 expression units of the
   race as per-vertex deltas (loaded at weight 1 and read back, so MPFB's own conventions are exact).
3. `fit_face.py` - landmark correspondence by running the SAME detector on the head render (front-most vertex under each landmark),
   then a joint least-squares fit: one identity (target weights in [0,1], ridge) + per-frame expression units + per-frame camera +
   shared focal. Mouth landmarks down-weighted so a smile is not baked into identity.
4. `blender_head_loop.py` - ONE Blender session, build once, render many: skin (MPFB skin group: colorMixIn tint + strength,
   Brightness, Contrast, Roughness, Clearcoat 0), key light energy + direction (azimuth, elevation), fill, hair melanin, and live
   shape-key sliders (cheek volume, head fat, nose width, eye slit, smile) by coordinate descent on landmark-region colours (OKLab)
   + SSIM and gradient-SSIM of the face crop.
5. Procedural strand hair in `blender_head.py` (`proc_hair`): scalp from the head mesh above the fitted hairline, density and length
   vertex groups (dense crown, short faded sides), curl kink, Principled Hair BSDF by melanin.

## Measured so far (Zack D. butter Short, denim man, frame 1118, face 130 px wide)
- Landmark fit: 2.87 px (base MPFB) -> 1.20 px median over 3 frames; on the final render 1.10 px, face size within 3.5 percent.
- Appearance loop: region colour error 121 -> 30 (cheeks, forehead, nose about 2-3.5 = near the eye's threshold).
- Hair shape IoU: MPFB short02 cards much worse than strands; strands 0.49 after a hairline/length search.

- Photometric fit (`photofit.py`, PyTorch CPU, 32 s): photo error 0.104 -> 0.018 with landmarks held at 1.5 px, but the shape moved
  at most 5 mm and the render barely changed: at 130 px face width, lighting/albedo explain most of the pixels. Worth it at 1080p.
- Hair search (strands, measured): hair-mask IoU 0.24 -> 0.58, head-crop SSIM 0.42 -> 0.72 (sky background matched too).

## The likeness metric (use it; SSIM is not likeness)
`scripts/idscore.py`: FaceNet (InceptionResnetV1, VGGFace2) identity embeddings on CPU, faces aligned by MediaPipe landmarks.
Measured on the denim man: other frames of the SAME man 0.93-0.94; plain MPFB head 0.22; best fitted head so far 0.55;
a slider run that maximised SSIM gave puffy cheeks and DROPPED identity to 0.42. Gates: 9/10 = identity 0.85 or more,
95 percent = 0.89 or more (against 0.93 for the same person). `idscore.py --serve <port> --ref <png>` keeps the model loaded;
`blender_head_loop.py` scores each render through it (regions file: id_port, w_id) and optimises sliders for identity.

## Lessons (each cost a round)
- **Find the skin material through the body object**, never by name: MPFB names it after the human ('head.body'), so a lookup of
  'Human.body' silently changed nothing and every "skin" gain in four loops came from the lights.
- **Free disk before long fits.** The disk hit 54 MB free mid-run (another process); renders and pip installs fail silently then.
- **Blender particle hair in advanced mode: length comes from the emission velocity** (default normal factor 0.0065, not 1.0;
  1.0 made every strand ~150x too long). Set velocities on that scale or leave them at the default.
- **Landmarks are necessary, not sufficient.** At 1.1 px landmark error the face still did not look like him: MediaPipe returns a
  smoothed plausible face, blind to cheek fullness, brow thickness, lid shape, smile. Likeness needs a pixel term (SSIM on the face
  crop and on its gradients) and live sliders for those features.
- **Focal and depth trade off** on a near-frontal face (1108 px vs 1619 px fitted equally well); perspective changes how full a face
  looks, so the pixel/silhouette term must settle it.
- **MediaPipe pose fails on tightly cropped CG framing** (it put a nose on a milk carton); use silhouette fitting for cropped people.
- **Fit inside one Blender session.** Building an MPFB human costs about 20-40 s; a re-render inside the session costs about 2-3 s.
- **MPFB clothes and hair are the ceiling**, not its bodies: no denim jacket, no puffer, no cap, card hair. Clothes and hair are
  built in code (strands; shells offset from the body, cloth-like materials).

## Next (in order of visual weight)
eyes (sclera tone, lid squint), brows (thick, dark), hair colour/shape (near-black, faded sides), face fullness via the pixel term,
then clothing (denim jacket shell, black tee, lanyard + whistle), hands and the held prop, then the body pose by silhouette.
