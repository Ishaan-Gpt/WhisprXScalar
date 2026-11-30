# Frame spec schema (v0.1)

One JSON file per frame, written by `iterate.py`. A builder reads it; `rebuild.py` is the reference reader. Units: pixels in the
frame's own size (`size`), image coordinates (origin top-left, y down), colours as hex plus OKLab / OKLCH (L 0..1, C about 0..0.4, h in degrees).

```jsonc
{
  "frame": "f00090.png", "size": [360, 640],
  "global": {
    "palette":  [{"hex": "#B01E22", "weight": 0.41, "oklab": [L,a,b], "oklch": [L,C,h]}, ...],   // k-means in OKLab, heaviest first
    "roles":    {"dominant": "#..", "support": "#..", "accent": "#..", "neutrals": ["#.."]},
    "ramps":    {"dominant": [{"L": 0.96, "hex": "#.."}, ... 10 steps], "support": [...], "accent": [...]},
    "grade":    {"black_point_L", "white_point_L", "median_L", "contrast_std_L", "saturation_mean_C", "saturation_p95_C",
                 "tint_ab": {"shadows": [a,b], "mids": [a,b], "highs": [a,b]}}
  },
  "components": [{
    "id": 0, "kind": "unknown",                       // you/LLM set: character3d | char2d | background | prop | motion-graphic | text | logo | ui
    "area_px": 123456, "area_frac": 0.31, "touches_border": {"top","bottom","left","right"},
    "bbox": [x, y, w, h], "centroid": [x, y],
    "rotated_rect": {"center": [x, y], "size": [w, h], "angle_deg": 12.5},
    "outline": {"outer": [[[x,y],...]], "holes": [[[x,y],...]], "epsilon_px": 1.0},   // polygons, draw outer then cut holes
    "fill": {"model": "oklab-plane", "c0": [L,a,b], "gx": [..], "gy": [..], "cx": 0, "cy": 0},  // colour = c0 + gx*(x-cx) + gy*(y-cy)
    "palette": [3 colours], "mean_hex": "#..",
    "lighting": {"light_dir_deg": 212.0, "L_gradient_per_px": 0.0009, "L_change_across_bbox": 0.2, "edge_softness_laplacian_p90": 0.004},
    "texture": {"residual_std_L": 0.012, "high_freq_energy": 3.1}
  }],
  "texts": [{
    "text": "heavy cream", "bbox": [x, y, w, h], "origin": [x, y],         // origin = top-left of the ink
    "fill": "#FFFFFF", "outline": {"hex": "#101010", "width_px": 1} | null, "shadow": null,
    "font": {"file": "C:/Windows/Fonts/..", "name": "..", "size_px": 28, "tracking_px": 0.7,
             "iou": 0.73, "confidence": "high|medium|low|none", "runner_up": ".."}
  }],
  "render": {"soften_sigma": 0.8},                    // measured picture softness; text is drawn after and stays sharp
  "verification": {"gate": {...}, "final": {"ssim", "psnr_db", "dE_mean", "dE_p95", "pass"}, "best_round": 1, "seconds": 28.4}
}
```
Not in v0.1 (add when built): mesh proportions and perspective for 3D parts, depth order, shadow offset/blur/colour for text, glow,
per-component motion. A builder that needs them measures them from the frames with the same compare loop and writes them in under
`components[i].geometry3d` / `texts[i].shadow`; never invent a number.
