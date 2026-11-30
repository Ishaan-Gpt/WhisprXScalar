"""Solve a measured sphere field (blobfield.py output) into a Blender scene and render it, with two calibration loops:
 1. LENS: render known spheres at known depths, measure them with the SAME detector as the reference -> blur(depth) and
    size(depth) tables -> each reference circle gets its depth from its blur and its 3D size and position from its pixels.
 2. COLOUR: render 3 sample frames, compare each colour group's mean OKLab with the reference, correct the base colour, repeat.
usage: solve_field.py <field.json> <workdir> [--blender PATH] [--colour-rounds 2]"""
import argparse, json, math, os, subprocess, sys, numpy as np, cv2
from sklearn.cluster import KMeans
from vrlib import read_rgb, rgb2oklab, oklab2rgb, hexof, jdump
import blobfield as BF

HERE = os.path.dirname(os.path.abspath(__file__))
BLENDER = 'C:/Program Files/Blender Foundation/Blender 5.2/blender.exe'


def measure_png(path, thr=14.0):
    rgb = read_rgb(path); lab8 = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
    d = np.linalg.norm(lab8 - BF.ground(lab8), axis=-1); m = (d > thr).astype(np.uint8)
    n, cl, st, _ = cv2.connectedComponentsWithStats(m)
    if n < 2:
        return None
    k = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
    cs = BF.circles_of(cl == k, 2.0)
    if not cs:
        return None
    cx, cy, r = cs[0]
    return {'r': r, 'sigma': BF.rim_sigma(None, cx, cy, r, d) or 0.0, 'cx': cx, 'cy': cy}


def run_blender(mode, scene, outdir, blender):
    p = os.path.join(outdir, f'scene_{mode}.json'); jdump(scene, p)
    r = subprocess.run([blender, '-b', '-P', os.path.join(HERE, 'blender_field.py'), '--', mode, p, outdir], capture_output=True, text=True)
    if 'DONE' not in r.stdout:
        print(r.stdout[-2000:], r.stderr[-2000:]); raise SystemExit('blender failed')


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('field'); ap.add_argument('wd'); ap.add_argument('--blender', default=BLENDER)
    ap.add_argument('--colour-rounds', type=int, default=2); ap.add_argument('--groups', type=int, default=3)
    a = ap.parse_args(); os.makedirs(a.wd, exist_ok=True)
    F = json.load(open(a.field)); W, H = F['size']
    lens, sensor, Zf, N = 50.0, 36.0, 10.0, 0.45
    fpx = lens / sensor * H; xc, yc = W / 2, H / 2
    ground_rgb = cv2.cvtColor(np.uint8([[F['frames'][len(F['frames']) // 2]['ground_lab8']]]), cv2.COLOR_LAB2RGB)[0, 0] / 255
    base = {'size': [W, H], 'fps': F['fps'], 'lens_mm': lens, 'sensor_mm': sensor, 'focus_m': Zf, 'fstop': N,
            'world_srgb': [float(c) for c in ground_rgb], 'light': {'energy': 900, 'size': 6, 'location': [2.5, 1.5, 1.0]}, 'samples': 48}
    # ---- 1. lens calibration ----
    Zs = [1.2, 1.6, 2, 2.5, 3.2, 4, 5, 6.5, 8, 9, 10, 11, 12.5, 15, 19, 25, 33, 45]
    calib = [[Z, 30 * Z / fpx] for Z in Zs]  # element radius that would project to 30 px
    cdir = os.path.join(a.wd, 'calib'); os.makedirs(cdir, exist_ok=True)
    scene = dict(base, groups=[{'base_srgb': [0.6, 0.55, 0.38], 'rough': 0.6, 'bump': 0}], calib=calib, frames=[])
    if not os.path.exists(os.path.join(cdir, f'calib_{len(Zs) - 1:02d}.png')):
        run_blender('calib', scene, cdir, a.blender)
    tab = []
    for i, (Z, R) in enumerate(calib):
        m = measure_png(os.path.join(cdir, f'calib_{i:02d}.png'))
        if m:
            tab.append({'Z': Z, 'sigma': m['sigma'], 'k': m['r'] / 30.0})
    jdump(tab, os.path.join(a.wd, 'lens_table.json'))
    sig_focus = min(t['sigma'] for t in tab)
    near = [t for t in tab if t['Z'] <= Zf]; far = [t for t in tab if t['Z'] >= Zf]
    kZ = lambda Z: float(np.interp(Z, [t['Z'] for t in tab], [t['k'] for t in tab]))

    # the reference's own softness (compression, downscale) is not lens blur: its sharpest big edges count as in focus
    big = [c['sigma'] for fr in F['frames'] for c in fr['circles'] if c['sigma'] and c['r'] >= 10]
    sig_cap = float(np.percentile(big, 15)) if big else 0.0
    print('source softness sigma', round(sig_cap, 2), 'renderer in-focus sigma', round(sig_focus, 2))

    def lens_sigma(sig):
        return None if sig is None else math.sqrt(max(sig ** 2 - sig_cap ** 2, 0) + sig_focus ** 2)

    def depth_of(sig, r):
        sig = lens_sigma(sig)
        if sig is None or sig <= sig_focus + 0.3:
            return Zf
        if r >= 14:  # big and blurred = in front of the focus plane
            zs, ss = [t['Z'] for t in near][::-1], [t['sigma'] for t in near][::-1]
        else:
            zs, ss = [t['Z'] for t in far], [t['sigma'] for t in far]
        order = np.argsort(ss)
        return float(np.interp(sig, np.array(ss)[order], np.array(zs)[order]))

    # ---- colour groups ----
    allc = [c for fr in F['frames'] for c in fr['circles']]
    Ls = np.array([[c['oklab'][0]] for c in allc])
    km = KMeans(a.groups, n_init=4, random_state=0).fit(Ls)
    order = np.argsort(km.cluster_centers_.ravel()); gid = {int(o): i for i, o in enumerate(order)}
    targets = []
    for g in range(a.groups):
        sel = [allc[i]['oklab'] for i in range(len(allc)) if gid[int(km.labels_[i])] == g]
        targets.append(np.mean(sel, 0))
    groups = [{'base_srgb': [float(v) for v in np.clip(oklab2rgb(t), 0, 1)], 'rough': 0.6, 'bump': 0.45, 'bump_scale': 28.0} for t in targets]
    lab_of = {}
    frames = []
    for fr in F['frames']:
        els = []
        lead = {}
        for c in sorted(fr['circles'], key=lambda c: -c['r']):
            lead.setdefault(c['blob'], c['sigma'])
        for c in fr['circles']:
            c = dict(c, sigma=lead[c['blob']])
            Z = depth_of(c['sigma'], c['r'])
            R = c['r'] * Z / (fpx * kZ(Z))
            X = (c['cx'] - xc) * Z / fpx; Y = -(c['cy'] - yc) * Z / fpx
            g = gid[int(km.predict([[c['oklab'][0]]])[0])]
            els.append([round(X, 4), round(Y, 4), round(Z, 4), round(R, 4), g])
        frames.append({'f': fr['f'], 'elements': els})
    # ---- 2. colour loop on 3 sample frames ----
    samp = [F['frames'][len(F['frames']) * k // 4]['f'] for k in (1, 2, 3)]
    sdir = os.path.join(a.wd, 'colour'); os.makedirs(sdir, exist_ok=True)
    log = []
    for rnd in range(a.colour_rounds + 1):
        run_blender('render', dict(base, groups=groups, frames=frames, only_frames=samp), sdir, a.blender)
        err = []
        for g in range(a.groups):
            ours, ref = [], []
            for f in samp:
                rr = read_rgb(os.path.join(sdir, f'r{f:05d}.png')); fr = next(x for x in F['frames'] if x['f'] == f)
                for c in fr['circles']:
                    if gid[int(km.predict([[c['oklab'][0]]])[0])] != g or c['r'] < 4:
                        continue
                    yy, xx = np.ogrid[:H, :W]; m = (xx - c['cx']) ** 2 + (yy - c['cy']) ** 2 <= (0.7 * c['r']) ** 2
                    ours.append(rgb2oklab(rr[m].mean(0) / 255)); ref.append(c['oklab'])
            if not ours:
                continue
            o, t = np.mean(ours, 0), np.mean(ref, 0)
            err.append(round(float(np.linalg.norm(o - t) * 100), 2))
            if rnd < a.colour_rounds:  # correct in linear light: scale base colour by the ratio, nudge chroma in OKLab
                lin = lambda c: np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
                ratio = np.clip(lin(np.clip(oklab2rgb(t), 1e-4, 1)) / np.maximum(lin(np.clip(oklab2rgb(o), 1e-4, 1)), 1e-4), 0.3, 3)
                b = lin(np.array(groups[g]['base_srgb'])) * ratio
                groups[g]['base_srgb'] = [float(v) for v in np.clip(np.where(b <= 0.0031308, b * 12.92, 1.055 * np.clip(b, 0, None) ** (1 / 2.4) - 0.055), 0, 1)]
        log.append({'round': rnd, 'group_dE': err}); print('colour round', rnd, 'group dE x100:', err, flush=True)
    jdump({'base': base, 'groups': groups, 'lens_table': tab, 'colour_log': log, 'frames': frames}, os.path.join(a.wd, 'solved_scene.json'))
    rdir = os.path.join(a.wd, 'render'); os.makedirs(rdir, exist_ok=True)
    run_blender('render', dict(base, groups=groups, frames=frames), rdir, a.blender)
    print('rendered', len(frames), 'frames to', rdir)


if __name__ == '__main__':
    main()
