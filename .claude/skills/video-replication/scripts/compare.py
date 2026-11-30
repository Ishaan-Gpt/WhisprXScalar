"""Numeric verification: reference frame vs rebuilt frame. SSIM (gray, gaussian), PSNR, OKLab colour delta (x100, so 1 is about a
just-noticeable difference), per-component scores, and a diff image. LPIPS is added when `lpips` is installed (optional).
usage: compare.py <ref.png> <out.png> [--spec spec.json] [--diff diff.png]"""
import argparse, numpy as np, cv2
from vrlib import *

# starting gates (not taste; tune them per project). A component passes when both hold.
GATE = {'ssim': 0.90, 'dE_mean': 2.0, 'frame_ssim': 0.90, 'frame_dE_mean': 2.5, 'frame_dE_p95': 6.0}


def delta_e(ref, out):
    return np.linalg.norm(img_lab(ref) - img_lab(out), axis=-1) * 100


def lpips_score(ref, out):
    try:
        import lpips, torch
    except Exception:
        return None
    net = lpips.LPIPS(net='alex', verbose=False)
    t = lambda x: torch.from_numpy(x).permute(2, 0, 1)[None].float() / 127.5 - 1
    return float(net(t(ref), t(out)))


def compare(ref, out, comp_masks=None):
    sm = ssim_map(gray(ref), gray(out))
    de = delta_e(ref, out)
    mse = float(((ref.astype(float) - out.astype(float)) ** 2).mean())
    res = {'ssim': round(float(sm.mean()), 4), 'psnr_db': round(10 * np.log10(255 ** 2 / max(mse, 1e-9)), 2),
           'dE_mean': round(float(de.mean()), 3), 'dE_p95': round(float(np.percentile(de, 95)), 3), 'dE_max': round(float(de.max()), 2),
           'lpips': lpips_score(ref, out)}
    res['pass'] = bool(res['ssim'] >= GATE['frame_ssim'] and res['dE_mean'] <= GATE['frame_dE_mean'] and res['dE_p95'] <= GATE['frame_dE_p95'])
    if comp_masks is not None:
        per = {}
        for cid, m in comp_masks.items():
            s, d = float(sm[m].mean()), float(de[m].mean())
            per[cid] = {'ssim': round(s, 4), 'dE_mean': round(d, 3), 'pass': bool(s >= GATE['ssim'] and d <= GATE['dE_mean'])}
        res['components'] = per
        res['components_failing'] = [c for c, v in per.items() if not v['pass']]
    return res, sm, de


def foreground(ref, out, ground_rgb, thr=8.0):
    """scores on the pixels that are not plain ground in EITHER frame (a flat background flatters full-frame SSIM)"""
    g = rgb2oklab(np.asarray(ground_rgb, float) / 255)
    m = (np.linalg.norm(img_lab(ref) - g, axis=-1) * 100 > thr) | (np.linalg.norm(img_lab(out) - g, axis=-1) * 100 > thr)
    sm = ssim_map(gray(ref), gray(out)); de = delta_e(ref, out)
    return {'fg_frac': round(float(m.mean()), 4), 'fg_ssim': round(float(sm[m].mean()), 4) if m.any() else None,
            'fg_dE_mean': round(float(de[m].mean()), 3) if m.any() else None}


def diff_image(ref, out, de):
    heat = cv2.applyColorMap(np.clip(de / 10 * 255, 0, 255).astype(np.uint8), cv2.COLORMAP_INFERNO)
    heat = cv2.cvtColor(heat, cv2.COLOR_BGR2RGB)
    return np.concatenate([ref, out, heat], 1)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('ref'); ap.add_argument('out'); ap.add_argument('--spec'); ap.add_argument('--diff')
    a = ap.parse_args()
    ref, out = read_rgb(a.ref), read_rgb(a.out)
    r, sm, de = compare(ref, out)
    print(json.dumps(r, indent=1))
    if a.diff:
        write_rgb(a.diff, diff_image(ref, out, de))
