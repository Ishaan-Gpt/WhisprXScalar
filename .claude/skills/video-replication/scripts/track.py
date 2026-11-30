"""Per-frame motion of the CAMERA and of each OBJECT inside one shot, every frame (motion is never read at 1 fps).
Camera first: KLT features on everything except the objects -> frame-to-frame similarity (RANSAC) -> cumulative pan x/y,
zoom (scale) and roll. Objects: KLT features inside each box -> similarity per frame -> centre, scale, rotation in SCREEN
space, and the same with the camera removed (WORLD = what the object did by itself).
usage: track.py <video> <start> <end> <out.json> [--box name x y w h ...] [--blobs] [--size 360 640]
--blobs : auto-find compact blobs that differ from the ground (spheres, balls, particles) and track each by nearest match.
out: {"fps", "t": [...], "camera": {"x","y","scale","rot"}, "objects": {name: {"x","y","scale","rot","wx","wy","lost"}}}"""
import argparse, math, numpy as np, cv2
from vrvideo import read_frames, probe
from vrlib import jdump

LK = dict(winSize=(21, 21), maxLevel=3, criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 30, 0.01))


def sim_params(M):
    s = math.hypot(M[0, 0], M[1, 0]); r = math.degrees(math.atan2(M[1, 0], M[0, 0]))
    return M[0, 2], M[1, 2], s, r


def to3(M):
    return np.vstack([M, [0, 0, 1]])


def track_pts(g0, g1, pts):
    if pts is None or len(pts) < 4:
        return None, None
    p1, st, _ = cv2.calcOpticalFlowPyrLK(g0, g1, pts, None, **LK)
    p0r, st2, _ = cv2.calcOpticalFlowPyrLK(g1, g0, p1, None, **LK)  # forward-backward check
    ok = (st.ravel() == 1) & (st2.ravel() == 1) & (np.linalg.norm(pts - p0r, axis=-1).ravel() < 0.7)
    return pts[ok], p1[ok]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('video'); ap.add_argument('start', type=int); ap.add_argument('end', type=int); ap.add_argument('out')
    ap.add_argument('--box', nargs=5, action='append', default=[], metavar=('NAME', 'X', 'Y', 'W', 'H'))
    ap.add_argument('--blobs', action='store_true'); ap.add_argument('--no-camera', action='store_true')
    a = ap.parse_args()
    fps = probe(a.video)['fps']
    boxes = {b[0]: np.array([float(v) for v in b[1:]]) for b in a.box}
    cam = np.eye(3); C = {'x': [], 'y': [], 'scale': [], 'rot': []}
    O = {n: {'x': [], 'y': [], 'scale': [], 'rot': [], 'wx': [], 'wy': [], 'lost': []} for n in boxes}
    acc = {n: np.eye(3) for n in boxes}
    blobs_out = []
    prev, t = None, []
    for i, f in read_frames(a.video, None, a.start, a.end):
        g = cv2.cvtColor(f, cv2.COLOR_RGB2GRAY)
        H, W = g.shape
        if a.blobs:
            blobs_out.append(find_blobs(f))
        if prev is not None:
            mask = np.full(g.shape, 255, np.uint8)
            for n, b in boxes.items():
                x, y, w, h = b.astype(int); cv2.rectangle(mask, (x - 4, y - 4), (x + w + 4, y + h + 4), 0, -1)
            Mc = np.eye(3)
            if not a.no_camera:
                pts = cv2.goodFeaturesToTrack(prev, 400, 0.01, 7, mask=mask)
                p0, p1 = track_pts(prev, g, pts)
                if p0 is not None and len(p0) >= 8:
                    M, inl = cv2.estimateAffinePartial2D(p0, p1, method=cv2.RANSAC, ransacReprojThreshold=1.0)
                    if M is not None:
                        Mc = to3(M); cam = Mc @ cam
            for n, b in boxes.items():
                score, c, sc = match_template(g, tmpls[n], state[n]['c'], state[n]['s'])
                if c is None or score < 0.5:
                    O[n]['lost'].append(True); continue
                rot = state[n]['r']
                x, y, w, h = b
                m = np.zeros(g.shape, np.uint8); cv2.rectangle(m, (int(x), int(y)), (int(x + w), int(y + h)), 255, -1)
                pts = cv2.goodFeaturesToTrack(prev, 80, 0.01, 3, mask=m)
                p0, p1 = track_pts(prev, g, pts)
                if p0 is not None and len(p0) >= 6:  # rotation only, from KLT on the object's own points
                    pred = (Mc[:2, :2] @ p0.reshape(-1, 2).T).T + Mc[:2, 2]
                    own = np.linalg.norm(p1.reshape(-1, 2) - pred, axis=1) > 0.6
                    if own.sum() >= 6:
                        M, _ = cv2.estimateAffinePartial2D(p0[own], p1[own], method=cv2.RANSAC, ransacReprojThreshold=1.0)
                        if M is not None:
                            rot += sim_params(M)[3]
                state[n] = {'c': c, 's': sc, 'r': rot, 'score': score}
                w0, h0 = tmpls[n].shape[1] * sc, tmpls[n].shape[0] * sc
                boxes[n] = np.array([c[0] - w0 / 2, c[1] - h0 / 2, w0, h0]); O[n]['lost'].append(False)
        else:
            tmpls = {n: g[int(b[1]):int(b[1] + b[3]), int(b[0]):int(b[0] + b[2])].copy() for n, b in boxes.items()}
            state = {n: {'c': (b[0] + b[2] / 2, b[1] + b[3] / 2), 's': 1.0, 'r': 0.0} for n, b in boxes.items()}
            for n in boxes:
                O[n]['lost'].append(False)
        tx, ty, s, r = sim_params(cam)
        # camera move expressed as where the frame centre went: a pan right shows content moving left
        for k, v in zip(('x', 'y', 'scale', 'rot'), (tx + (s - 1) * W / 2, ty + (s - 1) * H / 2, s, r)):
            C[k].append(round(float(v), 4))
        inv = np.linalg.inv(cam)
        for n, b in boxes.items():
            cx, cy = b[0] + b[2] / 2, b[1] + b[3] / 2
            so, ro = state[n]['s'], state[n]['r']
            w0 = inv @ np.array([cx, cy, 1])
            for k, v in zip(('x', 'y', 'scale', 'rot', 'wx', 'wy'), (cx, cy, so, ro, w0[0], w0[1])):
                O[n][k].append(round(float(v), 4))
        t.append(i); prev = g
    out = {'fps': fps, 't': t, 'camera': C, 'objects': O}
    if a.blobs:
        out['blobs'] = link_blobs(blobs_out, t)
    jdump(out, a.out)
    print(f'{len(t)} frames tracked; objects: {list(O)}' + (f"; blob tracks: {len(out['blobs'])}" if a.blobs else ''))


def match_template(g, tmpl, last_c, last_s, search=90, scales=None):
    """Find the first-frame appearance of an object in this frame: normalised cross-correlation over a +-search px window,
    scales around the last scale; sub-pixel peak by a parabola. Never drifts (always compares to frame 1's look)."""
    best = (-2, None, None)
    H, W = g.shape
    for sc in (scales if scales is not None else last_s * np.linspace(0.92, 1.08, 17)):
        th, tw = int(round(tmpl.shape[0] * sc)), int(round(tmpl.shape[1] * sc))
        if th < 6 or tw < 6:
            continue
        t = cv2.resize(tmpl, (tw, th), interpolation=cv2.INTER_AREA if sc < 1 else cv2.INTER_LINEAR)
        x0 = int(max(0, last_c[0] - tw / 2 - search)); y0 = int(max(0, last_c[1] - th / 2 - search))
        x1 = int(min(W, last_c[0] + tw / 2 + search)); y1 = int(min(H, last_c[1] + th / 2 + search))
        win = g[y0:y1, x0:x1]
        if win.shape[0] <= th or win.shape[1] <= tw:
            continue
        r = cv2.matchTemplate(win, t, cv2.TM_CCOEFF_NORMED)
        _, mv, _, ml = cv2.minMaxLoc(r)
        if mv > best[0]:
            px, py = float(ml[0]), float(ml[1])
            if 0 < ml[0] < r.shape[1] - 1:
                l, c_, rr = r[ml[1], ml[0] - 1], r[ml[1], ml[0]], r[ml[1], ml[0] + 1]; dn = l - 2 * c_ + rr
                px += 0.5 * (l - rr) / dn if dn != 0 else 0
            if 0 < ml[1] < r.shape[0] - 1:
                u, c_, d = r[ml[1] - 1, ml[0]], r[ml[1], ml[0]], r[ml[1] + 1, ml[0]]; dn = u - 2 * c_ + d
                py += 0.5 * (u - d) / dn if dn != 0 else 0
            best = (mv, (x0 + px + tw / 2, y0 + py + th / 2), sc)
    return best


def find_blobs(rgb):
    """compact things that differ from the ground colour (median of the frame border)"""
    lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
    border = np.concatenate([lab[:4].reshape(-1, 3), lab[-4:].reshape(-1, 3), lab[:, :4].reshape(-1, 3), lab[:, -4:].reshape(-1, 3)])
    bg = np.median(border, 0)
    d = np.linalg.norm(lab - bg, axis=-1)
    m = (d > 18).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    n, lab_, st, cen = cv2.connectedComponentsWithStats(m)
    out = []
    for k in range(1, n):
        x, y, w, h, area = st[k]
        if area < 12 or y < 2 and h < 6:
            continue
        mm = (lab_[y:y + h, x:x + w] == k).astype(np.uint8)
        # sharpness of the blob's edge = depth-of-field cue (mean gradient on its rim)
        gg = cv2.cvtColor(rgb[y:y + h, x:x + w], cv2.COLOR_RGB2GRAY).astype(np.float32)
        gm = np.hypot(cv2.Sobel(gg, cv2.CV_32F, 1, 0), cv2.Sobel(gg, cv2.CV_32F, 0, 1))
        rim = mm.astype(bool) & ~cv2.erode(mm, np.ones((3, 3), np.uint8)).astype(bool)
        out.append({'cx': float(cen[k][0]), 'cy': float(cen[k][1]), 'r': float(math.sqrt(area / math.pi)), 'area': int(area),
                    'bbox': [int(x), int(y), int(w), int(h)], 'edge_sharpness': float(gm[rim].mean()) if rim.any() else 0.0,
                    'mean_rgb': [float(v) for v in rgb[y:y + h, x:x + w][mm.astype(bool)].mean(0)]})
    return out


def link_blobs(per_frame, t, max_jump=25):
    """greedy nearest-neighbour linking (radius-normalised) into tracks; merges/splits end a track and start new ones."""
    tracks, live = [], []
    for fi, blobs in zip(t, per_frame):
        used = set(); nxt = []
        for tr in live:
            last = tr['pts'][-1]
            best, bd = None, 1e9
            for j, b in enumerate(blobs):
                if j in used:
                    continue
                dd = math.hypot(b['cx'] - last['cx'], b['cy'] - last['cy']) + 3 * abs(b['r'] - last['r'])
                if dd < bd:
                    best, bd = j, dd
            if best is not None and bd < max_jump:
                used.add(best); b = dict(blobs[best]); b['f'] = fi; tr['pts'].append(b); nxt.append(tr)
            else:
                tracks.append(tr)
        for j, b in enumerate(blobs):
            if j not in used:
                b = dict(b); b['f'] = fi; nxt.append({'pts': [b]})
        live = nxt
    tracks += live
    return [{'id': k, 'f0': tr['pts'][0]['f'], 'f1': tr['pts'][-1]['f'], 'pts': tr['pts']} for k, tr in enumerate(tracks) if len(tr['pts']) >= 3]


if __name__ == '__main__':
    main()
