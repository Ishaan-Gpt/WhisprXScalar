"""Particle / sphere-field extractor (Zack-D-style 'molecules', bubbles, balls, dust): every frame, every blob, measured.
Per frame: ground colour (plane fit), blobs that differ from the ground (caption ink filtered out by colour), each blob split
into circles by distance-transform peaks (a lumpy merged blob = overlapping spheres), and per circle: centre, radius, edge blur
sigma in px (10-90 percent rim width / 2.56), mean colour and the lit side (light direction). Circles are linked across
frames with a constant-velocity prediction, so motion and easing can be fitted per sphere.
usage: blobfield.py <video> <start> <end> <out.json> [--min-r 2] [--thr 14]"""
import argparse, math, numpy as np, cv2
from vrvideo import read_frames, probe
from vrlib import jdump, rgb2oklab, hexof, oklab2rgb


def ground(lab):
    H, W = lab.shape[:2]
    b = np.concatenate([lab[:6].reshape(-1, 3), lab[-6:].reshape(-1, 3), lab[:, :6].reshape(-1, 3), lab[:, -6:].reshape(-1, 3)])
    return np.median(b, 0)


def circles_of(mask, min_r):
    """greedy medial-axis packing: biggest inscribed circle, remove it, repeat."""
    dt = cv2.distanceTransform(mask.astype(np.uint8), cv2.DIST_L2, 5)
    out, first = [], None
    work = dt.copy()
    while True:
        _, mv, _, ml = cv2.minMaxLoc(work)
        if mv < min_r or (first and mv < 0.32 * first) or len(out) >= 8:
            break
        first = first or mv
        out.append((float(ml[0]), float(ml[1]), float(mv)))
        cv2.circle(work, ml, int(mv * 0.95), 0, -1)
    return out


def rim_sigma(dist_img, cx, cy, r, contrast_img):
    """Edge blur as a gaussian sigma in px: on 16 rays, fit a blurred step (erf) to the contrast profile ONLY around the
    boundary (r-5 .. r+8 px), so the sphere's own shading (limb darkening) is not counted as blur. Median over rays."""
    from scipy.optimize import curve_fit
    from scipy.special import erfc
    H, W = contrast_img.shape
    step = lambda x, a, b, x0, s: a + b * 0.5 * erfc((x - x0) / (1.41421356 * max(s, 0.05)))
    sig = []
    for k in range(16):
        ang = 2 * math.pi * k / 16
        rr = np.linspace(max(0.0, r - 5), r + 8, 53)
        xs = cx + rr * math.cos(ang); ys = cy + rr * math.sin(ang)
        if xs.min() < 0 or ys.min() < 0 or xs.max() > W - 1 or ys.max() > H - 1:
            continue
        p = cv2.remap(contrast_img.astype(np.float32), xs.astype(np.float32)[None], ys.astype(np.float32)[None], cv2.INTER_LINEAR)[0]
        if p.max() - p.min() < 8:
            continue
        try:
            (a0, b0, x0, s0), _ = curve_fit(step, rr, p, p0=[p[-1], p[0] - p[-1], r, 1.0], maxfev=2000)
        except Exception:
            continue
        if b0 > 0 and 0.05 < s0 < 25 and abs(x0 - r) < 6:
            sig.append(abs(s0))
    return float(np.median(sig)) if len(sig) >= 3 else None


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('video'); ap.add_argument('start', type=int); ap.add_argument('end', type=int); ap.add_argument('out')
    ap.add_argument('--min-r', type=float, default=2.0); ap.add_argument('--thr', type=float, default=14.0)
    a = ap.parse_args()
    fps = probe(a.video)['fps']
    frames = []
    for i, f in read_frames(a.video, None, a.start, a.end):
        lab8 = cv2.cvtColor(f, cv2.COLOR_RGB2LAB).astype(np.float32)
        H, W = lab8.shape[:2]
        g0 = ground(lab8)
        yy, xx = np.mgrid[0:H, 0:W]
        d = np.linalg.norm(lab8 - g0, axis=-1)
        # caption ink is near-white or near-black and low chroma: not a sphere
        chroma = np.hypot(lab8[..., 1] - 128, lab8[..., 2] - 128)
        ink = ((lab8[..., 0] > 235) | (lab8[..., 0] < 45)) & (chroma < 10)
        m = (d > a.thr) & ~ink
        m = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
        n, cl, st, _ = cv2.connectedComponentsWithStats(m)
        gm = ~m.astype(bool)
        gfit = np.linalg.lstsq(np.stack([np.ones(gm.sum()), xx[gm], yy[gm]], 1), lab8[gm], rcond=None)[0] if gm.sum() > 100 else None
        circles = []
        for k in range(1, n):
            x, y, w, h, area = st[k]
            if area < 10:
                continue
            bm = cl == k
            mean = lab8[bm].mean(0)
            if math.hypot(mean[1] - 128, mean[2] - 128) < 6:  # grey/white leftovers (caption outline, glints)
                continue
            for (cx, cy, r) in circles_of(bm, a.min_r):
                sig = rim_sigma(None, cx, cy, r, d)
                inner = ((xx - cx) ** 2 + (yy - cy) ** 2 <= (0.8 * r) ** 2) & bm
                if inner.sum() < 5:
                    continue
                L = lab8[..., 0]
                # light direction: where inside the disc it is brightest (vector from centre to the L-weighted centroid)
                wts = L[inner] - L[inner].min()
                lx = float(((xx[inner] - cx) * wts).sum() / max(wts.sum(), 1e-6)); ly = float(((yy[inner] - cy) * wts).sum() / max(wts.sum(), 1e-6))
                rgb = f[inner].mean(0) / 255
                circles.append({'cx': round(cx, 2), 'cy': round(cy, 2), 'r': round(r, 2), 'sigma': None if sig is None else round(sig, 2),
                                'hex': hexof(rgb), 'oklab': [round(float(v), 4) for v in rgb2oklab(rgb)],
                                'lit_dx': round(lx / max(r, 1), 3), 'lit_dy': round(ly / max(r, 1), 3), 'blob': int(k), 'touches_edge': bool(x == 0 or y == 0 or x + w >= W or y + h >= H)})
        frames.append({'f': i, 'ground_lab8': [round(float(v), 2) for v in g0], 'ground_plane_lab8': None if gfit is None else np.round(gfit, 4).tolist(),
                       'ground_hex': hexof(cv2.cvtColor(np.uint8([[g0]]), cv2.COLOR_LAB2RGB)[0, 0] / 255), 'circles': circles})
    # link across frames: constant-velocity prediction, cost normalised by radius
    tracks, live = [], []
    for fr in frames:
        used = set(); nxt = []
        for tr in live:
            p = tr['pts'][-1]; v = tr.get('v', (0, 0, 0))
            pred = (p['cx'] + v[0], p['cy'] + v[1], p['r'] + v[2])
            best, bc = None, 1e9
            for j, c in enumerate(fr['circles']):
                if j in used:
                    continue
                cost = math.hypot(c['cx'] - pred[0], c['cy'] - pred[1]) / max(pred[2], 3) + 2 * abs(math.log(max(c['r'], .5) / max(pred[2], .5)))
                if cost < bc:
                    best, bc = j, cost
            if best is not None and bc < 1.2:
                used.add(best); c = dict(fr['circles'][best]); c['f'] = fr['f']
                tr['v'] = (c['cx'] - p['cx'], c['cy'] - p['cy'], c['r'] - p['r']); tr['pts'].append(c); nxt.append(tr)
            else:
                tracks.append(tr)
        for j, c in enumerate(fr['circles']):
            if j not in used:
                c = dict(c); c['f'] = fr['f']; nxt.append({'pts': [c]})
        live = nxt
    tracks += live
    for k, tr in enumerate(tracks):
        tr.pop('v', None); tr['id'] = k; tr['f0'] = tr['pts'][0]['f']; tr['f1'] = tr['pts'][-1]['f']
    jdump({'fps': fps, 'start': a.start, 'end': a.end, 'size': [W, H], 'frames': frames, 'tracks': tracks}, a.out)
    L = [len(t['pts']) for t in tracks]
    print(f"{len(frames)} frames, {sum(len(f['circles']) for f in frames)} circles, {len(tracks)} tracks (>=10 frames: {sum(l >= 10 for l in L)}); ground {frames[0]['ground_hex']}")


if __name__ == '__main__':
    main()
