"""Photometric face fit on CPU (analysis by synthesis, Blanz-Vetter style), PyTorch only.
Rasterise the head (numpy z-buffer, triangle id per pixel, refreshed every few steps); shade each pixel DIFFERENTIABLY from the
current vertices (barycentrics -> interpolated normal -> 2nd-order spherical-harmonic light x smooth per-vertex albedo); fit
per-vertex offsets along the normal + SH light + albedo to the reference face pixels, with landmark alignment, Laplacian
smoothness and a strongly smoothed albedo (shape must explain the shading). Output: offsets for MPFB vertex ids -> a shape key.
usage: photofit.py <headmesh.npz> <ref.png> <ref_lm.json> <fit.json> <out.npz> [--frame 1] [--iters 300]"""
import json, math, sys, numpy as np, cv2, torch
from vrlib import read_rgb, srgb2lin

meshp, refp, lmp, fitp, outp = sys.argv[1:6]
fi = int(sys.argv[sys.argv.index('--frame') + 1]) if '--frame' in sys.argv else 1
iters = int(sys.argv[sys.argv.index('--iters') + 1]) if '--iters' in sys.argv else 300
M = np.load(meshp); V = M['V'].astype(np.float64); tris = M['tris']; body = set(M['body'].tolist()); Mc = M['cam_world']; f = float(M['f_px']); W, H = [int(x) for x in M['res']]
ref = read_rgb(refp).astype(np.float64) / 255; L = np.array(json.load(open(lmp))[fi]['faces'][0]['kp'])[:, :2]
corr = np.array(json.load(open(fitp))['corr'])  # indices into the basis head subset -> need full ids
# head region: body vertices in the top 0.3 m
ztop = V[list(body), 2].max(); head = np.array([i for i in body if V[i, 2] > ztop - 0.30])
hset = set(head.tolist()); T = np.array([t for t in tris if t[0] in hset and t[1] in hset and t[2] in hset])
gid = {v: k for k, v in enumerate(head)}; Tl = np.vectorize(gid.get)(T)
Vh = V[head]
inv = np.linalg.inv(Mc)
def proj_np(X):
    Xc = X @ inv[:3, :3].T + inv[:3, 3]; z = -Xc[:, 2]; return np.stack([W / 2 + f * Xc[:, 0] / z, H / 2 - f * Xc[:, 1] / z], 1), z
# landmark correspondence in full-mesh ids: nearest head vertex to each basis-corr vertex position projected (recompute by projection)
uv0, z0 = proj_np(Vh)
lm_ids = []
for (u, v) in L:
    d = np.hypot(uv0[:, 0] - u, uv0[:, 1] - v); near = np.argsort(d)[:12]; zz = z0[near]; lm_ids.append(int(near[np.argmin(zz + 0.002 * d[near])]))
lm_ids = np.array(lm_ids)
# face mask from the reference landmarks (oval), minus eyes and inner mouth
OVAL = [10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365, 379, 378, 400, 377, 152, 148, 176, 149, 150, 136, 172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109]
EYE_L = [33, 7, 163, 144, 145, 153, 154, 155, 133, 173, 157, 158, 159, 160, 161, 246]; EYE_R = [263, 249, 390, 373, 374, 380, 381, 382, 362, 398, 384, 385, 386, 387, 388, 466]
MOUTH_IN = [78, 95, 88, 178, 87, 14, 317, 402, 318, 324, 308, 415, 310, 311, 312, 13, 82, 81, 80, 191]
BROW_L = [70, 63, 105, 66, 107, 55, 65, 52, 53, 46]; BROW_R = [300, 293, 334, 296, 336, 285, 295, 282, 283, 276]
mask = np.zeros((H, W), np.uint8); cv2.fillPoly(mask, [np.round(L[OVAL]).astype(np.int32)], 1)
for part in (EYE_L, EYE_R, MOUTH_IN, BROW_L, BROW_R):
    cv2.fillPoly(mask, [cv2.convexHull(np.round(L[part]).astype(np.int32))], 0)
mask = cv2.erode(mask, np.ones((3, 3), np.uint8)).astype(bool)
ys, xs = np.nonzero(mask); x0c, x1c, y0c, y1c = xs.min() - 4, xs.max() + 5, ys.min() - 4, ys.max() + 5


def raster(X):
    uv, z = proj_np(X); tid = -np.ones((H, W), np.int64); zb = np.full((H, W), np.inf)
    for k, (a, b, c) in enumerate(Tl):
        pa, pb, pc = uv[a], uv[b], uv[c]
        mn = np.floor(np.minimum(np.minimum(pa, pb), pc)).astype(int); mx = np.ceil(np.maximum(np.maximum(pa, pb), pc)).astype(int)
        mn = np.maximum(mn, [x0c, y0c]); mx = np.minimum(mx, [x1c, y1c])
        if mx[0] < mn[0] or mx[1] < mn[1]: continue
        gx, gy = np.meshgrid(np.arange(mn[0], mx[0] + 1) + 0.5, np.arange(mn[1], mx[1] + 1) + 0.5)
        den = (pb[1] - pc[1]) * (pa[0] - pc[0]) + (pc[0] - pb[0]) * (pa[1] - pc[1])
        if abs(den) < 1e-9: continue
        w1 = ((pb[1] - pc[1]) * (gx - pc[0]) + (pc[0] - pb[0]) * (gy - pc[1])) / den; w2 = ((pc[1] - pa[1]) * (gx - pc[0]) + (pa[0] - pc[0]) * (gy - pc[1])) / den; w3 = 1 - w1 - w2
        ins = (w1 >= 0) & (w2 >= 0) & (w3 >= 0)
        if not ins.any(): continue
        zz = w1 * z[a] + w2 * z[b] + w3 * z[c]
        yy_, xx_ = (gy - 0.5).astype(int), (gx - 0.5).astype(int)
        sel = ins & (zz < zb[yy_, xx_])
        zb[yy_[sel], xx_[sel]] = zz[sel]; tid[yy_[sel], xx_[sel]] = k
    return tid


# neighbours for the Laplacian
nV = len(Vh); nb = [set() for _ in range(nV)]
for a, b, c in Tl:
    nb[a] |= {b, c}; nb[b] |= {a, c}; nb[c] |= {a, b}
rows = np.repeat(np.arange(nV), [len(s) for s in nb]); cols = np.concatenate([list(s) for s in nb]); deg = np.array([len(s) for s in nb], float)
Lap = torch.sparse_coo_tensor(np.vstack([rows, cols]), torch.tensor(1.0 / deg[rows]), (nV, nV)).to(torch.float64)
tV = torch.tensor(Vh, dtype=torch.float64); tT = torch.tensor(Tl); tinv = torch.tensor(np.asarray(inv, np.float64), dtype=torch.float64)
refL = torch.tensor(srgb2lin(ref)); tmask = torch.tensor(mask)
Lt = torch.tensor(L)


def vnormals(X):
    a, b, c = X[tT[:, 0]], X[tT[:, 1]], X[tT[:, 2]]; fn = torch.cross(b - a, c - a, dim=1)
    n = torch.zeros_like(X).index_add_(0, tT[:, 0], fn).index_add_(0, tT[:, 1], fn).index_add_(0, tT[:, 2], fn)
    return n / (n.norm(dim=1, keepdim=True) + 1e-12)


def proj(X):
    Xc = X @ tinv[:3, :3].T + tinv[:3, 3]; z = -Xc[:, 2]; return torch.stack([W / 2 + f * Xc[:, 0] / z, H / 2 - f * Xc[:, 1] / z], 1)


def sh_basis(n):
    x, y, z = n[:, 0], n[:, 1], n[:, 2]
    return torch.stack([torch.full_like(x, 0.282095), 0.488603 * y, 0.488603 * z, 0.488603 * x, 1.092548 * x * y, 1.092548 * y * z,
                        0.315392 * (3 * z * z - 1), 1.092548 * x * z, 0.546274 * (x * x - y * y)], 1)


n0 = vnormals(tV).detach()
off = torch.zeros(nV, dtype=torch.float64, requires_grad=True)
skin = refL[torch.tensor(mask)].mean(0)
alb = (skin.repeat(nV, 1) * 1.0).clone().requires_grad_(True)
sh = torch.zeros(9, 3, dtype=torch.float64); sh[0] = 1.0 / 0.282095 * 0.9; sh = sh.requires_grad_(True)
opt = torch.optim.Adam([{'params': [off], 'lr': 4e-4}, {'params': [alb], 'lr': 3e-3}, {'params': [sh], 'lr': 2e-2}])
tid = None; hist = []
for it in range(iters + 1):
    X = tV + off[:, None] * n0
    if it % 15 == 0:
        tid = raster(X.detach().numpy()); pix = np.nonzero((tid >= 0) & mask)
        py_, px_ = torch.tensor(pix[0]), torch.tensor(pix[1]); tsel = torch.tensor(tid[pix])
    uv = proj(X); a, b, c = tT[tsel, 0], tT[tsel, 1], tT[tsel, 2]
    pa, pb, pc = uv[a], uv[b], uv[c]; gx = px_.double() + 0.5; gy = py_.double() + 0.5
    den = (pb[:, 1] - pc[:, 1]) * (pa[:, 0] - pc[:, 0]) + (pc[:, 0] - pb[:, 0]) * (pa[:, 1] - pc[:, 1])
    w1 = ((pb[:, 1] - pc[:, 1]) * (gx - pc[:, 0]) + (pc[:, 0] - pb[:, 0]) * (gy - pc[:, 1])) / den
    w2 = ((pc[:, 1] - pa[:, 1]) * (gx - pc[:, 0]) + (pa[:, 0] - pc[:, 0]) * (gy - pc[:, 1])) / den; w3 = 1 - w1 - w2
    N = vnormals(X); n_ = w1[:, None] * N[a] + w2[:, None] * N[b] + w3[:, None] * N[c]; n_ = n_ / (n_.norm(dim=1, keepdim=True) + 1e-12)
    al = w1[:, None] * alb[a] + w2[:, None] * alb[b] + w3[:, None] * alb[c]
    col = al * (sh_basis(n_) @ sh).clamp(min=0)
    target = refL[py_, px_]
    photo = (col - target).abs().mean()
    lmk = ((uv[torch.tensor(lm_ids)] - Lt).norm(dim=1)).mean() / 100
    lap_off = (torch.sparse.mm(Lap, off[:, None])[:, 0] - off).pow(2).mean() * 4e5
    reg_off = off.pow(2).mean() * 2e3
    lap_alb = (torch.sparse.mm(Lap, alb) - alb).pow(2).mean() * 3e3
    loss = photo + lmk + lap_off + reg_off + lap_alb
    opt.zero_grad(); loss.backward(); opt.step()
    with torch.no_grad():
        off.clamp_(-0.012, 0.012); alb.clamp_(0.0, 1.0)
    if it % 25 == 0:
        hist.append((it, float(photo), float(lmk * 100), float(off.abs().max())))
        print(f'it {it}: photo L1 {float(photo):.4f}  landmark {float(lmk) * 100:.2f} px  max offset {float(off.abs().max()) * 1000:.1f} mm', flush=True)
np.savez_compressed(outp, ids=head, offsets=(off.detach().numpy()[:, None] * n0.numpy()), sh=sh.detach().numpy(), albedo=alb.detach().numpy(), hist=np.array(hist))
print('saved', outp)
