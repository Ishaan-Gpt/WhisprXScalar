"""Font identification from a text crop, by rendering candidates and comparing masks (deterministic; no model download).
The text STRING comes from you / an LLM / OCR (the one thing a vision model reads best). The face, size and tracking are measured.
  detect : fonts.py detect <frame.png> [--min-h 8 --max-h 70]            -> candidate text boxes (light text on any ground)
  match  : fonts.py match <frame.png> --bbox x y w h --text "into the baton" [--fonts-dir DIR ...] [--top 5]
Candidates: every .ttf/.otf under the dirs (default: C:/Windows/Fonts and the Moovi repo's packages/engine/assets/fonts).
For far more faces point --fonts-dir at a clone of github.com/google/fonts (OFL, ~3000 families).
Confidence = IoU of the best face and its margin over the runner-up; below 0.55 IoU it says 'low'."""
import argparse, glob, os, sys, numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont
from vrlib import *

DEFAULT_DIRS = ['C:/Windows/Fonts'] + [d for d in os.environ.get('VR_FONT_DIRS', '').split(os.pathsep) if d]  # add google/fonts clone etc. with --fonts-dir or VR_FONT_DIRS


def detect(rgb, min_h=8, max_h=70):
    g = gray(rgb)
    out = []
    for name, m in (('light', (g > 215)), ('dark', (g < 40))):
        m = cv2.morphologyEx(m.astype(np.uint8) * 255, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (13, 3)))
        n, lab, st, _ = cv2.connectedComponentsWithStats(m)
        for i in range(1, n):
            x, y, w, h, a = st[i]
            if min_h <= h <= max_h and w / h >= 2.2 and a / (w * h) > 0.35:
                out.append({'bbox': [int(x), int(y), int(w), int(h)], 'ink': name})
    return sorted(out, key=lambda b: b['bbox'][1])


def target_mask(rgb, bbox):
    """Ink mask of the text: pixels near the ink colour (brightest/darkest 8 percent of the box), and past halfway to the ground."""
    x, y, w, h = bbox
    crop = rgb[max(0, y - 3):y + h + 3, max(0, x - 3):x + w + 3]
    lab = img_lab(crop)
    L = lab[..., 0]
    ring = np.ones(L.shape, bool); ring[3:-3, 3:-3] = False
    bgL = float(np.median(L[ring]))
    hi = L >= np.percentile(L, 92)
    fg = lab[hi].mean(0)
    dark = (L < 0.35).astype(np.uint8)
    if abs(fg[0] - bgL) < 0.15 and dark.mean() > 0.05:
        # outlined light text on a light ground: the ink is what the dark outline ENCLOSES (unreachable from the border)
        wall = cv2.dilate((L < 0.6).astype(np.uint8), np.ones((3, 3), np.uint8))  # close anti-aliasing gaps in the outline
        free = (1 - wall).copy(); ff = np.zeros((free.shape[0] + 2, free.shape[1] + 2), np.uint8)
        reach = free.copy()
        for y0 in range(free.shape[0]):
            for x0 in (0, free.shape[1] - 1):
                if reach[y0, x0] == 1:
                    cv2.floodFill(reach, ff, (x0, y0), 2)
        for x0 in range(free.shape[1]):
            for y0 in (0, free.shape[0] - 1):
                if reach[y0, x0] == 1:
                    cv2.floodFill(reach, ff, (x0, y0), 2)
        inner = cv2.dilate((reach == 1).astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
        m = inner & (L > bgL - 0.02) & (L >= 0.6)
        fg = lab[m].mean(0) if m.any() else fg
    else:
        if abs(fg[0] - bgL) < 0.08:  # light ink on light ground without an outline: try the dark end instead
            fg = lab[L <= np.percentile(L, 8)].mean(0)
        m = (np.linalg.norm(lab - fg, axis=-1) < 0.12) & (np.abs(L - fg[0]) < abs(fg[0] - bgL) * 0.5)
    m = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    n, cl, st, _ = cv2.connectedComponentsWithStats(m)
    keep = np.zeros(m.shape, bool)
    for i in range(1, n):
        if st[i, cv2.CC_STAT_AREA] >= 10 and st[i, cv2.CC_STAT_HEIGHT] >= 3:
            keep |= cl == i
    ys, xs = np.nonzero(keep)
    if len(xs) == 0:
        return None, None
    return keep[ys.min():ys.max() + 1, xs.min():xs.max() + 1], hexof(oklab2rgb(fg))


def render_mask(path, text, size, tracking):
    try:
        return _render_mask(path, text, size, tracking)
    except Exception:  # symbol/broken fonts
        return None


def _render_mask(path, text, size, tracking):
    f = ImageFont.truetype(path, size)
    adv = [f.getlength(c) + tracking for c in text]
    W, H = int(sum(adv)) + size * 2, size * 3
    im = Image.new('L', (W, H), 0)
    d = ImageDraw.Draw(im)
    x = size // 2
    for c, a in zip(text, adv):
        d.text((x, size), c, font=f, fill=255, anchor='ls')
        x += a
    m = np.asarray(im) > 128
    ys, xs = np.nonzero(m)
    if len(xs) == 0:
        return None
    return m[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def iou(a, b):
    h, w = max(a.shape[0], b.shape[0]), max(a.shape[1], b.shape[1])
    A = np.zeros((h, w), bool); B = np.zeros((h, w), bool)
    A[:a.shape[0], :a.shape[1]] = a; B[:b.shape[0], :b.shape[1]] = b
    return float((A & B).sum() / max((A | B).sum(), 1))


def score_font(path, text, tm):
    th, tw = tm.shape
    best = None
    for size in range(max(6, int(th * 0.8)), int(th * 1.6) + 2):
        m0 = render_mask(path, text, size, 0)
        if m0 is None:
            return None
        if abs(m0.shape[0] - th) > 2:
            continue
        tr = (tw - m0.shape[1]) / max(len(text) - 1, 1)  # tracking that makes the widths equal
        if abs(tr) > size * 0.35:
            continue
        m = render_mask(path, text, size, tr)
        if m is None:
            continue
        s = iou(m, tm)
        if best is None or s > best['iou']:
            best = {'iou': round(s, 4), 'size_px': size, 'tracking_px': round(tr, 2)}
    return best


def match(rgb, bbox, text, dirs, top=5):
    tm, fg = target_mask(rgb, bbox)
    if tm is None:
        return {'error': 'no text pixels found in bbox'}
    files = sorted({p for d in dirs for e in ('ttf', 'otf', 'TTF', 'OTF') for p in glob.glob(os.path.join(d, '**', f'*.{e}'), recursive=True)})
    res = []
    for p in files:
        s = score_font(p, text, tm)
        if s:
            s.update({'file': p.replace('\\', '/'), 'name': os.path.basename(p)})
            res.append(s)
    res.sort(key=lambda r: -r['iou'])
    res = res[:top]
    conf = 'none'
    if res:
        margin = res[0]['iou'] - (res[1]['iou'] if len(res) > 1 else 0)
        conf = 'low' if res[0]['iou'] < 0.55 else ('high' if res[0]['iou'] >= 0.72 and margin >= 0.03 else 'medium')
    return {'text': text, 'bbox': bbox, 'fill': fg, 'candidates_tested': len(files), 'top': res, 'confidence': conf,
            'note': 'IoU is measured on the text mask; many near-identical grotesques tie, so confidence also needs the margin. Verify by overlay.'}


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=['detect', 'match']); ap.add_argument('frame')
    ap.add_argument('--bbox', nargs=4, type=int); ap.add_argument('--text'); ap.add_argument('--fonts-dir', nargs='*', default=DEFAULT_DIRS)
    ap.add_argument('--top', type=int, default=5); ap.add_argument('--min-h', type=int, default=8); ap.add_argument('--max-h', type=int, default=70)
    a = ap.parse_args()
    rgb = read_rgb(a.frame)
    print(json.dumps(detect(rgb, a.min_h, a.max_h) if a.cmd == 'detect' else match(rgb, a.bbox, a.text, a.fonts_dir, a.top), indent=1))
