"""Vanishing points of a frame (man-made sets: lane lines, table edges, uprights) and what they give: focal length from two
orthogonal directions, the horizon, and camera tilt/roll. RANSAC over LSD segments; each VP reported with its inlier lines.
usage: vanish.py <frame.png|video> [--frame N] [--out vp.json] [--draw vp.png]"""
import argparse, json, math, numpy as np, cv2
from vrlib import read_rgb, write_rgb, jdump


def segments(rgb, min_len=22):
    g = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    s = cv2.createLineSegmentDetector(0).detect(g)[0]
    s = s.reshape(-1, 4) if s is not None else np.zeros((0, 4))
    L = np.hypot(s[:, 2] - s[:, 0], s[:, 3] - s[:, 1])
    return s[L >= min_len]


def homog(s):
    p = np.c_[s[:, :2], np.ones(len(s))]; q = np.c_[s[:, 2:], np.ones(len(s))]
    l = np.cross(p, q); return l / np.linalg.norm(l[:, :2], axis=1, keepdims=True)


def consistent(vp, s, tol_deg=1.5):
    """angle between each segment and the line from its midpoint to the VP"""
    mid = (s[:, :2] + s[:, 2:]) / 2; d = s[:, 2:] - s[:, :2]
    if abs(vp[2]) < 1e-9:
        t = vp[:2]
    else:
        t = vp[:2] / vp[2] - mid
    c = np.abs((d * t).sum(1)) / (np.linalg.norm(d, axis=1) * np.linalg.norm(t, axis=-1 if t.ndim > 1 else 0) + 1e-9)
    return np.degrees(np.arccos(np.clip(c, -1, 1))) < tol_deg


def ransac_vp(s, it=3000, rng=np.random.default_rng(1)):
    L = homog(s); w = np.hypot(s[:, 2] - s[:, 0], s[:, 3] - s[:, 1]); best = (0, None, None)
    for _ in range(it):
        i, j = rng.choice(len(s), 2, replace=False)
        vp = np.cross(L[i], L[j])
        if np.linalg.norm(vp) < 1e-12:
            continue
        inl = consistent(vp, s)
        sc = w[inl].sum()
        if sc > best[0]:
            best = (sc, vp, inl)
    _, vp, inl = best
    # refine: least squares intersection of inlier lines
    A = L[inl]; vp = np.linalg.svd(A * w[inl, None])[2][-1]
    return vp, consistent(vp, s)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('src'); ap.add_argument('--frame', type=int, default=0); ap.add_argument('--out'); ap.add_argument('--draw')
    ap.add_argument('--n', type=int, default=3)
    a = ap.parse_args()
    if a.src.lower().endswith(('.mp4', '.mov', '.mkv', '.webm')):
        from vrvideo import read_frames
        rgb = next(f for _, f in read_frames(a.src, None, a.frame, a.frame))
    else:
        rgb = read_rgb(a.src)
    H, W = rgb.shape[:2]; c = np.array([W / 2, H / 2])
    s = segments(rgb); vps = []; left = s.copy()
    for k in range(a.n):
        if len(left) < 4:
            break
        vp, inl = ransac_vp(left)
        vps.append({'vp_h': vp.tolist(), 'xy': (vp[:2] / vp[2]).tolist() if abs(vp[2]) > 1e-9 else None, 'lines': int(inl.sum()),
                    'length_px': float(np.hypot(left[inl, 2] - left[inl, 0], left[inl, 3] - left[inl, 1]).sum()), 'segs': left[inl].tolist()})
        left = left[~inl]
    focal = []
    for i in range(len(vps)):
        for j in range(i + 1, len(vps)):
            if vps[i]['xy'] and vps[j]['xy']:
                d = -np.dot(np.array(vps[i]['xy']) - c, np.array(vps[j]['xy']) - c)
                focal.append({'pair': [i, j], 'f_px': round(math.sqrt(d), 2) if d > 0 else None})
    out = {'size': [W, H], 'vps': [{k: v for k, v in x.items() if k != 'segs'} for x in vps], 'focal_from_orthogonal_pairs': focal}
    if a.out:
        jdump(out, a.out)
    if a.draw:
        vis = rgb.copy(); cols = [(255, 40, 40), (40, 220, 40), (60, 120, 255), (255, 200, 0)]
        for k, x in enumerate(vps):
            for x1, y1, x2, y2 in x['segs']:
                cv2.line(vis, (int(x1), int(y1)), (int(x2), int(y2)), cols[k % 4], 2)
        write_rgb(a.draw, vis)
    print(json.dumps(out, indent=1))


if __name__ == '__main__':
    main()
