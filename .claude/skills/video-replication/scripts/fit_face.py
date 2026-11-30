"""Fit an MPFB head to a reference face from landmarks (no renders in the loop).
1. correspondence: MediaPipe landmarks on a frontal render of the head -> the front-most head vertex under each landmark
2. fit: shared identity (MPFB face target weights in [0,1], ridge-regularised) + per-frame camera pose + shared focal, to the
   reference frames' landmarks (robust loss; mouth down-weighted so a smile is not baked into identity)
usage: fit_face.py <basis_dir> <head_lm.json> <ref_lm.json> <out.json> [--lam 0.02]"""
import json, math, sys, numpy as np, cv2
from scipy.optimize import least_squares

bd, head_lm, ref_lm, outp = sys.argv[1:5]; lam = float(sys.argv[sys.argv.index('--lam') + 1]) if '--lam' in sys.argv else 0.02
B = np.load(bd + '/basis.npz', allow_pickle=True); V0 = B['V0'].astype(float); D = B['deltas'].astype(float); names = list(B['names'])
Mc = B['cam_world']; f0 = float(B['f_px']); W, H = [int(x) for x in B['res']]
# project head verts into the frontal render (Blender camera looks -Z)
inv = np.linalg.inv(Mc); Xc = (V0 @ inv[:3, :3].T) + inv[:3, 3]; z = -Xc[:, 2]
uv = np.stack([W / 2 + f0 * Xc[:, 0] / z, H / 2 - f0 * Xc[:, 1] / z], 1)
L = np.array(json.load(open(head_lm))[0]['faces'][0]['kp'])[:, :2]
corr = []
for (u, v) in L:
    d = np.hypot(uv[:, 0] - u, uv[:, 1] - v); near = np.nonzero(d < 2.5)[0]
    if len(near) == 0:
        near = np.argsort(d)[:5]
    zmin = z[near].min(); front = near[z[near] < zmin + 0.01]  # front-most surface only
    corr.append(int(front[np.argmin(d[front])]))
corr = np.array(corr); print('correspondence: median pixel gap', round(float(np.median(np.hypot(*(uv[corr] - L).T))), 2), 'px')
R = json.load(open(ref_lm)); refs = [np.array(r['faces'][0]['kp'])[:, :2] for r in R if r['faces']]; RW, RH = R[0]['size']
nF = len(refs); nT = len(names)
EXPR = np.array([i for i, n in enumerate(names) if str(n) in set(B['expr_names'].tolist())]) if 'expr_names' in B.files else np.array([], int)
IDN = np.array([i for i in range(nT) if i not in set(EXPR.tolist())]); nI, nE = len(IDN), len(EXPR)
LIPS = set(list(range(0, 18)) + [37, 39, 40, 61, 78, 80, 81, 82, 84, 87, 88, 91, 95, 146, 178, 181, 185, 191, 267, 269, 270, 291, 308, 310, 311, 312, 314, 317, 318, 321, 324, 375, 402, 405, 409, 415])
wts = np.array([0.35 if i in LIPS else 1.0 for i in range(len(corr))])
Vc = V0[corr]; Dc = D[:, corr, :]


def unpack(x):
    wi = x[:nI]; f = math.exp(x[nI]) * f0; poses = x[nI + 1:nI + 1 + nF * 6].reshape(nF, 6); we = x[nI + 1 + nF * 6:].reshape(nF, nE)
    return wi, f, poses, we


def project(X, pose, f):
    Rm = cv2.Rodrigues(pose[:3])[0]; Y = X @ Rm.T + pose[3:]
    return np.stack([RW / 2 + f * Y[:, 0] / Y[:, 2], RH / 2 + f * Y[:, 1] / Y[:, 2]], 1)


DI = Dc[IDN]; DE = Dc[EXPR] if nE else None
def res(x):
    wi, f, poses, we = unpack(x); X = Vc + np.tensordot(wi, DI, axes=1)
    r = []
    for k in range(nF):
        Xk = X + (np.tensordot(we[k], DE, axes=1) if nE else 0)
        r.append(((project(Xk, poses[k], f) - refs[k]) * wts[:, None]).ravel())
    return np.r_[np.concatenate(r), math.sqrt(lam) * 40 * wi, math.sqrt(lam) * 20 * we.ravel()]


# init each frame's pose by PnP on the base shape (OpenCV camera: x right, y down, z forward)
K = lambda f: np.array([[f, 0, RW / 2], [0, f, RH / 2], [0, 0, 1]])
fi = f0 * RH / H * 1.0
x0 = np.zeros(nI + 1 + nF * 6 + nF * nE); x0[nI] = math.log(fi / f0)
for k in range(nF):
    Vq = np.ascontiguousarray(Vc, np.float64); Rq = np.ascontiguousarray(refs[k], np.float64)
    ok, rv, tv = cv2.solvePnP(Vq, Rq, K(fi), None, flags=cv2.SOLVEPNP_EPNP)
    ok, rv, tv = cv2.solvePnP(Vq, Rq, K(fi), None, rv, tv, True, flags=cv2.SOLVEPNP_ITERATIVE)
    x0[nI + 1 + 6 * k:nI + 7 + 6 * k] = np.r_[rv.ravel(), tv.ravel()]
e0 = np.hypot(*res(x0)[:nF * len(corr) * 2].reshape(-1, 2).T)
print('identity targets', nI, 'expression units', nE, flush=True)
lo = np.r_[np.zeros(nI), -3, np.full(nF * 6, -np.inf), np.zeros(nF * nE)]; hi = np.r_[np.ones(nI), 3, np.full(nF * 6, np.inf), np.ones(nF * nE)]
x0 = np.clip(x0, lo + 1e-9, hi - 1e-9)
r = least_squares(res, x0, bounds=(lo, hi), loss='soft_l1', f_scale=1.5, x_scale='jac', max_nfev=300)
wi, f, poses, we = unpack(r.x); w = np.zeros(nT); w[IDN] = wi; e1 = np.hypot(*res(r.x)[:nF * len(corr) * 2].reshape(-1, 2).T)
face_w = float(np.ptp(refs[0][:, 0]))
print(f'landmark error: base {np.median(e0):.2f} px -> fitted {np.median(e1):.2f} px (p90 {np.percentile(e1, 90):.2f}); face width {face_w:.0f} px; focal {f:.0f} px')
top = sorted(zip(names, w), key=lambda t: -t[1])[:15]; print('top targets:', [(n, round(v, 2)) for n, v in top])
FLIP = np.diag([1, -1, -1]); cams = []
for k in range(nF):
    Rcw = cv2.Rodrigues(poses[k, :3])[0]; C = -Rcw.T @ poses[k, 3:]; Rb = Rcw.T @ FLIP; sy = math.hypot(Rb[0, 0], Rb[1, 0])
    cams.append({'loc': C.tolist(), 'rot': [math.atan2(Rb[2, 1], Rb[2, 2]), math.atan2(-Rb[2, 0], sy), math.atan2(Rb[1, 0], Rb[0, 0])], 'lens': f / RH * 24})
json.dump({'expressions': [{str(names[EXPR[j]]): round(float(we[k, j]), 4) for j in range(nE) if we[k, j] > 0.01} for k in range(nF)], 'targets': {n: round(float(v), 4) for n, v in zip(names, w) if v > 0.01}, 'cams': cams, 'f_px': f, 'err_px': float(np.median(e1)),
           'err_base_px': float(np.median(e0)), 'corr': corr.tolist(), 'res': [RW, RH]}, open(outp, 'w'), indent=1)
