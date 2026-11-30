"""Deterministic component finder (no GPU, no LLM): spatial k-means in OKLab -> connected regions -> exact geometry per region.
SAM 2 / MobileSAM masks can replace the k-means regions (see references/tools.md); the rest of the pipeline only needs masks.
usage: segment.py <frame.png> <out.json> [--k 22] [--min-area 0.0025] [--eps 1.2]"""
import argparse, numpy as np, cv2
from scipy import ndimage as ndi
from sklearn.cluster import MiniBatchKMeans
from vrlib import *
import palette as P


def plane_fit(lab, mask):
    """OKLab colour of a region as c(x,y) = c0 + gx*(x-cx) + gy*(y-cy). Returns the model and the residual."""
    ys, xs = np.nonzero(mask)
    cx, cy = xs.mean(), ys.mean()
    A = np.stack([np.ones(len(xs)), xs - cx, ys - cy], 1)
    coef, *_ = np.linalg.lstsq(A, lab[mask], rcond=None)
    return {'c0': coef[0], 'gx': coef[1], 'gy': coef[2], 'cx': float(cx), 'cy': float(cy)}, lab[mask] - A @ coef


def describe(rgb8, lab, mask, cid, eps, W, H):
    ys, xs = np.nonzero(mask)
    area = int(mask.sum())
    cnts, hier = cv2.findContours(mask.astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    outer, holes = [], []
    for i, c in enumerate(cnts):
        if cv2.contourArea(c) < 6 and len(c) < 8:
            continue
        poly = cv2.approxPolyDP(c, eps, True).reshape(-1, 2).tolist()
        (holes if hier[0][i][3] >= 0 else outer).append(poly)
    big = max(cnts, key=cv2.contourArea)
    rect = cv2.minAreaRect(big)
    pl, res = plane_fit(lab, mask)
    gx, gy = float(pl['gx'][0]), float(pl['gy'][0])
    gm = float(np.hypot(gx, gy))
    # light direction = direction of increasing lightness (image coords, deg: 0 right, 90 down); None if the region is flat
    ang = float(np.degrees(np.arctan2(gy, gx)) % 360) if gm > 1e-5 else None
    edge = mask & ~cv2.erode(mask.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
    Lg = cv2.Laplacian(cv2.GaussianBlur(lab[..., 0].astype(np.float32), (3, 3), 0), cv2.CV_32F)
    hf = float(np.abs(cv2.Laplacian(gray(rgb8).astype(np.float32), cv2.CV_32F))[mask].mean())
    return {
        'id': cid, 'area_px': area, 'area_frac': round(area / (W * H), 4),
        'touches_border': {'top': bool(mask[0].any()), 'bottom': bool(mask[-1].any()), 'left': bool(mask[:, 0].any()), 'right': bool(mask[:, -1].any())},
        'bbox': [int(xs.min()), int(ys.min()), int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1)],
        'centroid': [round(float(xs.mean()), 1), round(float(ys.mean()), 1)],
        'rotated_rect': {'center': [round(rect[0][0], 1), round(rect[0][1], 1)], 'size': [round(rect[1][0], 1), round(rect[1][1], 1)], 'angle_deg': round(rect[2], 1)},
        'outline': {'outer': outer, 'holes': holes, 'epsilon_px': eps},
        'fill': {'model': 'oklab-plane', 'c0': pl['c0'], 'gx': pl['gx'], 'gy': pl['gy'], 'cx': pl['cx'], 'cy': pl['cy']},
        'palette': P.palette(rgb8, mask, 3), 'mean_hex': hexof(oklab2rgb(lab[mask].mean(0))),
        'lighting': {'light_dir_deg': None if ang is None else round(ang, 1), 'L_gradient_per_px': round(gm, 6),
                     'L_change_across_bbox': round(gm * max(np.ptp(xs), np.ptp(ys)), 4),
                     'edge_softness_laplacian_p90': round(float(np.percentile(np.abs(Lg[edge]), 90)), 5) if edge.any() else None},
        'texture': {'residual_std_L': round(float(res[:, 0].std()), 4), 'high_freq_energy': round(hf, 3)},
        'kind': 'unknown'}  # 'kind' (character3d/char2d/background/prop/text/logo/ui/graphic) is the one thing an LLM or you names


def segment(rgb8, k=22, min_area=0.0025, eps=1.2, spatial=0.35):
    H, W = rgb8.shape[:2]
    lab = img_lab(rgb8)
    yy, xx = np.mgrid[0:H, 0:W]
    sc = spatial / max(H, W)
    feat = np.concatenate([lab * np.array([1.4, 1, 1]), xx[..., None] * sc, yy[..., None] * sc], -1).reshape(-1, 5)
    labels = MiniBatchKMeans(k, n_init=3, random_state=0, batch_size=4096).fit_predict(feat).reshape(H, W)
    comp = np.zeros((H, W), np.int32)
    n = 0
    for c in range(k):
        cc, m = ndi.label(labels == c)
        for j in range(1, m + 1):
            n += 1
            comp[cc == j] = n
    areas = np.bincount(comp.ravel(), minlength=n + 1)
    small = areas < min_area * W * H
    small[0] = False
    comp[small[comp]] = 0
    if (comp == 0).any():  # tiny regions take the nearest big region
        idx = ndi.distance_transform_edt(comp == 0, return_distances=False, return_indices=True)
        comp = comp[idx[0], idx[1]]
    ids = [i for i in np.unique(comp) if i > 0]
    ids.sort(key=lambda i: -int((comp == i).sum()))
    lm = np.zeros_like(comp)
    for n, i in enumerate(ids):
        lm[comp == i] = n + 1  # label map value = component id + 1
    return [describe(rgb8, lab, lm == n + 1, n, eps, W, H) for n in range(len(ids))], lm


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('frame'); ap.add_argument('out')
    ap.add_argument('--k', type=int, default=22); ap.add_argument('--min-area', type=float, default=0.0025); ap.add_argument('--eps', type=float, default=1.2)
    a = ap.parse_args()
    rgb = read_rgb(a.frame)
    comps, _ = segment(rgb, a.k, a.min_area, a.eps)
    jdump({'size': [rgb.shape[1], rgb.shape[0]], 'components': comps}, a.out)
    print(len(comps), 'components')
