"""The static pipeline for ONE frame, end to end, with the verification loop:
 palette+grade -> components -> (text faces) -> spec.json -> rebuild from the spec alone -> compare -> subdivide the failing
 components -> rebuild -> compare ... until every component passes or --rounds run out. Writes into <outdir>:
   <name>.spec.json  <name>.rebuilt.png  <name>.diff.png (ref | rebuilt | dE heat)  <name>.scores.json (every round)
usage: iterate.py <frame.png> <outdir> [--k 14] [--rounds 5] [--eps 1.0] [--texts texts.json]
texts.json = [{"text": "heavy cream", "bbox": [x, y, w, h]}]  (the string is read by you / an LLM / OCR; the face is measured)"""
import argparse, copy, os, time, numpy as np, cv2
from scipy import ndimage as ndi
from sklearn.cluster import KMeans
from vrlib import *
import palette as P, segment as S, fonts as F, rebuild as R, compare as C


def subdivide(rgb8, lab, lm, comps, failing, eps, W, H):
    """Split each failing component into 3 sub-regions (k-means on OKLab + position inside the component)."""
    nxt = len(comps)
    keep = [c for c in comps if c['id'] not in failing]
    for cid in failing:
        m = lm == cid + 1
        ys, xs = np.nonzero(m)
        if len(xs) < 80:
            keep.append(comps[cid]); continue
        feat = np.concatenate([lab[m] * np.array([1.4, 1, 1]), np.stack([xs, ys], 1) * (0.35 / max(W, H))], 1)
        sub = KMeans(3, n_init=2, random_state=0).fit_predict(feat)
        new = np.zeros((H, W), np.int32)
        k = 0
        for s in range(3):
            mm = np.zeros((H, W), bool); mm[ys[sub == s], xs[sub == s]] = True
            cc, n = ndi.label(mm)
            for j in range(1, n + 1):
                if (cc == j).sum() >= 8:
                    k += 1; new[cc == j] = k
        if k == 0:
            keep.append(comps[cid]); continue
        if (new[m] == 0).any():  # leftovers join the nearest piece
            idx = ndi.distance_transform_edt(new == 0, return_distances=False, return_indices=True)
            full = new[idx[0], idx[1]]; new[m] = full[m]
        for j in range(1, k + 1):
            lm[(new == j) & m] = nxt + 1
            c = S.describe(rgb8, lab, lm == nxt + 1, nxt, eps, W, H); keep.append(c); nxt += 1
    # re-number so id == index and label == id + 1
    remap = {c['id']: i for i, c in enumerate(keep)}
    out = np.zeros_like(lm)
    for c in keep:
        out[lm == c['id'] + 1] = remap[c['id']] + 1; c['id'] = remap[c['id']]
    keep.sort(key=lambda c: c['id'])
    return keep, out


def measure_outline(crop):
    """Outline = the darkest 6 percent of the text box if it is much darker than the ground around it (width 1 px: measured at 360 px wide, scale with the frame)."""
    L = img_lab(crop)[..., 0]
    ring = np.ones(L.shape, bool); ring[3:-3, 3:-3] = False
    dark = L <= np.percentile(L, 6)
    if np.median(L[ring]) - L[dark].mean() < 0.25:
        return None
    return {'hex': hexof(oklab2rgb(img_lab(crop)[dark].mean(0))), 'width_px': 1}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('frame'); ap.add_argument('out'); ap.add_argument('--k', type=int, default=14); ap.add_argument('--rounds', type=int, default=5)
    ap.add_argument('--eps', type=float, default=1.0); ap.add_argument('--max-components', type=int, default=400, help='region budget: a spec a builder can use, not a vector trace of noise'); ap.add_argument('--texts'); ap.add_argument('--fonts-dir', nargs='*', default=F.DEFAULT_DIRS)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    name = os.path.splitext(os.path.basename(a.frame))[0]
    rgb = read_rgb(a.frame); H, W = rgb.shape[:2]; lab = img_lab(rgb)
    t0 = time.time()
    comps, lm = S.segment(rgb, a.k, 0.0025, a.eps)
    spec = {'frame': os.path.basename(a.frame), 'size': [W, H], 'global': P.full(rgb), 'components': comps, 'texts': [], 'builder_notes': 'kinds are unnamed; see references/spec-schema.md'}
    for t in (jload(a.texts) if a.texts else []):
        m = F.match(rgb, t['bbox'], t['text'], a.fonts_dir, 3)
        if m.get('top'):
            b = m['top'][0]; tm, _ = F.target_mask(rgb, t['bbox'])
            x, y, w, h = t['bbox']; crop = rgb[max(0, y - 3):y + h + 3, max(0, x - 3):x + w + 3]
            # origin: ink box top-left in frame coords (found by locating the mask inside the padded crop)
            L = img_lab(crop)[..., 0]; ys, xs = np.nonzero(L >= np.percentile(L, 92)); ox, oy = max(0, x - 3) + xs.min(), max(0, y - 3) + ys.min()
            spec['texts'].append({'text': t['text'], 'bbox': t['bbox'], 'fill': m['fill'], 'origin': [int(ox), int(oy)],
                                  'font': {'file': b['file'], 'name': b['name'], 'size_px': b['size_px'], 'tracking_px': b['tracking_px'], 'iou': b['iou'], 'confidence': m['confidence'], 'runner_up': m['top'][1]['name'] if len(m['top']) > 1 else None},
                                  'shadow': None, 'outline': measure_outline(crop)})
    rounds = []; best = None
    for r in range(a.rounds + 1):
        spec.pop('render', None); sg_best = (-1, 0)
        for sg in (0, 0.5, 0.8, 1.1, 1.4):  # fit the edge softness: one number, measured, not guessed
            if sg: spec['render'] = {'soften_sigma': sg}
            else: spec.pop('render', None)
            o = R.render(spec); sc = float(C.ssim_map(gray(rgb), gray(o)).mean())
            if sc > sg_best[0]: sg_best = (sc, sg)
        if sg_best[1]: spec['render'] = {'soften_sigma': sg_best[1]}
        else: spec.pop('render', None)
        out = R.render(spec)
        res, sm, de = C.compare(rgb, out, {c['id']: lm == c['id'] + 1 for c in spec['components']})
        per = res.pop('components')
        res.update({'round': r, 'n_components': len(spec['components']), 'failing': len(res['components_failing']), 'soften_sigma': sg_best[1]})
        rounds.append(res)
        print(f"round {r}: comps {res['n_components']:4d}  failing {res['failing']:4d}  SSIM {res['ssim']:.4f}  dE {res['dE_mean']:.2f} (p95 {res['dE_p95']:.1f})  sigma {sg_best[1]}  {'PASS' if res['pass'] else 'fail'}", flush=True)
        if best is None or res['ssim'] > best[0]['ssim']:
            best = (res, copy.deepcopy(spec), out, de, per)
        elif res['ssim'] < best[0]['ssim'] - 0.01:
            print('  SSIM fell: shattering into noise, keeping the best round'); break
        if res['pass'] or not res['components_failing'] or r == a.rounds:
            break
        big = {c['id'] for c in spec['components'] if c['id'] in set(res['components_failing']) and c['area_px'] >= 150}
        if not big or len(spec['components']) >= a.max_components:
            print('  region budget reached or nothing left to split: stopping (remaining error is texture/noise, see references/method.md)'); break
        spec['components'], lm = subdivide(rgb, lab, lm, spec['components'], big, a.eps, W, H)
    res, spec, out, de, per = best; rounds_best = res['round']
    write_rgb(os.path.join(a.out, name + '.rebuilt.png'), out)
    write_rgb(os.path.join(a.out, name + '.diff.png'), C.diff_image(rgb, out, de))
    spec['verification'] = {'gate': C.GATE, 'final': res, 'best_round': rounds_best, 'seconds': round(time.time() - t0, 1)}
    jdump(spec, os.path.join(a.out, name + '.spec.json'))
    jdump({'frame': name, 'gate': C.GATE, 'rounds': rounds, 'per_component_final': per}, os.path.join(a.out, name + '.scores.json'))


if __name__ == '__main__':
    main()
