"""Always-on colour picker (no LLM). OKLab k-means palette + OKLCH tint ramps + grade stats, for a whole frame or a mask.
usage: palette.py <frame.png> [--k 6]  -> prints JSON.   As a lib: palette(rgb8, mask=None, k=6), grade_stats(rgb8), full(rgb8)"""
import argparse, json, numpy as np
from sklearn.cluster import KMeans
from vrlib import *


def ramp(lch, steps=(0.96, 0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3, 0.2, 0.12)):
    """Tint ramp at this hue: lightness steps; chroma is the source chroma, reduced until the colour fits sRGB."""
    out = []
    for L in steps:
        C = lch[1]
        while C > 0:
            rgb = oklab2rgb(oklch2oklab(np.array([L, C, lch[2]])))
            if np.all(rgb >= -1e-4) and np.all(rgb <= 1 + 1e-4):
                break
            C -= 0.004
        out.append({'L': L, 'hex': hexof(oklab2rgb(oklch2oklab(np.array([L, max(C, 0), lch[2]]))))})
    return out


def palette(rgb8, mask=None, k=6, seed=0):
    px = rgb8[mask] if mask is not None else rgb8.reshape(-1, 3)
    if len(px) == 0:
        return []
    if len(px) > 40000:
        px = px[np.random.default_rng(seed).choice(len(px), 40000, replace=False)]
    lab = rgb2oklab(px / 255.0)
    k = max(1, min(k, len(np.unique(px, axis=0))))
    km = KMeans(k, n_init=3, random_state=seed).fit(lab)
    w = np.bincount(km.labels_, minlength=k) / len(lab)
    res = []
    for i in np.argsort(-w):
        c = km.cluster_centers_[i]
        lch = oklab2oklch(c)
        res.append({'hex': hexof(oklab2rgb(c)), 'weight': round(float(w[i]), 4),
                    'oklab': [round(float(x), 4) for x in c],
                    'oklch': [round(float(lch[0]), 4), round(float(lch[1]), 4), round(float(lch[2]), 1)]})
    return res


def roles(pal):
    """dominant = heaviest; support = heaviest chromatic colour 40+ deg of hue away; accent = most chromatic colour under 10 percent weight."""
    if not pal:
        return {}
    dom = pal[0]
    out = {'dominant': dom['hex']}
    for p in pal[1:]:
        dh = abs((p['oklch'][2] - dom['oklch'][2] + 180) % 360 - 180)
        if p['oklch'][1] > 0.04 and dh > 40:
            out['support'] = p['hex']
            break
    acc = [p for p in pal if p['weight'] < 0.10 and p['oklch'][1] > 0.06]
    if acc:
        out['accent'] = max(acc, key=lambda p: p['oklch'][1])['hex']
    out['neutrals'] = [p['hex'] for p in pal if p['oklch'][1] < 0.03]
    return out


def grade_stats(rgb8):
    lab = img_lab(rgb8).reshape(-1, 3)
    L = lab[:, 0]
    p = lambda q: float(np.percentile(L, q))
    sh, mid, hi = L < p(25), (L >= p(25)) & (L <= p(75)), L > p(75)
    tint = lambda m: [round(float(lab[m, 1].mean()), 4), round(float(lab[m, 2].mean()), 4)]
    ch = np.hypot(lab[:, 1], lab[:, 2])
    return {'black_point_L': round(p(1), 4), 'white_point_L': round(p(99), 4), 'median_L': round(p(50), 4),
            'contrast_std_L': round(float(L.std()), 4), 'saturation_mean_C': round(float(ch.mean()), 4),
            'saturation_p95_C': round(float(np.percentile(ch, 95)), 4),
            'tint_ab': {'shadows': tint(sh), 'mids': tint(mid), 'highs': tint(hi)}}


def full(rgb8, k=6):
    pal = palette(rgb8, None, k)
    r = roles(pal)
    byhex = {p['hex']: p for p in pal}
    return {'palette': pal, 'roles': r,
            'ramps': {n: ramp(np.array(byhex[h]['oklch'])) for n, h in r.items() if n in ('dominant', 'support', 'accent')},
            'grade': grade_stats(rgb8)}


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('frame')
    ap.add_argument('--k', type=int, default=6)
    a = ap.parse_args()
    print(json.dumps(full(read_rgb(a.frame), a.k), indent=1))
