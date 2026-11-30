"""Measured grade LUT: fit a 3D LUT (.cube, 17^3) that maps a SOURCE render to the REFERENCE look.
The source is your builder's neutral render of the same frame (or the rebuilt PNG); a LUT needs a before and an after, so this
never guesses from the reference alone. Bins are averaged in OKLab, empty bins are filled from neighbours, the cube is smoothed.
  fit  : grade.py fit <source.png> <reference.png> <out.cube> [--n 17]   (prints residual dE before/after on the pair)
  apply: grade.py apply <in.png> <lut.cube> <out.png>
  selftest: grade.py selftest <frame.png>   (applies a known grade, fits, reports the recovery error)"""
import sys, numpy as np, cv2
from scipy import ndimage as ndi
from vrlib import *


def fit_lut(src, ref, n=17):
    s = src.reshape(-1, 3) / 255.0
    r = rgb2oklab(ref.reshape(-1, 3) / 255.0)
    idx = np.clip(np.round(s * (n - 1)).astype(int), 0, n - 1)
    flat = idx[:, 0] * n * n + idx[:, 1] * n + idx[:, 2]
    cnt = np.bincount(flat, minlength=n ** 3).astype(float)
    acc = np.stack([np.bincount(flat, weights=r[:, k], minlength=n ** 3) for k in range(3)], 1)
    grid = np.stack(np.meshgrid(*[np.linspace(0, 1, n)] * 3, indexing='ij'), -1).reshape(-1, 3)  # r,g,b order, b fastest
    ident = rgb2oklab(grid)
    lut = np.where(cnt[:, None] > 3, acc / np.maximum(cnt[:, None], 1), np.nan)
    # fill empty cells with identity + the average offset of nearby filled cells
    off = (lut - ident).reshape(n, n, n, 3)
    w = (~np.isnan(off[..., 0])).astype(float)
    o0 = np.nan_to_num(off)
    for sig in (1.5, 3.0, 6.0):
        num = np.stack([ndi.gaussian_filter(o0[..., k] * w, sig) for k in range(3)], -1)
        den = ndi.gaussian_filter(w, sig)[..., None]
        fill = num / np.maximum(den, 1e-6)
        miss = np.isnan(off[..., 0]) & (den[..., 0] > 1e-3)
        off[miss] = fill[miss]
        w = (~np.isnan(off[..., 0])).astype(float); o0 = np.nan_to_num(off)
    off = np.nan_to_num(off)
    off = np.stack([ndi.gaussian_filter(off[..., k], 0.7) for k in range(3)], -1)
    return np.clip(oklab2rgb(ident.reshape(n, n, n, 3) + off), 0, 1)  # (r,g,b,3)


def apply_lut(img, lut):
    n = lut.shape[0]
    x = img.astype(np.float64) / 255 * (n - 1)
    out = ndi.map_coordinates  # trilinear per channel
    res = np.stack([out(lut[..., k], [x[..., 0], x[..., 1], x[..., 2]], order=1) for k in range(3)], -1)
    return np.clip(np.round(res * 255), 0, 255).astype(np.uint8)


def write_cube(lut, path, title='video-replication measured grade'):
    n = lut.shape[0]
    with open(path, 'w') as f:
        f.write(f'TITLE "{title}"\nLUT_3D_SIZE {n}\nDOMAIN_MIN 0 0 0\nDOMAIN_MAX 1 1 1\n')
        for b in range(n):
            for g in range(n):
                for r in range(n):
                    f.write('%.6f %.6f %.6f\n' % tuple(lut[r, g, b]))  # .cube: red fastest


def read_cube(path):
    rows, n = [], 0
    for ln in open(path):
        if ln.startswith('LUT_3D_SIZE'):
            n = int(ln.split()[1])
        elif ln[:1] in '0123456789-.':
            rows.append([float(v) for v in ln.split()])
    a = np.array(rows).reshape(n, n, n, 3)  # [b][g][r]
    return a.transpose(2, 1, 0, 3)


def de(a, b):
    return float(np.linalg.norm(img_lab(a) - img_lab(b), axis=-1).mean() * 100)


if __name__ == '__main__':
    c = sys.argv[1]
    if c == 'fit':
        s, r = read_rgb(sys.argv[2]), read_rgb(sys.argv[3])
        lut = fit_lut(s, r); write_cube(lut, sys.argv[4])
        print({'dE_before': round(de(s, r), 3), 'dE_after_on_same_pair': round(de(apply_lut(s, lut), r), 3), 'cube': sys.argv[4]})
    elif c == 'apply':
        write_rgb(sys.argv[4], apply_lut(read_rgb(sys.argv[2]), read_cube(sys.argv[3])))
    elif c == 'selftest':
        ref = read_rgb(sys.argv[2])
        f = ref.astype(np.float64) / 255
        graded = np.clip(0.04 + 0.9 * f ** 0.85 * np.array([1.05, 1.0, 0.92]), 0, 1)  # a known warm, lifted-black grade
        graded = (graded * 255).astype(np.uint8)
        half = ref.shape[0] // 2  # fit on the top half, test on the bottom half it never saw
        lut = fit_lut(ref[:half], graded[:half])
        print({'dE_ungraded_vs_graded_unseen_half': round(de(ref[half:], graded[half:]), 3), 'dE_after_LUT_on_unseen_half': round(de(apply_lut(ref[half:], lut), graded[half:]), 3)})
