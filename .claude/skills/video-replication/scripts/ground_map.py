"""Rectify then vectorise a ground plane. The reference frame's ground is unwarped through the solved camera into a top-down
map (measurement only, never shipped), classified by colour (track / paint / grass), and redrawn as OUR vector geometry:
region polygons and straight paint strips (Hough on the map, where lines are straight and parallel). Occluders (people,
table, props) and anything above the horizon are masked out; more frames can be merged later to fill what they hide.
usage: ground_map.py <params.json> <ref_frame.png> <out_params.json> [--extent xmin xmax ymin ymax] [--res 0.02]"""
import json, math, sys, numpy as np, cv2
from vrlib import read_rgb, write_rgb, img_lab, oklab2oklch, hexof

Pp, refp, outp = sys.argv[1:4]
P = json.load(open(Pp)); ref = read_rgb(refp); H, W = ref.shape[:2]
ext = [float(v) for v in sys.argv[sys.argv.index('--extent') + 1:sys.argv.index('--extent') + 5]] if '--extent' in sys.argv else None
res = float(sys.argv[sys.argv.index('--res') + 1]) if '--res' in sys.argv else 0.02
f = P['fit']['f_px']; cam = np.array(P['cam_loc']); rx, ry, rz = P['cam_rot']


def Rm(ax, ay, az):
    cx, sx, cy, sy, cz, sz = math.cos(ax), math.sin(ax), math.cos(ay), math.sin(ay), math.cos(az), math.sin(az)
    return np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]]) @ np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]]) @ np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])


Rb = Rm(rx, ry, rz)  # camera -> world (Blender camera axes)


def to_img(Xw):
    Xc = (Rb.T @ (np.asarray(Xw, float) - cam).T).T  # Blender camera coords (looks -z)
    z = -Xc[:, 2]; return np.stack([W / 2 + f * Xc[:, 0] / z, H / 2 - f * Xc[:, 1] / z], 1), z


lch = oklab2oklch(img_lab(ref)); L, C, hh = lch[..., 0], lch[..., 1], lch[..., 2]
rows = np.arange(H)[:, None]
occ = ((C > 0.07) & ((hh < 40) | (hh > 340))) | (L < 0.28)                      # people: red cloth, dark hair/cap
occ |= (C < 0.035) & (L > 0.6) & (rows > 0.5 * H)                               # table top
occ |= (C > 0.05) & (hh > 210) & (hh < 290) & (rows < 0.55 * H)                 # carton label / blue things above the table
occ = cv2.dilate(occ.astype(np.uint8), np.ones((9, 9), np.uint8)).astype(bool)
# carton white: big bright blobs that touch the occluders
bright = ((L > 0.85) & (C < 0.04)).astype(np.uint8); n, cl, st, _ = cv2.connectedComponentsWithStats(bright)
for k in range(1, n):
    if st[k, cv2.CC_STAT_AREA] > 150 and (occ & (cl == k)).any():
        occ |= cv2.dilate((cl == k).astype(np.uint8), np.ones((7, 7), np.uint8)).astype(bool)
if ext is None:  # extent: where the ground is visible in this frame, clipped to 40 m
    vs = np.array([[u, v] for u in range(0, W, 8) for v in range(0, H, 8)], float)
    d = (Rb @ np.stack([(vs[:, 0] - W / 2) / f, -(vs[:, 1] - H / 2) / f, -np.ones(len(vs))], 0)).T
    ok = d[:, 2] < -1e-3; t = -cam[2] / d[ok, 2]; g = cam + t[:, None] * d[ok]
    g = g[np.linalg.norm(g[:, :2] - cam[:2], axis=1) < float(P.get('ground_map_radius', 14))]
    ext = [g[:, 0].min(), g[:, 0].max(), g[:, 1].min(), g[:, 1].max()]
xs = np.arange(ext[0], ext[1], res); ys = np.arange(ext[2], ext[3], res)
GX, GY = np.meshgrid(xs, ys[::-1])  # map row 0 = max y
uv, z = to_img(np.stack([GX.ravel(), GY.ravel(), np.zeros(GX.size)], 1))
mx = uv[:, 0].reshape(GX.shape).astype(np.float32); my = uv[:, 1].reshape(GX.shape).astype(np.float32)
valid = (z.reshape(GX.shape) > 0.05) & (mx >= 0) & (mx < W - 1) & (my >= 0) & (my < H - 1)
gmap = cv2.remap(ref, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
omap = cv2.remap(occ.astype(np.uint8), mx, my, cv2.INTER_NEAREST, borderMode=cv2.BORDER_CONSTANT, borderValue=1).astype(bool)
valid &= ~omap
write_rgb(outp.replace('.json', '_groundmap.png'), np.where(valid[..., None], gmap, 0))
# classify the map
gl = oklab2oklch(img_lab(gmap)); mL, mC, mh = gl[..., 0], gl[..., 1], gl[..., 2]
cls_track = valid & (mC > 0.06) & (mh > 25) & (mh < 75)
trk_L = float(np.median(mL[cls_track])) if cls_track.any() else 0.6
near_trk = cv2.dilate(cls_track.astype(np.uint8), np.ones((15, 15), np.uint8)).astype(bool)
cls_paint = valid & near_trk & (mL > trk_L + 0.08) & (mC < 0.04)  # paint = brighter than the track around it, inside the track
cls_track = cv2.morphologyEx((cls_track | cls_paint).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
to_world = lambda c: [[round(float(ext[0] + (p[0] + 0.5) * res), 4), round(float(ext[3] - (p[1] + 0.5) * res), 4)] for p in c]
tpolys = []
for c in cv2.findContours(cls_track, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0]:
    if cv2.contourArea(c) < 200:
        continue
    tpolys.append(to_world(cv2.approxPolyDP(c, 1.5, True).reshape(-1, 2)))
# paint strips: probabilistic Hough on the paint class; strips are long, so extend each to the map edges along its direction
pm = cv2.morphologyEx(cls_paint.astype(np.uint8), cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
lines = cv2.HoughLinesP(pm * 255, 1, np.pi / 720, threshold=60, minLineLength=int(1.0 / res), maxLineGap=int(0.6 / res))
strips, seen = [], []
L4 = lines.reshape(-1, 4) if lines is not None else np.zeros((0, 4))
ang = np.arctan2(L4[:, 3] - L4[:, 1], L4[:, 2] - L4[:, 0]) % np.pi; ln = np.hypot(L4[:, 2] - L4[:, 0], L4[:, 3] - L4[:, 1])
hist, edges = np.histogram(ang, bins=90, range=(0, np.pi), weights=ln); dom = (edges[np.argmax(hist)] + edges[np.argmax(hist) + 1]) / 2
def on_axis(a_):  # the lane direction or square to it (start marks), within 6 degrees
    d_ = abs(((a_ - dom) + np.pi / 2) % np.pi - np.pi / 2); return d_ < math.radians(6) or abs(d_ - np.pi / 2) < math.radians(6)
for x1, y1, x2, y2 in L4:
    a = math.atan2(y2 - y1, x2 - x1)
    if not on_axis(a % np.pi):
        continue
    rho = x1 * math.sin(a) - y1 * math.cos(a)
    if any(abs(math.sin(a - a2)) < 0.03 and abs(rho - r2) < 0.12 / res for a2, r2 in seen):
        continue
    seen.append((a, rho))
    # width: run length of paint across the line at its middle
    mx_, my_ = (x1 + x2) / 2, (y1 + y2) / 2; nx, ny = -math.sin(a), math.cos(a); wpx = 0
    for s in np.arange(-0.15 / res, 0.15 / res, 0.5):
        xi, yi = int(round(mx_ + nx * s)), int(round(my_ + ny * s))
        if 0 <= xi < pm.shape[1] and 0 <= yi < pm.shape[0] and pm[yi, xi]:
            wpx += 0.5
    wg = max(wpx * res, 0.03)
    p1 = np.array([ext[0] + x1 * res, ext[3] - y1 * res]); p2 = np.array([ext[0] + x2 * res, ext[3] - y2 * res])
    dd = (p2 - p1) / np.linalg.norm(p2 - p1); nn = np.array([-dd[1], dd[0]]); A = p1 - dd * 0.3; B = p2 + dd * 0.3
    strips.append([list(A + nn * wg / 2), list(B + nn * wg / 2), list(B - nn * wg / 2), list(A - nn * wg / 2)])
P['track_decals'] = tpolys; P['decals'] = [[[round(float(v), 4) for v in p] for p in s] for s in strips]; P['lanes_y'] = []
if cls_paint.any():
    P['colors']['line'] = hexof(gmap[cls_paint].mean(0) / 255)
P['ground_map'] = {'extent': ext, 'res': res}
json.dump(P, open(outp, 'w'), indent=1)
print(f'map {gmap.shape[1]}x{gmap.shape[0]} px at {res} m; valid {valid.mean():.2f}; track polys {len(tpolys)}; paint strips {len(strips)}')
