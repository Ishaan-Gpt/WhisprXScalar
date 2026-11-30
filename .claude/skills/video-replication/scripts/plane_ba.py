"""Plane-constrained bundle adjustment for a whole shot (no drift). Unknowns: each frame's camera (6) and each landmark's
position ON its plane (2: x, y; z is the plane's). Observations: KLT tracks of static points (people masked), classed table /
ground by colour + projected table outline at first sight. Robust soft-L1 loss, outlier pruning, frame 0 pinned to the
calibrated camera (gauge + scale). Init poses from track_camera_planes.py (any quality) or the first-frame pose.
usage: plane_ba.py <video> <start> <end> <params.json> <init_cam.json|-> <out.json> [--stride 1]"""
import json, math, sys, numpy as np, cv2
from scipy.optimize import least_squares
from scipy.sparse import lil_matrix
from vrvideo import read_frames
from vrlib import img_lab, oklab2oklch
import importlib.util

video, s0, s1, Pp, initp, outp = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4], sys.argv[5], sys.argv[6]
P = json.load(open(Pp)); f = P['fit']['f_px']; zt = P['table']['z']
LK = dict(winSize=(21, 21), maxLevel=4, criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 30, 0.01))
FLIP = np.diag([1, -1, -1])


def Rm(ax, ay, az):
    cx, sx, cy, sy, cz, sz = math.cos(ax), math.sin(ax), math.cos(ay), math.sin(ay), math.cos(az), math.sin(az)
    return np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]]) @ np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]]) @ np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])


def to_pose(loc, rot):
    Rcw = (Rm(*rot) @ FLIP).T; return np.r_[cv2.Rodrigues(Rcw)[0].ravel(), -Rcw @ np.array(loc)]


def to_blender(p):
    Rcw = cv2.Rodrigues(p[:3])[0]; C = -Rcw.T @ p[3:]; Rb = Rcw.T @ FLIP; sy = math.hypot(Rb[0, 0], Rb[1, 0])
    return C.tolist(), [math.atan2(Rb[2, 1], Rb[2, 2]), math.atan2(-Rb[2, 0], sy), math.atan2(Rb[1, 0], Rb[0, 0])]


# ---- tracks ----
T = P['table']; c0 = np.array(T['corner']); uL = np.array(T['uL']); uR = np.array(T['uR'])
tab3 = np.array([c0, c0 + uL * T.get('len_L', 3), c0 + uL * T.get('len_L', 3) + uR * T.get('len_R', 1.5), c0 + uR * T.get('len_R', 1.5)]); tab3[:, 2] = zt
init = {o['f']: to_pose(o['loc'], o['rot']) for o in json.load(open(initp))['frames']} if initp != '-' else {}
p0 = to_pose(P['cam_loc'], P['cam_rot'])
frames, tracks, live, prev = [], [], {}, None
for i, fr in read_frames(video, None, s0, s1):
    g = cv2.cvtColor(fr, cv2.COLOR_RGB2GRAY); H, W = g.shape; frames.append(i)
    K = np.array([[f, 0, W / 2], [0, f, H / 2], [0, 0, 1]])
    lch = oklab2oklch(img_lab(fr)); L_, C_, h_ = lch[..., 0], lch[..., 1], lch[..., 2]
    mov = ((C_ > 0.07) & ((h_ < 40) | (h_ > 300))) | (L_ < 0.28) | ((C_ > 0.05) & (C_ < 0.14) & (h_ > 40) & (h_ < 85) & (L_ > 0.55) & (L_ < 0.9))
    mov |= (C_ > 0.12) & (h_ > 240) & (h_ < 285)  # baton: not a plane point
    static = ~cv2.dilate(mov.astype(np.uint8), np.ones((15, 15), np.uint8)).astype(bool)
    if prev is not None and live:
        ids = list(live); q0 = np.float32([live[k] for k in ids]).reshape(-1, 1, 2)
        q1, st, _ = cv2.calcOpticalFlowPyrLK(prev, g, q0, None, **LK); qb, st2, _ = cv2.calcOpticalFlowPyrLK(g, prev, q1, None, **LK)
        ok = (st.ravel() == 1) & (st2.ravel() == 1) & (np.linalg.norm((q0 - qb).reshape(-1, 2), axis=1) < 0.6)
        nl = {}
        for k, o, q in zip(ids, ok, q1.reshape(-1, 2)):
            if o and 0 <= q[0] < W and 0 <= q[1] < H and static[int(q[1]), int(q[0])]:
                nl[k] = (float(q[0]), float(q[1])); tracks[k]['obs'][i] = nl[k]
        live = nl
    if len(live) < 250:
        pose = init.get(i, p0); Rcw = cv2.Rodrigues(pose[:3])[0]; t = pose[3:]
        uv = (K @ (Rcw @ tab3.T + t[:, None])).T; inside = np.zeros((H, W), np.uint8)
        if (uv[:, 2] > 0).all():
            cv2.fillPoly(inside, [np.round(uv[:, :2] / uv[:, 2:]).astype(np.int32)], 1)
        cls_table = (C_ < 0.04) & (L_ > 0.7) & (inside > 0)
        cls_ground = ((C_ > 0.06) & (h_ > 25) & (h_ < 75) & (L_ > 0.4)) | ((C_ < 0.05) & (L_ > 0.6) & (inside == 0) & (L_ < 0.85))
        m = (cv2.erode(((cls_table | cls_ground) & static).astype(np.uint8), np.ones((5, 5), np.uint8)) * 255)
        for q in live.values():
            cv2.circle(m, (int(q[0]), int(q[1])), 8, 0, -1)
        cand = cv2.goodFeaturesToTrack(g, 400 - len(live), 0.004, 6, mask=m)
        for (u, v) in (cand.reshape(-1, 2) if cand is not None else []):
            cls = 'table' if cls_table[int(v), int(u)] else 'ground'
            tracks.append({'cls': cls, 'f0': i, 'obs': {i: (float(u), float(v))}}); live[len(tracks) - 1] = (float(u), float(v))
    prev = g
tracks = [t for t in tracks if len(t['obs']) >= 6]
fidx = {fr: k for k, fr in enumerate(frames)}; nF, nL = len(frames), len(tracks)
print(f'{nL} tracks over {nF} frames', flush=True)
# ---- init ----
poses = np.zeros((nF, 6)); last = p0
for k, fr in enumerate(frames):
    last = init.get(fr, last); poses[k] = last
poses[0] = p0
K = np.array([[f, 0, W / 2], [0, f, H / 2], [0, 0, 1]]); Ki = np.linalg.inv(K)
zl = np.array([zt if t['cls'] == 'table' else 0.0 for t in tracks]); XY = np.zeros((nL, 2))
for j, t in enumerate(tracks):
    fr = t['f0']; pz = poses[fidx[fr]]; Rcw = cv2.Rodrigues(pz[:3])[0]; Cw = -Rcw.T @ pz[3:]
    u, v = t['obs'][fr]; d = Rcw.T @ Ki @ np.array([u, v, 1.0]); s = (zl[j] - Cw[2]) / d[2] if abs(d[2]) > 1e-9 else 1.0
    s = s if 0 < s < 80 else 5.0; XY[j] = (Cw + s * d)[:2]
obs = np.array([(fidx[fr], j, u, v) for j, t in enumerate(tracks) for fr, (u, v) in t['obs'].items()], float)
print(f'{len(obs)} observations', flush=True)


def residuals(x, obs):
    ps = np.vstack([p0, x[:(nF - 1) * 6].reshape(nF - 1, 6)]); xy = x[(nF - 1) * 6:].reshape(nL, 2)
    fi = obs[:, 0].astype(int); lj = obs[:, 1].astype(int)
    X = np.c_[xy[lj], zl[lj]]
    out = np.empty((len(obs), 2))
    for k in np.unique(fi):
        sel = fi == k; R = cv2.Rodrigues(ps[k, :3])[0]; Xc = X[sel] @ R.T + ps[k, 3:]
        z = np.maximum(Xc[:, 2], 1e-3); out[sel, 0] = f * Xc[:, 0] / z + W / 2 - obs[sel, 2]; out[sel, 1] = f * Xc[:, 1] / z + H / 2 - obs[sel, 3]
    # gentle smoothness on the camera path (CG cameras are smooth); weight small
    sm = 0.5 * np.diff(ps, n=2, axis=0).ravel() * np.r_[[20] * 3, [20] * 3][None].repeat(max(nF - 2, 0), 0).ravel() if nF > 2 else np.zeros(0)
    return np.r_[out.ravel(), sm]


def sparsity(obs):
    nres = len(obs) * 2 + max(nF - 2, 0) * 6; A = lil_matrix((nres, (nF - 1) * 6 + nL * 2), dtype=int)
    for r, (k, j, _, _) in enumerate(obs):
        k, j = int(k), int(j)
        if k > 0:
            A[2 * r:2 * r + 2, (k - 1) * 6:(k - 1) * 6 + 6] = 1
        A[2 * r:2 * r + 2, (nF - 1) * 6 + j * 2:(nF - 1) * 6 + j * 2 + 2] = 1
    base = len(obs) * 2
    for k in range(max(nF - 2, 0)):
        for kk in (k, k + 1, k + 2):
            if kk > 0:
                A[base + 6 * k:base + 6 * k + 6, (kk - 1) * 6:(kk - 1) * 6 + 6] = 1
    return A


x = np.r_[poses[1:].ravel(), XY.ravel()]
for rnd in range(3):
    r = least_squares(residuals, x, args=(obs,), jac_sparsity=sparsity(obs), loss='soft_l1', f_scale=1.5, x_scale='jac', max_nfev=40, method='trf', verbose=0)
    x = r.x; e = np.hypot(*residuals(x, obs)[:len(obs) * 2].reshape(-1, 2).T)
    print(f'round {rnd}: reprojection median {np.median(e):.2f} px, p90 {np.percentile(e, 90):.2f} px, obs {len(obs)}', flush=True)
    obs = obs[e < max(3.0, np.percentile(e, 85))]
ps = np.vstack([p0, x[:(nF - 1) * 6].reshape(nF - 1, 6)])
out = []
for k, fr in enumerate(frames):
    loc, rot = to_blender(ps[k]); n_obs = int((obs[:, 0] == k).sum()); out.append({'f': fr, 'loc': loc, 'rot': rot, 'points': n_obs, 'ok': n_obs >= 8})
json.dump({'f_px': f, 'frames': out, 'reproj_median_px': float(np.median(e))}, open(outp, 'w'), indent=1)
print('weak frames (<8 obs):', [o['f'] for o in out if not o['ok']][:20])
