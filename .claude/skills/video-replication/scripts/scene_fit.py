"""Fit the static set of a solved shot: planes (table top, ground), metric scale from a known real size, and simple rigid props
(an upright cylinder such as a baton) from colour masks + the solved camera. All numbers come from the reference.
usage: scene_fit.py <video> <camera.json> <out.json> --frame 0 [--table-height 0.74]
Masks are OKLCH colour classes (white table, orange ground, blue prop); adjust CLASSES for another film."""
import argparse, json, math, numpy as np, cv2
from vrvideo import read_frames
from vrlib import img_lab, oklab2oklch, jdump

CLASSES = {'white': lambda L, C, h: (C < 0.03) & (L > 0.85), 'orange': lambda L, C, h: (C > 0.08) & (h > 35) & (h < 70) & (L > 0.5),
           'blue': lambda L, C, h: (C > 0.12) & (h > 240) & (h < 285)}


def cam_matrices(fr, f, W, H):
    """Blender camera (loc, euler XYZ) -> world->cam rotation in OpenCV convention and centre."""
    rx, ry, rz = fr['blender']['rot_euler']
    Rx = np.array([[1, 0, 0], [0, math.cos(rx), -math.sin(rx)], [0, math.sin(rx), math.cos(rx)]])
    Ry = np.array([[math.cos(ry), 0, math.sin(ry)], [0, 1, 0], [-math.sin(ry), 0, math.cos(ry)]])
    Rz = np.array([[math.cos(rz), -math.sin(rz), 0], [math.sin(rz), math.cos(rz), 0], [0, 0, 1]])
    Rwc_bl = Rz @ Ry @ Rx  # camera->world, Blender camera axes
    Rcw = (Rwc_bl @ np.diag([1, -1, -1])).T  # world->cam, OpenCV axes
    return Rcw, np.array(fr['blender']['loc'])


def project(P, Rcw, C, f, W, H):
    X = (Rcw @ (P - C).T).T
    return np.stack([f * X[:, 0] / X[:, 2] + W / 2, f * X[:, 1] / X[:, 2] + H / 2], 1), X[:, 2]


def ray(u, v, Rcw, C, f, W, H):
    d = Rcw.T @ np.array([(u - W / 2) / f, (v - H / 2) / f, 1.0]); return C, d / np.linalg.norm(d)


def ransac_plane(P, it=600, tol=None, rng=np.random.default_rng(0)):
    tol = tol or 0.01 * np.ptp(P, axis=0).max()
    best = (0, None)
    for _ in range(it):
        a, b, c = P[rng.choice(len(P), 3, replace=False)]
        n = np.cross(b - a, c - a)
        if np.linalg.norm(n) < 1e-9:
            continue
        n /= np.linalg.norm(n); inl = np.abs((P - a) @ n) < tol
        if inl.sum() > best[0]:
            best = (inl.sum(), inl)
    Q = P[best[1]]; m = Q.mean(0); n = np.linalg.svd(Q - m)[2][-1]
    return m, n, best[1]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('video'); ap.add_argument('camera'); ap.add_argument('out')
    ap.add_argument('--frame', type=int, default=0); ap.add_argument('--table-height', type=float, default=0.74)
    a = ap.parse_args()
    cam = json.load(open(a.camera)); W, H = cam['size']; f = cam['f_px']
    fr = next(x for x in cam['frames'] if x['f'] == a.frame)
    img = next(f_ for i, f_ in read_frames(a.video, None, a.frame, a.frame))
    lch = oklab2oklch(img_lab(img)); L, C, h = lch[..., 0], lch[..., 1], lch[..., 2]
    masks = {k: fn(L, C, h) for k, fn in CLASSES.items()}
    masks = {k: cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)).astype(bool) for k, m in masks.items()}
    P = np.array(cam['points_blender']); Rcw, Cc = cam_matrices(fr, f, W, H)
    uv, z = project(P, Rcw, Cc, f, W, H)
    ok = (z > 0) & (uv[:, 0] >= 0) & (uv[:, 0] < W) & (uv[:, 1] >= 0) & (uv[:, 1] < H)
    lab = {k: np.zeros(len(P), bool) for k in masks}
    for k, m in masks.items():
        ui = np.clip(uv[:, 0].astype(int), 0, W - 1); vi = np.clip(uv[:, 1].astype(int), 0, H - 1)
        lab[k] = ok & m[vi, ui]
    out = {'frame': a.frame, 'counts': {k: int(v.sum()) for k, v in lab.items()}}
    planes = {}
    for k in ('white', 'orange'):
        if lab[k].sum() >= 12:
            m_, n_, inl = ransac_plane(P[lab[k]])
            if n_ @ (Cc - m_) < 0:
                n_ = -n_  # normal points toward the camera (up)
            planes[k] = {'point': m_.tolist(), 'normal': n_.tolist(), 'inliers': int(inl.sum()), 'of': int(lab[k].sum())}
    out['planes'] = planes
    if 'white' in planes and 'orange' in planes:
        n1, n2 = np.array(planes['white']['normal']), np.array(planes['orange']['normal'])
        dist = abs((np.array(planes['white']['point']) - np.array(planes['orange']['point'])) @ n2)
        out['table_ground_angle_deg'] = round(math.degrees(math.acos(min(1, abs(n1 @ n2)))), 2)
        out['table_height_units'] = round(float(dist), 4)
        out['metres_per_unit'] = round(a.table_height / dist, 5)
    # upright cylinder (baton) standing on the table: base = lowest blue pixel's ray on the table plane, top = topmost blue pixel
    if 'white' in planes and masks['blue'].any():
        ys, xs = np.nonzero(masks['blue'])
        pm, pn = np.array(planes['white']['point']), np.array(planes['white']['normal'])
        bot = ys.max(); bx = xs[ys >= bot - 2].mean()
        o, d = ray(bx, bot, Rcw, Cc, f, W, H); tb = ((pm - o) @ pn) / (d @ pn); base = o + tb * d
        top = ys.min(); tx = xs[ys <= top + 2].mean()
        o2, d2 = ray(tx, top, Rcw, Cc, f, W, H)
        # closest point on the vertical line base + s*n to the top ray
        A = np.array([[pn @ pn, -pn @ d2], [pn @ d2, -d2 @ d2]]); bvec = np.array([(o2 - base) @ pn, (o2 - base) @ d2])
        s, _ = np.linalg.solve(A, bvec)
        rows = [r for r in range(top, bot) if masks['blue'][r].any()]
        wpx = np.median([np.ptp(np.nonzero(masks['blue'][r])[0]) + 1 for r in rows])
        depth = (Rcw @ (base - Cc))[2]
        out['baton'] = {'base': base.tolist(), 'axis': pn.tolist(), 'height_units': round(float(s), 4), 'radius_units': round(float(wpx / 2 * depth / f), 5),
                        'width_px': float(wpx), 'height_m': round(float(s) * out.get('metres_per_unit', 1), 4),
                        'radius_m': round(float(wpx / 2 * depth / f) * out.get('metres_per_unit', 1), 4)}
    jdump(out, a.out); print(json.dumps(out, indent=1))


if __name__ == '__main__':
    main()
