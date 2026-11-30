"""Ground decals: paint marks (white lines, start marks, logos) found on a frame, outlined, and back-projected through the
solved camera onto the ground plane z=0. Writes them into params['decals'] (world xy polygons) and turns the shader lanes off.
usage: decals.py <params.json> <ref_frame.png> <out_params.json> [--band 0.08 0.56]"""
import json, math, sys, numpy as np, cv2
from vrlib import read_rgb, img_lab, oklab2oklch, hexof
Pp, refp, outp = sys.argv[1:4]
band = [float(v) for v in sys.argv[sys.argv.index('--band') + 1:sys.argv.index('--band') + 3]] if '--band' in sys.argv else [0.08, 0.56]
P = json.load(open(Pp)); ref = read_rgb(refp); H, W = ref.shape[:2]
lch = oklab2oklch(img_lab(ref)); L, C, h = lch[..., 0], lch[..., 1], lch[..., 2]
paint = (L > 0.66) & (C < 0.035)
rows = np.arange(H)[:, None]; paint &= (rows > band[0] * H) & (rows < band[1] * H)
person = cv2.dilate(((C > 0.07) & ((h < 40) | (h > 340)) | (L < 0.28)).astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
table = (C < 0.035) & (L > 0.6) & (rows > 0.5 * H)
carton = cv2.dilate(((C > 0.05) & (h > 220) & (h < 280) & (rows < 0.5 * H)).astype(np.uint8), np.ones((25, 25), np.uint8)).astype(bool)
paint &= ~person & ~table & ~carton
paint = cv2.morphologyEx(paint.astype(np.uint8), cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
# paint is a thin stroke: drop fat blobs (a white carton, a shirt) by mean stroke width = area / skeleton length
n, cl, st, _ = cv2.connectedComponentsWithStats(paint)
keep = np.zeros_like(paint)
for k in range(1, n):
    comp = (cl == k).astype(np.uint8); area = st[k, cv2.CC_STAT_AREA]
    if area < 12: continue
    dt = cv2.distanceTransform(comp, cv2.DIST_L2, 3)
    if np.percentile(dt[comp > 0], 90) <= 4.0:
        keep |= comp
paint = keep
f = P['fit']['f_px']; cam = np.array(P['cam_loc']); rx, ry, rz = P['cam_rot']
def Rm(ax, ay, az):
    cx, sx, cy, sy, cz, sz = math.cos(ax), math.sin(ax), math.cos(ay), math.sin(ay), math.cos(az), math.sin(az)
    return np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]]) @ np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]]) @ np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
Rb = Rm(rx, ry, rz)
def ground(u, v):
    d = Rb @ np.array([(u - W / 2) / f, -(v - H / 2) / f, -1.0])
    if d[2] >= -1e-6: return None
    t = -cam[2] / d[2]; return (cam + t * d)[:2]
polys = []
for c in cv2.findContours(paint, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0]:
    if cv2.contourArea(c) < 12: continue
    ap = cv2.approxPolyDP(c, 0.8, True).reshape(-1, 2)
    g = [ground(u + 0.5, v + 0.5) for u, v in ap]
    if any(p is None for p in g) or len(g) < 3: continue
    polys.append([[round(float(p[0]), 4), round(float(p[1]), 4)] for p in g])
# painted LINES: column scans of thin bright stripes -> straight image lines -> strips of measured width on the ground
labi = cv2.cvtColor(ref, cv2.COLOR_RGB2LAB).astype(float); occl = person | table | carton
hits = {}
for x in range(2, W - 2, 4):
    Lc = labi[:, x, 0]; ac = labi[:, x, 1]; inl = False
    for y in range(int(band[0] * H), int(band[1] * H)):
        w_ = (Lc[y] > 160) and abs(ac[y] - 128) < 14 and not occl[y, x]
        if w_ and not inl: s0 = y; inl = True
        if (not w_) and inl:
            if y - s0 <= 9: hits.setdefault(x, []).append(((s0 + y - 1) / 2, y - s0))
            inl = False
tracks = []
for x in sorted(hits):
    for (r, wd) in hits[x]:
        for t in tracks:
            if abs(t[-1][1] - r) < 5 and x - t[-1][0] <= 16: t.append((x, r, wd)); break
        else: tracks.append([(x, r, wd)])
strips = []
for t in [t for t in tracks if len(t) >= 6]:
    xs = np.array([p[0] for p in t], float); ys = np.array([p[1] for p in t], float); a_, b_ = np.polyfit(xs, ys, 1)
    wpx = float(np.median([p[2] for p in t]))
    gA, gB = ground(0, b_), ground(W - 1, a_ * (W - 1) + b_)
    if gA is None or gB is None: continue
    d_ = (gB - gA) / np.linalg.norm(gB - gA); nrm = np.array([-d_[1], d_[0]])
    # width on the ground: back-project the stripe's top and bottom at its middle column
    xm = float(np.median(xs)); ym = a_ * xm + b_; g1, g2 = ground(xm, ym - wpx / 2), ground(xm, ym + wpx / 2)
    wg = abs(float((g2 - g1) @ nrm)) if g1 is not None and g2 is not None else 0.06
    A0, B0 = gA - d_ * 30, gB + d_ * 30
    strips.append([list(A0 + nrm * wg / 2), list(B0 + nrm * wg / 2), list(B0 - nrm * wg / 2), list(A0 - nrm * wg / 2)])
print(len(strips), 'line strips')
# the TRACK itself as a decal: its colour region back-projected (ground base becomes the grass colour)
trk = ((C > 0.06) & (h > 25) & (h < 75) & (L > 0.4)) | paint.astype(bool)
trk &= rows < band[1] * H; trk = cv2.morphologyEx(trk.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
tpolys = []
for c in cv2.findContours(trk, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0]:
    if cv2.contourArea(c) < 400: continue
    ap = cv2.approxPolyDP(c, 1.0, True).reshape(-1, 2).astype(float)
    # extend the region downward past the image bottom of the band (it continues under the table/person)
    g = [ground(u, v) for u, v in ap]
    if all(p is not None for p in g): tpolys.append([[round(float(p[0]), 4), round(float(p[1]), 4)] for p in g])
P['track_decals'] = tpolys; P['decals'] = [[[round(float(v), 4) for v in p] for p in s_] for s_ in strips]; polys = P['decals']
P['decals'] = polys; P['lanes_y'] = []; P['colors']['line'] = hexof(ref[paint.astype(bool)].mean(0) / 255)
json.dump(P, open(outp, 'w'), indent=1); print(len(polys), 'decals; paint colour', P['colors']['line'])
