# Changelog
## 0.4.0 (2026-11-09)
- Breadth-first rounds with the full video each round (Ishaan). Human pipeline + identity metric (references/human.md).
## 0.3.0 (2026-11-09)
- Set calibration (vanishing points), set fit by projection, light from a lit/shadow pair, colour loop, ground decals, MPFB person placement by silhouette fit; rule: show nothing under 95 percent.
## 0.2.0 (2026-11-09)
- Motion phase: shots (whips + hard cuts), track (camera first, objects by appearance, blob fields), easing (sub-frame bezier/spring/named, overshoot merge), solve_camera (SfM + bundle adjustment), synth tests; sphere-field rebuild in Blender with measured lens/DOF table and colour loop; captions with one face and place-measure-correct; erf edge-blur; foreground scores.
- Bar raised to 10/10 on the hardest reference (Ishaan). references/motion.md has the rules and the open work.
## 0.1.0 (2026-11-09)
- Job A (WHAT), static frames: extract_frames, palette (OKLab/OKLCH + grade), segment, fonts (render-and-match), iterate (spec -> rebuild -> compare -> refine), compare, grade (measured LUT), judge_sheet (blind A/B).
- First proof on 8 frames of a public Short: numeric gate passes 3 of 8, blind judge 2-6 of 10 (gate 8). See references/first-proof.md.
- Not built: motion, 3D mesh/perspective, SAM 2 masks, job B (WHY).
