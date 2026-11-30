"""Caption track: change frames measured from the video, ONE font for the whole track (the face with the best MEAN IoU across
every caption, since a channel uses one caption face; per-frame winners disagree), size/tracking/outline per caption, then
burned onto rendered frames.
  detect : captions.py detect <video> <start> <end> [--band 470 540]      -> frames where the caption ink changes
  burn   : captions.py burn <ref_video> <track.json> <render_dir> <out_dir> [--fonts-dir ...]
track.json: [{"text": "fat molecules", "f0": 405, "f1": 428, "probe": 416}]   (text read by you; f0/f1 from detect)"""
import argparse, glob, json, os, numpy as np, cv2
from vrvideo import read_frames
from vrlib import read_rgb, write_rgb, jdump
import fonts as FN
import rebuild as RB


def ink(rgb, band):
    g = cv2.cvtColor(rgb[band[0]:band[1]], cv2.COLOR_RGB2GRAY)
    return (g > 235).astype(np.float32)


def detect(video, s, e, band):
    prev, ch = None, []
    for i, f in read_frames(video, None, s, e):
        m = ink(f, band)
        if prev is not None:
            d = float(np.abs(m - prev).sum() / max(m.sum() + prev.sum(), 1))
            if d > 0.35:
                ch.append({'f': i, 'change': round(d, 2)})
        prev = m
    return ch


def burn(ref_video, track, rdir, odir, fonts_dirs, band=(470, 540)):
    os.makedirs(odir, exist_ok=True)
    refs = {}
    for c in track:
        for i, f in read_frames(ref_video, None, c['probe'], c['probe']):
            refs[c['probe']] = f
    # per caption: find its box, then score every face on every caption and keep the face with the best mean IoU
    boxes = {}
    for c in track:
        f = refs[c['probe']]
        cand = [b for b in FN.detect(f) if band[0] - 30 <= b['bbox'][1] <= band[1]]
        boxes[c['text']] = max(cand, key=lambda b: b['bbox'][2])['bbox']
    files = sorted({p for d in fonts_dirs for e in ('ttf', 'otf', 'TTF', 'OTF') for p in glob.glob(os.path.join(d, '**', f'*.{e}'), recursive=True)})
    scores = {}
    for c in track:
        tm, fill = FN.target_mask(refs[c['probe']], boxes[c['text']])
        for p in files:
            s = FN.score_font(p, c['text'], tm)
            if s:
                scores.setdefault(p, []).append((c['text'], s, fill))
    full = {p: v for p, v in scores.items() if len(v) == len(track)}
    best = max(full, key=lambda p: np.mean([s['iou'] for _, s, _ in full[p]]))
    ranking = sorted(((round(float(np.mean([s['iou'] for _, s, _ in v])), 4), os.path.basename(p)) for p, v in full.items()), reverse=True)[:5]
    texts = []
    for c in track:
        text, s, fill = next(x for x in full[best] if x[0] == c['text'])
        x, y, w, h = boxes[c['text']]
        crop = refs[c['probe']][max(0, y - 3):y + h + 3, max(0, x - 3):x + w + 3]
        L = cv2.cvtColor(crop, cv2.COLOR_RGB2GRAY); ys, xs = np.nonzero(L >= np.percentile(L, 92))
        texts.append({'text': text, 'f0': c['f0'], 'f1': c['f1'], 'origin': [int(max(0, x - 3) + xs.min()), int(max(0, y - 3) + ys.min())],
                      'fill': fill, 'outline': {'hex': '#101010', 'width_px': 1},
                      'font': {'file': best, 'size_px': s['size_px'], 'tracking_px': s['tracking_px'], 'iou': s['iou']}})
    # place, measure, correct: draw each caption on a flat frame, find its offset to the reference by phase correlation
    for t in texts:
        ref = refs[next(c['probe'] for c in track if c['text'] == t['text'])]
        x, y, w, h = boxes[t['text']]
        for _ in range(2):
            ours = RB.draw_text(np.full_like(ref, 128), t)
            a_ = cv2.cvtColor(ref[y - 6:y + h + 6, x - 6:x + w + 6], cv2.COLOR_RGB2GRAY).astype(np.float32)
            b_ = cv2.cvtColor(ours[y - 6:y + h + 6, x - 6:x + w + 6], cv2.COLOR_RGB2GRAY).astype(np.float32)
            (dx, dy), _ = cv2.phaseCorrelate(b_, a_)
            t['origin'] = [int(round(t['origin'][0] + dx)), int(round(t['origin'][1] + dy))]
            t['placement_correction_px'] = [round(dx, 2), round(dy, 2)]
    for p in sorted(glob.glob(os.path.join(rdir, 'r*.png'))):
        fi = int(os.path.basename(p)[1:6]); img = read_rgb(p)
        for t in texts:
            if t['f0'] <= fi <= t['f1']:
                img = RB.draw_text(img, t)
        write_rgb(os.path.join(odir, os.path.basename(p)), img)
    out = {'face': os.path.basename(best), 'face_ranking_mean_iou': ranking, 'captions': texts}
    jdump(out, os.path.join(odir, 'captions.json'))
    return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('cmd'); ap.add_argument('args', nargs='*'); ap.add_argument('--band', nargs=2, type=int, default=[470, 540])
    ap.add_argument('--fonts-dir', nargs='*', default=FN.DEFAULT_DIRS)
    a = ap.parse_args()
    if a.cmd == 'detect':
        print(json.dumps(detect(a.args[0], int(a.args[1]), int(a.args[2]), a.band)))
    else:
        r = burn(a.args[0], json.load(open(a.args[1])), a.args[2], a.args[3], a.fonts_dir, a.band)
        print(r['face'], r['face_ranking_mean_iou'])
