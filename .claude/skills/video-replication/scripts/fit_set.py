"""Geometry by projection, not by render: fit camera corrections + set dimensions so the projected set matches the reference
masks (table polygon IoU, cylinder silhouette IoU, lane-line chamfer). One evaluation is ~2 ms in numpy; Blender is then used
only for appearance. Also solves sun and sky light colours from a lit/shadow pair on a known-white surface.
usage: fit_set.py <params.json> <ref_frame.png> <calib.json> <out_params.json>"""
import json, math, sys, numpy as np, cv2
from scipy.optimize import minimize
from vrlib import read_rgb, img_lab, oklab2oklch, srgb2lin, lin2srgb, hexof

Pp, refp, calp, outp = sys.argv[1:5]
P = json.load(open(Pp)); ref = read_rgb(refp); H, W = ref.shape[:2]; C0 = json.load(open(calp))
lch = oklab2oklch(img_lab(ref)); L, Cc, hh = lch[..., 0], lch[..., 1], lch[..., 2]
m_blue = (Cc > 0.12) & (hh > 240) & (hh < 285)
m_table = (Cc < 0.035) & (L > 0.6); m_table[:int(H * 0.47)] = False
n, cl, st, _ = cv2.connectedComponentsWithStats(m_table.astype(np.uint8)); m_table = cl == 1 + np.argmax(st[1:, 4])
m_table = cv2.morphologyEx(m_table.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8)).astype(bool)
# lane lines: bright low-chroma pixels inside the track band (above the table)
m_line = (L > 0.78) & (Cc < 0.05); m_line[int(H * 0.53):] = False; m_line[:int(H * 0.22)] = False
person = (Cc > 0.07) & ((hh < 40) | (hh > 340)) | (L < 0.28)
person = cv2.dilate(person.astype(np.uint8), np.ones((9, 9), np.uint8)).astype(bool)
dt_line = cv2.distanceTransform((~m_line).astype(np.uint8), cv2.DIST_L2, 5)
_g = cv2.cvtColor(ref, cv2.COLOR_RGB2GRAY); _s = cv2.createLineSegmentDetector(0).detect(_g)[0].reshape(-1, 4)
_mid = (_s[:, :2] + _s[:, 2:]) / 2; _len = np.hypot(_s[:, 2] - _s[:, 0], _s[:, 3] - _s[:, 1])
_keep = (_len > 20) & (_mid[:, 1] > H * 0.2) & (_mid[:, 1] < H * 0.55)
_keep &= ~person[np.clip(_mid[:, 1].astype(int), 0, H - 1), np.clip(_mid[:, 0].astype(int), 0, W - 1)]
_keep &= ~m_table[np.clip(_mid[:, 1].astype(int), 0, H - 1), np.clip(_mid[:, 0].astype(int), 0, W - 1)]
SEG = _s[_keep]
# keep only segments that point at the lane vanishing point (the lane lines), not start markings or seams
import vanish as _V
_vp = np.array([C0.get('lane_vp', [-667.517, 97.528]) [0], C0.get('lane_vp', [-667.517, 97.528])[1], 1.0])
SEG = SEG[_V.consistent(_vp, SEG, tol_deg=4.0)]; print('lane segments used:', len(SEG))
f0 = C0['f']; up0 = np.array(C0['up_cam']); xl0 = np.array(C0['lane_dir_cam'])


def rot(ax, ay, az):
    cx, sx, cy, sy, cz, sz = math.cos(ax), math.sin(ax), math.cos(ay), math.sin(ay), math.cos(az), math.sin(az)
    return np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]]) @ np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]]) @ np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])


def unpack(x):
    d = dict(dax=x[0], day=x[1], daz=x[2], f=f0 * math.exp(x[3]), hc=1.16 * math.exp(x[4]), tx=x[5], ty=x[6], tyaw=x[7], bx=x[8], by=x[9],
             l0=x[10], l1=x[11], l2=x[12], ht=0.62 + x[13], l3=x[14], lyaw=x[15])
    return d


def camera(d):
    M = np.stack([xl0, np.cross(up0, xl0), up0], 1)
    M = rot(d['dax'], d['day'], d['daz']) @ M  # small corrections in camera space
    return M, np.array([0, 0, d['hc']])


def proj(Pw, M, cam, f):
    Xc = (M @ (Pw - cam).T).T
    z = Xc[:, 2]
    return np.stack([f * Xc[:, 0] / z + W / 2, f * Xc[:, 1] / z + H / 2], 1), z


def raster_poly3(Pw, M, cam, f, near=0.05):
    """clip a 3D polygon at the camera's near plane (Sutherland-Hodgman in camera space), then project and fill"""
    Xc = (M @ (np.asarray(Pw) - cam).T).T; out = []
    for i in range(len(Xc)):
        a, b = Xc[i], Xc[(i + 1) % len(Xc)]
        if a[2] >= near:
            out.append(a)
        if (a[2] >= near) != (b[2] >= near):
            t = (near - a[2]) / (b[2] - a[2]); out.append(a + t * (b - a))
    img = np.zeros((H, W), np.uint8)
    if len(out) >= 3:
        Q = np.array(out); uv = np.stack([f * Q[:, 0] / Q[:, 2] + W / 2, f * Q[:, 1] / Q[:, 2] + H / 2], 1)
        cv2.fillPoly(img, [np.round(np.clip(uv, -1e5, 1e5)).astype(np.int32)], 1)
    return img.astype(bool)


T0 = P['table']; corner0 = np.array(T0['corner']); uL0 = np.array(T0['uL']); uR0 = np.array(T0['uR']); B0 = np.array(P['baton']['base'])


def table_poly(d):
    ang = d['tyaw']; R2 = np.array([[math.cos(ang), -math.sin(ang), 0], [math.sin(ang), math.cos(ang), 0], [0, 0, 1]])
    uL = R2 @ uL0; uR = np.cross(np.array([0, 0, 1.0]), uL)
    if uR @ uR0 < 0:
        uR = -uR
    c = np.array([corner0[0] + d['tx'], corner0[1] + d['ty'], d['ht']])
    return np.array([c, c + uL * 3, c + uL * 3 + uR * 1.5, c + uR * 1.5])


def loss(x, verbose=False):
    d = unpack(x); M, cam = camera(d); f = d['f']
    tm = raster_poly3(table_poly(d), M, cam, f)
    valid = ~person
    iou_t = (tm & m_table & valid).sum() / max(((tm | m_table) & valid).sum(), 1)
    # baton silhouette: sample its surface points and splat
    base = np.array([B0[0] + d['bx'], B0[1] + d['by'], d['ht']]); r = P['baton']['radius']; hgt = P['baton']['height']
    th = np.linspace(0, 2 * math.pi, 48); zz = np.linspace(0, hgt, 30)
    pts = np.array([[base[0] + r * math.cos(a), base[1] + r * math.sin(a), base[2] + h_] for a in th for h_ in zz])
    buv, bz = proj(pts, M, cam, f)
    bm = np.zeros((H, W), np.uint8)
    if (bz > 0).all():
        hull = cv2.convexHull(np.round(buv).astype(np.int32)); cv2.fillPoly(bm, [hull], 1)
    bm = bm.astype(bool); iou_b = (bm & m_blue).sum() / max((bm | m_blue).sum(), 1)
    # lane lines: distance of every detected lane segment endpoint to the nearest projected lane line (Huber), lanes may yaw
    ly = 0.0; dirw = np.array([math.cos(ly), math.sin(ly), 0.0]); nrm = np.array([-math.sin(ly), math.cos(ly), 0.0])
    lines2d = []
    for yl in (d['l0'], d['l1'], d['l2'], d['l3']):
        p0w = nrm * yl - dirw * 30; p1w = nrm * yl + dirw * 30
        ts = np.linspace(0, 1, 60)[:, None]; pw = p0w + ts * (p1w - p0w); luv, lz = proj(pw, M, cam, f)
        ok = lz > 0.1
        if ok.sum() >= 2:
            lines2d.append(luv[ok])
    ds = []
    for x1, y1, x2, y2 in SEG:
        best = 1e9
        for poly in lines2d:
            for (px, py) in ((x1, y1), (x2, y2)):
                dd = np.min(np.hypot(poly[:, 0] - px, poly[:, 1] - py)); best = min(best, dd)
        ds.append(min(best, 25.0))
    ch = [float(np.mean(np.where(np.array(ds) < 3, np.array(ds), 3 + (np.array(ds) - 3) * 0.3)))] if ds else [30.0]
    cham = float(np.mean(ch))
    val = (1 - iou_t) * 3 + (1 - iou_b) * 3 + cham / 6
    if verbose:
        print(f'table IoU {iou_t:.3f}  baton IoU {iou_b:.3f}  lane segment distance {cham:.2f} px')
    return val


x0 = np.array([0, 0, 0, 0, 0, 0, 0, 0, 0, 0, P['lanes_y'][0], P['lanes_y'][1], P['lanes_y'][2], 0.0, P['lanes_y'][2] + 1.22, 0.0])
print('before:'); loss(x0, True)
best = minimize(loss, x0, method='Powell', options={'maxiter': 6000, 'xtol': 1e-4, 'ftol': 1e-5})
x = best.x
for _ in range(2):
    best = minimize(loss, x, method='Nelder-Mead', options={'maxiter': 4000, 'xatol': 1e-5, 'fatol': 1e-6}); x = best.x
print('after:'); loss(x, True)
d = unpack(x); M, cam = camera(d)
Rbl = M.T @ np.diag([1, -1, -1]); sy = math.hypot(Rbl[0, 0], Rbl[1, 0])
P['cam_rot'] = [math.atan2(Rbl[2, 1], Rbl[2, 2]), math.atan2(-Rbl[2, 0], sy), math.atan2(Rbl[1, 0], Rbl[0, 0])]
P['cam_loc'] = cam.tolist(); P['lens_mm'] = d['f'] / H * P['sensor_mm']
tp = table_poly(d); P['table'].update({'corner': tp[0].tolist(), 'uL': ((tp[1] - tp[0]) / 3).tolist(), 'uR': ((tp[3] - tp[0]) / 1.5).tolist(), 'z': d['ht']})
P['baton']['base'] = [B0[0] + d['bx'], B0[1] + d['by'], d['ht']]; P['lanes_y'] = [d['l0'], d['l1'], d['l2'], d['l3']]; P['lane_yaw'] = d['lyaw']
# lighting from a lit/shadow pair on the white table (albedo assumed 0.85 linear): ambient = shadow/albedo, sun = (lit-shadow)/albedo
tm = m_table & ~person; Lt = L[tm]; lit = ref[tm & (L > np.percentile(Lt, 60))].mean(0) / 255; sh = ref[tm & (L < np.percentile(Lt, 12))].mean(0) / 255
alb = 0.85; amb = srgb2lin(sh) / alb; sun = (srgb2lin(lit) - srgb2lin(sh)) / alb
P['light_fit'] = {'table_lit': hexof(lit), 'table_shadow': hexof(sh), 'ambient_lin': amb.round(4).tolist(), 'sun_lin': sun.round(4).tolist()}
P['fit'] = {'f_px': d['f'], 'cam_height': d['hc'], 'table_height': d['ht'], 'loss': float(best.fun)}
json.dump(P, open(outp, 'w'), indent=1); print(json.dumps(P['fit']), json.dumps(P['light_fit']))
