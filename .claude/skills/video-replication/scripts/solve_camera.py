"""CPU camera solver for one shot: KLT tracks -> incremental structure-from-motion on keyframes -> bundle adjustment with the
focal length free -> PnP for every frame -> Blender camera keys. Moving things (people, hands) are rejected as RANSAC outliers;
pass --mask-boxes to exclude known movers. Monocular scale is arbitrary: --scale-pair gives two tracked image points and their
real distance (metres) to fix it, else the first keyframe pair baseline is 1.
usage: solve_camera.py <video> <start> <end> <out.json> [--key 5] [--f-guess 900 1400 2200]
out: {"fps","size","f_px","lens_mm" (sensor 36 vertical),"frames":[{"f","R":3x3 world->cam (OpenCV),"t":[3],"blender":{"loc","rot_euler"}}],
      "points":[[x,y,z],...], "reproj_px": {"mean","p95"}}"""
import argparse, math, numpy as np, cv2
from scipy.optimize import least_squares
from scipy.sparse import lil_matrix
from vrvideo import read_frames, probe
from vrlib import jdump

LK = dict(winSize=(21, 21), maxLevel=3, criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 30, 0.01))


def mover_mask(rgb, spec):
    """255 where features may be taken: everything except the colour classes of moving things (people, hands, liquid),
    dilated so their edges and soft shadows are excluded too. spec: 'red,skin,dark' etc."""
    from vrlib import img_lab, oklab2oklch
    lch = oklab2oklch(img_lab(rgb)); L, C, h = lch[..., 0], lch[..., 1], lch[..., 2]
    cls = {'red': (C > 0.07) & ((h < 40) | (h > 340)), 'skin': (C > 0.03) & (C < 0.13) & (h > 40) & (h < 85) & (L > 0.55) & (L < 0.9),
           'dark': L < 0.28, 'pink': (C > 0.07) & (h > 330) | ((C > 0.07) & (h < 360) & (h > 300))}
    m = np.zeros(L.shape, bool)
    for k in spec.split(','):
        if k:
            m |= cls[k]
    m = cv2.dilate(m.astype(np.uint8), np.ones((17, 17), np.uint8)).astype(bool)
    return np.where(m, 0, 255).astype(np.uint8)


def build_tracks(video, s, e, max_pts=1500, movers=''):
    tracks, live, frames = [], {}, []
    prev = None; nid = 0
    for i, f in read_frames(video, None, s, e):
        g = cv2.cvtColor(f, cv2.COLOR_RGB2GRAY); frames.append(i)
        if prev is not None and live:
            ids = list(live); p0 = np.float32([live[k] for k in ids]).reshape(-1, 1, 2)
            p1, st, _ = cv2.calcOpticalFlowPyrLK(prev, g, p0, None, **LK)
            pb, st2, _ = cv2.calcOpticalFlowPyrLK(g, prev, p1, None, **LK)
            ok = (st.ravel() == 1) & (st2.ravel() == 1) & (np.linalg.norm((p0 - pb).reshape(-1, 2), axis=1) < 0.5)
            new = {}
            mm = mover_mask(f, movers) if movers else None
            for k, o, p in zip(ids, ok, p1.reshape(-1, 2)):
                if o and mm is not None:
                    xi, yi = int(min(max(p[0], 0), g.shape[1] - 1)), int(min(max(p[1], 0), g.shape[0] - 1))
                    o = mm[yi, xi] > 0  # a point that walks onto a mover is dropped
                if o:
                    new[k] = (float(p[0]), float(p[1])); tracks[k][i] = new[k]
            live = new
        if len(live) < max_pts * 0.7:
            m = mover_mask(f, movers) if movers else np.full(g.shape, 255, np.uint8)
            for (x, y) in live.values():
                cv2.circle(m, (int(x), int(y)), 8, 0, -1)
            pts = cv2.goodFeaturesToTrack(g, max_pts - len(live), 0.003, 5, mask=m)
            for p in (pts.reshape(-1, 2) if pts is not None else []):
                live[nid] = (float(p[0]), float(p[1])); tracks.append({i: live[nid]}); nid += 1
        prev = g
    return tracks, frames


def project(P, R, t, f, c):
    X = (R @ P.T).T + t
    return np.stack([f * X[:, 0] / X[:, 2] + c[0], f * X[:, 1] / X[:, 2] + c[1]], 1), X[:, 2]


def ba(cams, pts, obs, f, c, fix_first=True, refine_f=True):
    """cams: list of (rvec,t); pts: Nx3; obs: list of (cam_i, pt_j, u, v). Robust (soft-L1) bundle adjustment."""
    nc, npnt = len(cams), len(pts)
    x0 = np.concatenate([np.concatenate([r.ravel(), t.ravel()]) for r, t in cams] + [pts.ravel(), [f]])
    ci = np.array([o[0] for o in obs]); pj = np.array([o[1] for o in obs]); uv = np.array([[o[2], o[3]] for o in obs])

    def res(x):
        C = x[:nc * 6].reshape(nc, 6); P = x[nc * 6:nc * 6 + npnt * 3].reshape(npnt, 3); ff = x[-1] if refine_f else f
        out = np.empty((len(obs), 2))
        for k in range(nc):
            sel = ci == k
            if not sel.any():
                continue
            R = cv2.Rodrigues(C[k, :3])[0]
            out[sel] = project(P[pj[sel]], R, C[k, 3:], ff, c)[0] - uv[sel]
        r = out.ravel()
        if fix_first:  # gauge: keep camera 0 fixed and the scale of camera 1's translation
            r = np.concatenate([r, 100 * (x[:6] - x0[:6]), [100 * (np.linalg.norm(C[1, 3:]) - np.linalg.norm(x0[9:12]))] if nc > 1 else []])
        return r

    A = lil_matrix((len(obs) * 2 + (7 if fix_first and nc > 1 else (6 if fix_first else 0)), len(x0)), dtype=int)
    for k, (i, j) in enumerate(zip(ci, pj)):
        A[2 * k:2 * k + 2, i * 6:i * 6 + 6] = 1; A[2 * k:2 * k + 2, nc * 6 + j * 3:nc * 6 + j * 3 + 3] = 1; A[2 * k:2 * k + 2, -1] = 1
    base = len(obs) * 2
    if fix_first:
        for q in range(6):
            A[base + q, q] = 1
        if nc > 1:
            A[base + 6, 6:12] = 1
    r = least_squares(res, x0, jac_sparsity=A, loss='soft_l1', f_scale=1.5, x_scale='jac', max_nfev=60, method='trf')
    x = r.x; C = x[:nc * 6].reshape(nc, 6)
    return [(C[k, :3].copy(), C[k, 3:].copy()) for k in range(nc)], x[nc * 6:nc * 6 + npnt * 3].reshape(npnt, 3), (x[-1] if refine_f else f)


def solve(tracks, frames, W, H, f_guess, key=5, fix_f=False):
    c = (W / 2, H / 2)
    kf = frames[::key] + ([frames[-1]] if frames[-1] not in frames[::key] else [])
    # init pair: first keyframe and the first later one with enough parallax
    a0 = kf[0]; best = None
    for b in kf[1:]:
        com = [t for t in tracks if a0 in t and b in t]
        if len(com) < 30:
            break
        d = np.median([np.hypot(t[a0][0] - t[b][0], t[a0][1] - t[b][1]) for t in com])
        best = b
        if d > 12:
            break
    K = np.array([[f_guess, 0, c[0]], [0, f_guess, c[1]], [0, 0, 1]])
    com = [k for k, t in enumerate(tracks) if a0 in t and best in t]
    p0 = np.float64([tracks[k][a0] for k in com]); p1 = np.float64([tracks[k][best] for k in com])
    E, inl = cv2.findEssentialMat(p0, p1, K, cv2.RANSAC, 0.999, 1.0)
    _, R, t, inl2 = cv2.recoverPose(E, p0, p1, K, mask=inl)
    P0 = K @ np.hstack([np.eye(3), np.zeros((3, 1))]); P1 = K @ np.hstack([R, t])
    good = inl2.ravel() > 0
    X = cv2.triangulatePoints(P0, P1, p0[good].T, p1[good].T); X = (X[:3] / X[3]).T
    pid = {com[i]: n for n, i in enumerate(np.where(good)[0])}
    pts = list(X)
    cams = {a0: (np.zeros(3), np.zeros(3)), best: (cv2.Rodrigues(R)[0].ravel(), t.ravel())}
    f = f_guess
    order = [k for k in kf if k not in cams]
    for fr in order:  # incremental: PnP then triangulate new points against the nearest solved keyframe
        ks = [k for k, t in enumerate(tracks) if fr in t and k in pid]
        if len(ks) < 8:
            continue
        obj = np.float64([pts[pid[k]] for k in ks]); img = np.float64([tracks[k][fr] for k in ks])
        K = np.array([[f, 0, c[0]], [0, f, c[1]], [0, 0, 1]])
        ok, rv, tv, inl = cv2.solvePnPRansac(obj, img, K, None, reprojectionError=3.0, iterationsCount=300)
        if not ok or inl is None or len(inl) < 6:
            continue
        cams[fr] = (rv.ravel(), tv.ravel())
        ref = min((k for k in cams if k != fr), key=lambda k: abs(k - fr))
        new = [k for k, t in enumerate(tracks) if fr in t and ref in t and k not in pid]
        if new:
            Ra = cv2.Rodrigues(cams[ref][0])[0]; Rb = cv2.Rodrigues(cams[fr][0])[0]
            Pa = K @ np.hstack([Ra, cams[ref][1][:, None]]); Pb = K @ np.hstack([Rb, cams[fr][1][:, None]])
            qa = np.float64([tracks[k][ref] for k in new]); qb = np.float64([tracks[k][fr] for k in new])
            Xn = cv2.triangulatePoints(Pa, Pb, qa.T, qb.T); Xn = (Xn[:3] / Xn[3]).T
            for k, x in zip(new, Xn):
                za = (Ra @ x + cams[ref][1])[2]; zb = (Rb @ x + cams[fr][1])[2]
                if za > 0 and zb > 0 and abs(fr - ref) >= 2:
                    pid[k] = len(pts); pts.append(x)
    # bundle adjustment on keyframes
    ck = sorted(cams); cl = [cams[k] for k in ck]; P = np.array(pts)
    obs = [(i, pid[k], *tracks[k][fr]) for i, fr in enumerate(ck) for k in pid if fr in tracks[k]]
    for it in range(2):
        cl, P, f = ba(cl, P, obs, f, c, refine_f=not fix_f)
        # drop outliers (movers) and repeat
        errs = []
        for (i, j, u, v) in obs:
            R = cv2.Rodrigues(cl[i][0])[0]; uv, z = project(P[j:j + 1], R, cl[i][1], f, c); errs.append(np.hypot(uv[0, 0] - u, uv[0, 1] - v) if z[0] > 0 else 99)
        errs = np.array(errs); thr = max(2.0, np.percentile(errs, 90))
        obs = [o for o, e in zip(obs, errs) if e < thr]
    cams = dict(zip(ck, cl))
    return cams, P, f, pid, obs


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('video'); ap.add_argument('start', type=int); ap.add_argument('end', type=int); ap.add_argument('out')
    ap.add_argument('--key', type=int, default=5); ap.add_argument('--f-guess', type=float, nargs='*', default=[700, 1100, 1700])
    ap.add_argument('--sensor-mm', type=float, default=36.0); ap.add_argument('--movers', default='', help='colour classes of moving things to exclude, e.g. red,skin,dark')
    ap.add_argument('--fix-f', action='store_true', help='keep the focal from --f-guess (e.g. measured by vanish.py); a forward dolly cannot separate focal from depth')
    a = ap.parse_args()
    pr = probe(a.video); W, H = pr['w'], pr['h']; c = (W / 2, H / 2)
    tracks, frames = build_tracks(a.video, a.start, a.end, movers=a.movers)
    tracks = [t for t in tracks if len(t) >= 8]
    print(f'{len(tracks)} tracks over {len(frames)} frames', flush=True)
    best = None
    for fg in a.f_guess:
        try:
            cams, P, f, pid, obs = solve(tracks, frames, W, H, fg, a.key, a.fix_f)
        except Exception as ex:
            print('f guess', fg, 'failed:', ex); continue
        e = []
        for k, (rv, tv) in cams.items():
            R = cv2.Rodrigues(rv)[0]
            for tk, j in pid.items():
                if k in tracks[tk]:
                    uv, z = project(P[j:j + 1], R, tv, f, c)
                    if z[0] > 0:
                        e.append(np.hypot(*(uv[0] - np.array(tracks[tk][k]))))
        e = np.array(e); score = float(np.median(e))
        print(f'f guess {fg}: solved f {f:.1f} px, keyframes {len(cams)}, points {len(P)}, reproj median {score:.3f} px', flush=True)
        if best is None or score < best[0]:
            best = (score, cams, P, f, pid, e)
    score, cams, P, f, pid, e = best
    # every frame: PnP against the solved points, seeded by the nearest keyframe
    K = np.array([[f, 0, c[0]], [0, f, c[1]], [0, 0, 1]]); out = []
    for fr in frames:
        if fr in cams:
            rv, tv = cams[fr]
        else:
            ks = [k for k, t in enumerate(tracks) if fr in t and k in pid]
            near = min(cams, key=lambda k: abs(k - fr)); rv, tv = cams[near]
            if len(ks) >= 8:
                obj = np.float64([P[pid[k]] for k in ks]); img = np.float64([tracks[k][fr] for k in ks])
                ok, rv2, tv2, _ = cv2.solvePnPRansac(obj, img, K, None, rv.copy().reshape(3, 1), tv.copy().reshape(3, 1), True, 200, 2.0)
                if ok:
                    rv, tv = rv2.ravel(), tv2.ravel()
        R = cv2.Rodrigues(np.asarray(rv, float))[0]; t = np.asarray(tv, float).ravel()
        Cw = -R.T @ t; Rw = R.T @ np.diag([1, -1, -1])  # OpenCV cam (x right, y down, z fwd) -> Blender cam (y up, looks -z)
        # world: OpenCV world -> Blender world (x, y, z) = (x, z, -y): y-down world becomes z-up
        Mw = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]])
        loc = Mw @ Cw; Rb = Mw @ Rw
        sy = math.hypot(Rb[0, 0], Rb[1, 0])
        eul = [math.atan2(Rb[2, 1], Rb[2, 2]), math.atan2(-Rb[2, 0], sy), math.atan2(Rb[1, 0], Rb[0, 0])]
        out.append({'f': fr, 'R': R.round(6).tolist(), 't': t.round(6).tolist(), 'blender': {'loc': loc.round(5).tolist(), 'rot_euler': [round(x, 6) for x in eul]}})
    Pb = (np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]]) @ P.T).T
    jdump({'fps': pr['fps'], 'size': [W, H], 'f_px': round(f, 2), 'lens_mm': round(f / H * a.sensor_mm, 3), 'sensor_mm': a.sensor_mm, 'frames': out,
           'points_blender': Pb.round(4).tolist(), 'reproj_px': {'median': round(float(np.median(e)), 3), 'p95': round(float(np.percentile(e, 95)), 3)}}, a.out)
    print(f'solved: f {f:.1f} px = {f / H * a.sensor_mm:.2f} mm (36 mm vertical sensor), reproj median {np.median(e):.3f} px, p95 {np.percentile(e, 95):.2f} px')


if __name__ == '__main__':
    main()
