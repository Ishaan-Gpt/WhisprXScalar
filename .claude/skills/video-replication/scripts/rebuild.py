"""Render a frame spec (JSON) back to pixels using ONLY the spec: polygons + OKLab plane fills + text. This is the proof that
a spec is sufficient; a real builder (three.js / canvas / Remotion) reads the same spec.
usage: rebuild.py <spec.json> <out.png>"""
import sys, numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont
from vrlib import *


def fill_pixels(fill, x0, y0, w, h):
    xs = np.arange(x0, x0 + w)[None, :] - fill['cx']
    ys = np.arange(y0, y0 + h)[:, None] - fill['cy']
    c0, gx, gy = (np.asarray(fill[k], np.float64) for k in ('c0', 'gx', 'gy'))
    lab = c0[None, None, :] + xs[..., None] * gx + ys[..., None] * gy
    return np.clip(np.round(oklab2rgb(lab) * 255), 0, 255).astype(np.uint8)


def draw_text(img, t):
    pil = Image.fromarray(img)
    font = ImageFont.truetype(t['font']['file'], int(round(t['font']['size_px'])))
    fg = tuple(int(t['fill'][i:i + 2], 16) for i in (1, 3, 5))
    x, y = t['origin']  # top-left of the ink box; shift so the glyphs' INK (not the ascender line) lands there
    bb = font.getbbox(t['text'], anchor='la')
    x, y = x - bb[0], y - bb[1]
    layers = []
    sh = t.get('shadow')
    if sh:
        layers.append((sh['offset'], tuple(int(sh['hex'][i:i + 2], 16) for i in (1, 3, 5)), sh.get('blur', 0)))
    ol = t.get('outline')
    for off, col, blur in layers + [([0, 0], fg, 0)]:
        lay = Image.new('RGBA', pil.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(lay)
        cx = x + off[0]
        for ch in t['text']:
            kw = {'stroke_width': ol['width_px'], 'stroke_fill': tuple(int(ol['hex'][i:i + 2], 16) for i in (1, 3, 5)) + (255,)} if (ol and col == fg) else {}
            d.text((cx, y + off[1]), ch, font=font, fill=col + (255,), anchor='la', **kw)
            cx += font.getlength(ch) + t['font']['tracking_px']
        if blur:
            lay = lay.filter(__import__('PIL.ImageFilter', fromlist=['x']).GaussianBlur(blur))
        pil.paste(lay, (0, 0), lay)
    return np.asarray(pil)


def render(spec):
    W, H = spec['size']
    comps = sorted(spec['components'], key=lambda c: -c['area_px'])
    canvas = fill_pixels(comps[0]['fill'], 0, 0, W, H)  # largest component fills the whole frame first (hides polygon gaps)
    for c in comps:
        m = np.zeros((H, W), np.uint8)
        for p in c['outline']['outer']:
            cv2.fillPoly(m, [np.array(p, np.int32)], 255)
        for p in c['outline']['holes']:
            cv2.fillPoly(m, [np.array(p, np.int32)], 0)
        bx, by, bw, bh = c['bbox']
        sub = m[by:by + bh, bx:bx + bw] > 0
        px = fill_pixels(c['fill'], bx, by, bw, bh)
        canvas[by:by + bh, bx:bx + bw][sub] = px[sub]
    sg = spec.get('render', {}).get('soften_sigma', 0)  # measured edge softness of the picture (compression + antialiasing); text stays sharp
    if sg:
        canvas = cv2.GaussianBlur(canvas, (0, 0), sg)
    for t in spec.get('texts', []):
        canvas = draw_text(canvas, t)
    return canvas


if __name__ == '__main__':
    spec = jload(sys.argv[1])
    write_rgb(sys.argv[2], render(spec))
    print('wrote', sys.argv[2])
