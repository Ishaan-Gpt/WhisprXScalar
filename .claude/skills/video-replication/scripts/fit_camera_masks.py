"""Camera per frame by fitting the known set to the frame's masks (analysis by synthesis, no drift): for each frame, the 6 pose
numbers are optimised so the projected table top matches the table mask and the projected baton matches the blue mask
(IoU), starting from the previous frame's answer. Frames where the masks are too small (whips) are flagged for interpolation.
usage: fit_camera_masks.py <video> <start> <end> <params.json> <out.json>"""
import json, math, sys, numpy as np, cv2
from scipy.optimize import minimize
from vrvideo import read_frames
from vrlib import img_lab, oklab2oklch

video, s0, s1, Pp, outp = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4], sys.argv[5]
P = json.load(open(Pp)); f = P['fit']['f_px']; zt = P['table']['z']
FLIP = np.diag([1, -1, -1])


def Rm(ax, ay, az):
    cx, sx, cy, sy, cz, sz = math.cos(ax), math.sin(ax), math.cos(ay), math.sin(ay), math.cos(az), math.sin(az)
    return np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]]) @ np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]]) @ np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])


T = P['table']; c0 = np.array(T['corner']); uL = np.array(T['uL']); uR = np.array(T['uR'])
tab3 = np.array([c0, c0 + uL * 3, c0 + uL * 3 + uR * 1.5, c0 + uR * 1.5]); tab3[:, 2] = zt
B = np.array(P['baton']['base']); br, bh = P['baton']['radius'], P['baton']['height']
th = np.linspace(0, 2 * math.pi, 40); zz = np.linspace(0, bh, 16)
bat3 = np.array([[B[0] + br * math.cos(a), B[1] + br * math.sin(a), B[2] + h] for a in th for h in zz])


def raster(Pw, Rcw, C, W, H, near=0.03, hull=False):
    Xc = (Rcw @ (Pw - C).T).T
    img = np.zeros((H, W), np.uint8)
    if hull:
        Xc = Xc[Xc[:, 2] > near]
        if len(Xc) < 3: return img.astype(bool)
        uv = np.stack([f * Xc[:, 0] / Xc[:, 2] + W / 2, f * Xc[:, 1] / Xc[:, 2] + H / 2], 1)
        cv2.fillPoly(img, [cv2.convexHull(np.round(np.clip(uv, -1e5, 1e5)).astype(np.int32))], 1); return img.astype(bool)
    out = []
    for i in range(len(Xc)):
        a, b = Xc[i], Xc[(i + 1) % len(Xc)]
        if a[2] >= near: out.append(a)
        if (a[2] >= near) != (b[2] >= near):
            t = (near - a[2]) / (b[2] - a[2]); out.append(a + t * (b - a))
    if len(out) >= 3:
        Q = np.array(out); uv = np.stack([f * Q[:, 0] / Q[:, 2] + W / 2, f * Q[:, 1] / Q[:, 2] + H / 2], 1)
        cv2.fillPoly(img, [np.round(np.clip(uv, -1e5, 1e5)).astype(np.int32)], 1)
    return img.astype(bool)


def pose_mats(x):
    return (Rm(*x[3:]) @ FLIP).T, x[:3]


x = np.r_[P['cam_loc'], P['cam_rot']]; out = []
for i, fr in read_frames(video, None, s0, s1):
    H, W = fr.shape[:2]
    small = cv2.resize(fr, (W // 2, H // 2), interpolation=cv2.INTER_AREA)  # fit at half size: 4x faster, same answer
    lch = oklab2oklch(img_lab(small)); L, C, h = lch[..., 0], lch[..., 1], lch[..., 2]
    rows = np.arange(H // 2)[:, None]
    m_tab = (C < 0.04) & (L > 0.7)
    n, cl, st, _ = cv2.connectedComponentsWithStats(m_tab.astype(np.uint8))
    m_tab = cl == 1 + np.argmax(st[1:, 4]) if n > 1 else m_tab
    m_bat = (C > 0.12) & (h > 240) & (h < 285)
    people = cv2.dilate((((C > 0.07) & ((h < 40) | (h > 300))) | (L < 0.28)).astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
    Ws, Hs = W // 2, H // 2; fsave = f

    def loss(xx):
        global f
        f = fsave / 2; Rcw, Cc = pose_mats(xx)
        tm = raster(tab3, Rcw, Cc, Ws, Hs); bm = raster(bat3, Rcw, Cc, Ws, Hs, hull=True); f = fsave
        valid = ~people
        it = (tm & m_tab & valid).sum() / max(((tm | m_tab) & valid).sum(), 1)
        ib = (bm & m_bat).sum() / max((bm | m_bat).sum(), 1) if m_bat.sum() > 20 else 1.0
        return (1 - it) + 2 * (1 - ib)

    usable = m_tab.sum() > 300 and (m_bat.sum() > 20)
    if usable:
        best = minimize(loss, x, method='Powell', options={'maxiter': 3000, 'xtol': 1e-5, 'ftol': 1e-6})
        best = minimize(loss, best.x, method='Nelder-Mead', options={'maxiter': 1500, 'xatol': 1e-6, 'fatol': 1e-7})
        x = best.x; val = float(best.fun)
    else:
        val = None
    out.append({'f': i, 'loc': x[:3].tolist(), 'rot': x[3:].tolist(), 'loss': val, 'ok': bool(usable and val is not None and val < 0.6)})
    if i % 10 == 0:
        print(i, 'loss', None if val is None else round(val, 3), flush=True)
# fill flagged frames by interpolating between good neighbours
good = [k for k, o in enumerate(out) if o['ok']]
for k, o in enumerate(out):
    if not o['ok'] and good:
        a = max([g for g in good if g < k], default=None); b = min([g for g in good if g > k], default=None)
        if a is not None and b is not None:
            w = (k - a) / (b - a)
            o['loc'] = list((1 - w) * np.array(out[a]['loc']) + w * np.array(out[b]['loc'])); o['rot'] = list((1 - w) * np.array(out[a]['rot']) + w * np.array(out[b]['rot'])); o['filled'] = True
json.dump({'f_px': f, 'frames': out}, open(outp, 'w'), indent=1)
print('frames', len(out), 'fitted', len(good), 'flagged', [o['f'] for o in out if not o['ok']][:30])
