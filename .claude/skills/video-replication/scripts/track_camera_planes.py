"""Camera through a shot by PLANE-LIFTED PnP: a calibrated first frame (fit_set.py) plus known planes (table top, ground).
Each frame: KLT tracks static points (people masked), every point is lifted onto its plane with the previous camera, then
the new camera comes from PnP (RANSAC + refinement) on those 3D-2D pairs. Points on known planes keep PnP well-posed even when
the camera only pushes in or pans, where free structure-from-motion fails. Frames with too few points (motion-blur whips)
are marked and filled later.
usage: track_camera_planes.py <video> <start> <end> <params.json> <out.json>"""
import json, math, sys, numpy as np, cv2
from vrvideo import read_frames
from vrlib import img_lab, oklab2oklch

video, s0, s1, Pp, outp = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4], sys.argv[5]
P = json.load(open(Pp)); f = P['fit']['f_px']; zt = P['table']['z']
LK = dict(winSize=(21, 21), maxLevel=4, criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 30, 0.01))


def Rm(ax, ay, az):
    cx, sx, cy, sy, cz, sz = math.cos(ax), math.sin(ax), math.cos(ay), math.sin(ay), math.cos(az), math.sin(az)
    return np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]]) @ np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]]) @ np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])


FLIP = np.diag([1, -1, -1])


def pose_from_blender(loc, rot):
    Rb = Rm(*rot); Rcw = (Rb @ FLIP).T; t = -Rcw @ np.array(loc); return cv2.Rodrigues(Rcw)[0].ravel(), t


def blender_from_pose(rv, t):
    Rcw = cv2.Rodrigues(rv)[0]; C = -Rcw.T @ t; Rb = Rcw.T @ FLIP; sy = math.hypot(Rb[0, 0], Rb[1, 0])
    return C.tolist(), [math.atan2(Rb[2, 1], Rb[2, 2]), math.atan2(-Rb[2, 0], sy), math.atan2(Rb[1, 0], Rb[0, 0])]


def static_mask(rgb):
    lch = oklab2oklch(img_lab(rgb)); L, C, h = lch[..., 0], lch[..., 1], lch[..., 2]
    mov = ((C > 0.07) & ((h < 40) | (h > 300))) | (L < 0.28) | ((C > 0.03) & (C < 0.14) & (h > 40) & (h < 85) & (L > 0.55) & (L < 0.9) & (C > 0.05))
    mov = cv2.dilate(mov.astype(np.uint8), np.ones((15, 15), np.uint8)).astype(bool)
    return ~mov


rv, t = pose_from_blender(P['cam_loc'], P['cam_rot'])
prev = None; pts = None; lifted = None; out = []; table_poly = None
T = P['table']; c0 = np.array(T['corner']); uL = np.array(T['uL']); uR = np.array(T['uR'])
tab3 = np.array([c0, c0 + uL * T.get('len_L', 3), c0 + uL * T.get('len_L', 3) + uR * T.get('len_R', 1.5), c0 + uR * T.get('len_R', 1.5)])
tab3[:, 2] = zt
for i, frame in read_frames(video, None, s0, s1):
    g = cv2.cvtColor(frame, cv2.COLOR_RGB2GRAY); H, W = g.shape
    K = np.array([[f, 0, W / 2], [0, f, H / 2], [0, 0, 1]])
    ok_frame = True; n_used = 0
    if prev is not None and pts is not None and len(pts) >= 8:
        p1, st, _ = cv2.calcOpticalFlowPyrLK(prev, g, pts, None, **LK)
        pb, st2, _ = cv2.calcOpticalFlowPyrLK(g, prev, p1, None, **LK)
        good = (st.ravel() == 1) & (st2.ravel() == 1) & (np.linalg.norm((pts - pb).reshape(-1, 2), axis=1) < 0.6)
        X3 = lifted[good]; q = p1[good].reshape(-1, 2)
        if len(X3) >= 8:
            okp, rv2, t2, inl = cv2.solvePnPRansac(X3, q, K, None, rv.reshape(3, 1).copy(), t.reshape(3, 1).copy(), True, 300, 1.5)
            if okp and inl is not None and len(inl) >= 8:
                rv2, t2 = cv2.solvePnPRefineLM(X3[inl.ravel()], q[inl.ravel()], K, None, rv2, t2)
                rv, t = rv2.ravel(), t2.ravel(); n_used = len(inl)
                keep_ = np.zeros(len(X3), bool); keep_[inl.ravel()] = True
                X3, q = X3[keep_], q[keep_]
            else:
                ok_frame = False
        else:
            ok_frame = False
        pts, lifted = (np.float32(q).reshape(-1, 1, 2), X3) if len(X3) else (None, None)
    loc, rot = blender_from_pose(rv, t)
    out.append({'f': i, 'loc': loc, 'rot': rot, 'points': int(n_used), 'ok': bool(ok_frame)})
    # re-detect static points and lift them onto the table plane (inside the projected table) or the ground
    Rcw = cv2.Rodrigues(rv)[0]
    uv = (K @ (Rcw @ tab3.T + t[:, None])).T; inside = np.zeros((H, W), np.uint8)
    if (uv[:, 2] > 0).all():
        cv2.fillPoly(inside, [np.round(uv[:, :2] / uv[:, 2:]).astype(np.int32)], 1)
    lch = oklab2oklch(img_lab(frame)); L_, C_, h_ = lch[..., 0], lch[..., 1], lch[..., 2]
    cls_table = (C_ < 0.04) & (L_ > 0.7) & (inside > 0)
    cls_baton = (C_ > 0.12) & (h_ > 240) & (h_ < 285)
    cls_ground = ((C_ > 0.06) & (h_ > 25) & (h_ < 75) & (L_ > 0.4)) | ((C_ < 0.06) & (L_ > 0.45) & (inside == 0) & ~((L_ > 0.85) & (C_ < 0.04)))
    allowed = (cls_table | cls_baton | cls_ground) & static_mask(frame)
    m = cv2.erode(allowed.astype(np.uint8), np.ones((5, 5), np.uint8)) * 255
    have = 0 if pts is None else len(pts)
    if have >= 150:
        prev = g; continue
    if pts is not None:
        for (u, v) in pts.reshape(-1, 2):
            cv2.circle(m, (int(u), int(v)), 8, 0, -1)
    cand = cv2.goodFeaturesToTrack(g, 500 - have, 0.005, 6, mask=m)
    old_pts, old_lifted = pts, lifted
    pts, lifted = None, None
    if cand is not None:
        cand = cand.reshape(-1, 2); Cw = -Rcw.T @ t; keep, X = [], []
        bb = np.array(P['baton']['base']); br = P['baton']['radius']; bh = P['baton']['height']
        for (u, v) in cand:
            ui, vi = int(v), int(u)
            d = Rcw.T @ np.linalg.inv(K) @ np.array([u, v, 1.0]); d /= np.linalg.norm(d)
            hit = None
            if cls_baton[ui, vi]:  # ray vs vertical cylinder
                ox, oy = Cw[0] - bb[0], Cw[1] - bb[1]; A = d[0] ** 2 + d[1] ** 2; Bq = 2 * (ox * d[0] + oy * d[1]); Cq = ox ** 2 + oy ** 2 - br ** 2
                disc = Bq * Bq - 4 * A * Cq
                if disc > 0 and A > 1e-9:
                    s_ = (-Bq - math.sqrt(disc)) / (2 * A); p_ = Cw + s_ * d
                    if s_ > 0 and bb[2] <= p_[2] <= bb[2] + bh: hit = p_
            elif cls_table[ui, vi] or cls_ground[ui, vi]:
                z = zt if cls_table[ui, vi] else 0.0
                if d[2] < -1e-6 and Cw[2] > z:
                    s_ = (z - Cw[2]) / d[2]
                    if 0 < s_ < 60: hit = Cw + s_ * d
            if hit is not None:
                keep.append((u, v)); X.append(hit)
        if keep:
            pts = np.float32(keep).reshape(-1, 1, 2); lifted = np.float64(X)
    if old_pts is not None:
        pts = old_pts if pts is None else np.concatenate([old_pts, pts]); lifted = old_lifted if lifted is None else np.concatenate([old_lifted, lifted])
    prev = g
json.dump({'fps': 30, 'f_px': f, 'frames': out}, open(outp, 'w'), indent=1)
bad = [o['f'] for o in out if not o['ok']]
print(f'{len(out)} frames; failed {len(bad)}: {bad[:12]}{"..." if len(bad) > 12 else ""}; median points {int(np.median([o["points"] for o in out[1:]]))}')
