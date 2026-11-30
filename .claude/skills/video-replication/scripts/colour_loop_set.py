"""Appearance loop for a fitted set: render (Blender), measure each region's mean colour against the reference in the SAME
masks, correct that region's albedo in linear light, repeat. Regions are found on the reference by colour class; people are
excluded. Prints the per-region colour error (OKLab x100) every round.
usage: colour_loop_set.py <params.json> <ref_frame.png> <workdir> [--rounds 3]"""
import json, os, subprocess, sys, numpy as np, cv2
from vrlib import read_rgb, img_lab, oklab2oklch, srgb2lin, lin2srgb, hexof, rgb2oklab

BL = 'C:/Program Files/Blender Foundation/Blender 5.2/blender.exe'; HERE = os.path.dirname(os.path.abspath(__file__))
Pp, refp, wd = sys.argv[1:4]; rounds = int(sys.argv[sys.argv.index('--rounds') + 1]) if '--rounds' in sys.argv else 3
os.makedirs(wd, exist_ok=True); P = json.load(open(Pp)); ref0 = read_rgb(refp)
Wr, Hr = P['size']; ref = cv2.resize(ref0, (Wr, Hr), interpolation=cv2.INTER_CUBIC)
lch = oklab2oklch(img_lab(ref)); L, C, h = lch[..., 0], lch[..., 1], lch[..., 2]
person = cv2.dilate(((C > 0.07) & ((h < 40) | (h > 340)) | (L < 0.28)).astype(np.uint8), np.ones((15, 15), np.uint8)).astype(bool)
reg = {'sky': (h > 200) & (h < 260) & (C > 0.08) & (np.arange(Hr)[:, None] < Hr * 0.12),
       'grass': (C < 0.06) & (L > 0.45) & (L < 0.8) & (np.arange(Hr)[:, None] > Hr * 0.07) & (np.arange(Hr)[:, None] < Hr * 0.22),
       'track': (C > 0.08) & (h > 30) & (h < 70) & (L > 0.45) & (np.arange(Hr)[:, None] < Hr * 0.52),
       'table': (C < 0.035) & (L > 0.86) & (np.arange(Hr)[:, None] > Hr * 0.55),
       'baton': (C > 0.12) & (h > 240) & (h < 285)}
reg = {k: cv2.erode((m & ~person).astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool) for k, m in reg.items()}
get = {'sky': lambda: P['colors']['sky'], 'grass': lambda: P['colors']['grass'], 'track': lambda: P['colors']['track'],
       'table': lambda: hexof(P['table']['srgb']), 'baton': lambda: hexof(P['baton']['srgb'])}


def put(k, hx):
    rgb = [int(hx[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    if k in ('sky', 'grass', 'track'):
        P['colors'][k] = hx
    elif k == 'table':
        P['table']['srgb'] = rgb
    else:
        P['baton']['srgb'] = rgb


log = []
for r in range(rounds + 1):
    pj = os.path.join(wd, f'p{r}.json'); out = os.path.join(wd, f'r{r}.png'); json.dump(P, open(pj, 'w'), indent=1)
    res = subprocess.run([BL, '-b', '-P', os.path.join(HERE, 'blender_set.py'), '--', pj, out], capture_output=True, text=True)
    if 'DONE' not in res.stdout:
        print(res.stdout[-1500:], res.stderr[-1500:]); raise SystemExit('render failed')
    ours = read_rgb(out); errs = {}
    for k, m in reg.items():
        if m.sum() < 30:
            continue
        a, b = ref[m].mean(0) / 255, ours[m].mean(0) / 255
        errs[k] = round(float(np.linalg.norm(rgb2oklab(a) - rgb2oklab(b)) * 100), 2)
        if r < rounds:
            cur = srgb2lin(np.array([int(get[k]()[i:i + 2], 16) / 255 for i in (1, 3, 5)]))
            ratio = np.clip(srgb2lin(a) / np.maximum(srgb2lin(b), 1e-4), 0.25, 4)
            put(k, hexof(np.clip(lin2srgb(np.clip(cur * ratio, 0, 1)), 0, 1)))
    log.append(errs); print('round', r, 'region colour error (x100):', errs, flush=True)
json.dump(P, open(os.path.join(wd, 'params_final.json'), 'w'), indent=1); json.dump(log, open(os.path.join(wd, 'colour_log.json'), 'w'))
