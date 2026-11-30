"""Camera keyframes for a shot that orbits a known prop (here the baton on the table): the camera is parametrised AROUND the prop
(distance, azimuth, elevation, roll, and where the prop sits in frame: aim offsets), which keeps the fit well-posed in close-ups
where free 6-DoF fits drift. Each keyframe is fitted to the prop mask (+ table mask) from several starts; the best is kept.
usage: fit_camera_orbit.py <video> <params.json> <out.json> --frames 0 10 20 ... [--focal 416]"""
import argparse, json, math, numpy as np, cv2
from scipy.optimize import minimize
from vrvideo import read_frames
from vrlib import img_lab, oklab2oklch

ap = argparse.ArgumentParser(); ap.add_argument('video'); ap.add_argument('params'); ap.add_argument('out'); ap.add_argument('--frames', type=int, nargs='+'); ap.add_argument('--focal', type=float)
a = ap.parse_args(); P = json.load(open(a.params)); f = a.focal or P['fit']['f_px']
B = np.array(P['baton']['base']); br, bh = P['baton']['radius'], P['baton']['height']; zt = P['table']['z']
T = P['table']; c0 = np.array(T['corner']); uL = np.array(T['uL']); uR = np.array(T['uR'])
tab3 = np.array([c0, c0 + uL * 3, c0 + uL * 3 + uR * 1.5, c0 + uR * 1.5]); tab3[:, 2] = zt
th = np.linspace(0, 2 * math.pi, 36); zz = np.linspace(0, bh, 14)
bat3 = np.array([[B[0] + br * math.cos(t), B[1] + br * math.sin(t), B[2] + h] for t in th for h in zz])
aimp = B + np.array([0, 0, bh * 0.6])
FLIP = np.diag([1, -1, -1])


def cam_from(x):
    d, az, el, roll, ox, oy = x
    C = aimp + d * np.array([math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)])
    fwd = (aimp - C) / np.linalg.norm(aimp - C); up = np.array([0, 0, 1.0]); right = np.cross(fwd, up); right /= np.linalg.norm(right); upc = np.cross(right, fwd)
    Rcw = np.stack([right, -upc, fwd], 0)  # OpenCV: x right, y down, z forward
    cr, sr = math.cos(roll), math.sin(roll); Rcw = np.array([[cr, -sr, 0], [sr, cr, 0], [0, 0, 1]]) @ Rcw
    # aim offsets: rotate so the prop sits at (ox, oy) in normalised image units
    ry, rx = math.atan(ox), math.atan(oy)
    Rcw = np.array([[math.cos(ry), 0, -math.sin(ry)], [0, 1, 0], [math.sin(ry), 0, math.cos(ry)]]) @ np.array([[1, 0, 0], [0, math.cos(rx), math.sin(rx)], [0, -math.sin(rx), math.cos(rx)]]) @ Rcw
    return Rcw, C


def raster(Pw, Rcw, C, W, H, hull=False, near=0.02):
    X = (Rcw @ (Pw - C).T).T; img = np.zeros((H, W), np.uint8)
    if hull:
        X = X[X[:, 2] > near]
        if len(X) < 3: return img.astype(bool)
        uv = np.stack([f * X[:, 0] / X[:, 2] + W / 2, f * X[:, 1] / X[:, 2] + H / 2], 1)
        cv2.fillPoly(img, [cv2.convexHull(np.round(np.clip(uv, -1e5, 1e5)).astype(np.int32))], 1); return img.astype(bool)
    out = []
    for i in range(len(X)):
        p, q = X[i], X[(i + 1) % len(X)]
        if p[2] >= near: out.append(p)
        if (p[2] >= near) != (q[2] >= near): t = (near - p[2]) / (q[2] - p[2]); out.append(p + t * (q - p))
    if len(out) >= 3:
        Q = np.array(out); uv = np.stack([f * Q[:, 0] / Q[:, 2] + W / 2, f * Q[:, 1] / Q[:, 2] + H / 2], 1); cv2.fillPoly(img, [np.round(np.clip(uv, -1e5, 1e5)).astype(np.int32)], 1)
    return img.astype(bool)


# initial orbit from the calibrated frame-0 camera
C0 = np.array(P['cam_loc']); v = C0 - aimp; d0 = np.linalg.norm(v); az0 = math.atan2(v[1], v[0]); el0 = math.asin(v[2] / d0)
want = set(a.frames); res = []; prev = np.array([d0, az0, el0, 0.0, 0.0, 0.0])
for i, fr in read_frames(a.video, None, min(want), max(want)):
    if i not in want: continue
    H, W = fr.shape[:2]; lch = oklab2oklch(img_lab(fr)); L, Cc, hh = lch[..., 0], lch[..., 1], lch[..., 2]
    mb = (Cc > 0.12) & (hh > 240) & (hh < 285); mt = (Cc < 0.04) & (L > 0.7)
    people = cv2.dilate((((Cc > 0.07) & ((hh < 40) | (hh > 300))) | (L < 0.28)).astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
    def loss(x):
        Rcw, C = cam_from(x); bm = raster(bat3, Rcw, C, W, H, hull=True); tm = raster(tab3, Rcw, C, W, H)
        ib = (bm & mb).sum() / max((bm | mb).sum(), 1); val = ~people & ~mb
        it = (tm & mt & val).sum() / max(((tm | mt) & val).sum(), 1)
        return 2.5 * (1 - ib) + (1 - it)
    best = None
    for dd in (1.0, 0.75, 0.5):
        for dz in (-0.2, 0.0, 0.2):
            x0 = prev.copy(); x0[0] = prev[0] * dd if dd != 1.0 else prev[0]; x0[1] += dz
            bnds = [(0.12, 2.5), (x0[1] - 1.2, x0[1] + 1.2), (-0.2, 1.4), (-0.5, 0.5), (-0.8, 0.8), (-0.8, 0.8)]
            x0 = np.clip(x0, [b[0] for b in bnds], [b[1] for b in bnds])
            r = minimize(loss, x0, method='Powell', bounds=bnds, options={'maxiter': 2500, 'xtol': 1e-4, 'ftol': 1e-5})
            if best is None or r.fun < best.fun: best = r
    prev = best.x; Rcw, C = cam_from(best.x); Rb = Rcw.T @ FLIP; sy = math.hypot(Rb[0, 0], Rb[1, 0])
    rot = [math.atan2(Rb[2, 1], Rb[2, 2]), math.atan2(-Rb[2, 0], sy), math.atan2(Rb[1, 0], Rb[0, 0])]
    res.append({'f': i, 'loc': C.tolist(), 'rot': rot, 'loss': round(float(best.fun), 4), 'orbit': best.x.round(4).tolist(), 'baton_px': int(mb.sum())})
    print(i, 'loss', round(float(best.fun), 3), 'dist', round(best.x[0], 3), flush=True)
json.dump({'f_px': f, 'keys': res}, open(a.out, 'w'), indent=1)
