# Motion: extracting exact timing, easing and camera (job A, phase 2)

Research behind this: `docs/agents/replication-skill/MOTION-RESEARCH.md` and `CPU-INVERSE-CG-RESEARCH.md` in the Moovi repo.
No public tool turns a video into keyframes with easing ("video to After Effects / Lottie" does not exist); this pipeline is ours.

## Tools (all CPU, all with a known-answer test)
| Script | Does | Proven by |
|---|---|---|
| `vrvideo.py` | frames through an ffmpeg pipe (OpenCV's decoder ran at ~5 fps here; ffmpeg is ~100x faster) | - |
| `shots.py` | shot list: whips = runs of high change; hard cuts = one-frame spikes with a colour-content change | 8 of 9 hand-checked boundaries on the Zack D. Short |
| `track.py` | camera (KLT on the background, RANSAC similarity) first, then objects by appearance; `--blobs` for particle fields | `synth_motion.py` |
| `easing.py` | moves and holds, sub-frame start/end, cubic-bezier (CSS/GSAP/AE form), spring, named easing; overshoot merged | `synth_motion.py`: camera pan 0.33 px, slide 0.47 px, back.out pop found |
| `solve_camera.py` | camera 3D path + focal: KLT tracks, incremental SfM, robust bundle adjustment, PnP per frame, Blender keys | `synth_camera.py`: path 0.08 percent, focal 6 percent |
| `blobfield.py`, `solve_field.py`, `blender_field.py` | sphere/particle fields: every frame, depth from measured blur via a lens table measured FROM Blender | molecules shot, 61 frames |
| `captions.py` | caption change frames, one face for the track, place-measure-correct | molecules shot: placement within 0.5 px |
| `scene_fit.py` | planes, metric scale, upright props from masks + solved camera | NOT trustworthy yet (see Open) |

## Rules (each from a failure in this build)
1. **Every frame, never 1 fps.** Motion lives between samples; sheets are for reading, tracks are for motion.
2. **Camera first, then objects.** Remove the camera's motion before measuring an object (world vs screen motion).
3. **Track objects by appearance** (template of frame 1, multi-scale, sub-pixel peak). KLT loses anything faster than ~20 px a
   frame and grabs the background inside the box; use it only for rotation, on points that do NOT move like the camera.
4. **Fit easing on normalised progress, with the window spanning the holds** on both sides, so ease-out tails are fitted, not cut.
   A small reverse move within 6 frames is the overshoot of the move before it: merge it.
5. **Judge easing by replay error in pixels, not by curve numbers.** expo.out over 32 frames and quint.out over 18 can replay
   within half a pixel; parameters differ, the picture does not.
6. **Check every shot boundary on a 1-frame strip.** A whip-pan inside one continuous take looks like a cut on a sheet
   (Zack D. 0-187 was ONE take: baton close-up whip-panned to the kids at the same table).
7. **Blur is not softness.** Measure edge blur by fitting a blurred step (erf) only around the boundary; the source's own
   softness (compression, downscale) is the blur of its sharpest big edges and counts as in focus.
8. **Calibrate the renderer with the same detector** used on the reference (lens/DOF table, metaball size), never a formula.
9. **Colour: Standard view transform** (AgX/Filmic re-tone every pixel), then a per-group colour loop to dE about 1.
10. **Score the foreground.** Full-frame SSIM 0.96 hid foreground SSIM 0.66 on the molecules shot.
11. **A low reprojection error is not a correct scene.** Check the solved geometry against facts (ground and table parallel,
    lane lines straight); shot 1 solved at 2.2 px median with planes 53 degrees apart.

## Open (next work, in order)
- Camera on real CG shots: add man-made priors (ground plane, parallel table, vanishing points of lane lines and table edges for
  focal and orientation) and a smoothness prior; mask movers (people, hands, liquid) before tracking.
- People: RTMPose (rtmlib, ONNX on CPU) body/hand/face points -> MPFB armature and face sliders (no SMPL/FLAME: non-commercial).
- Per-component render layers with a cache, so a fix re-renders only that component.
- Motion blur on whips (render with Blender motion blur from the solved camera speed).
