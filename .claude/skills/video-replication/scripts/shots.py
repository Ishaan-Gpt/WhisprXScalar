"""Shot list with transitions. Zack-D-style films join shots with 3-10 frame motion-blur whips, which a single-frame cut
detector misses (ours found 5 of ~25). Here a transition is a RUN of frames whose colour change is far above the local median.
usage: shots.py <video> <out.json> [--k 3.2] [--floor 6]
out: {"fps", "frames", "shots": [{"id","start","end","dur_s"}], "transitions": [{"start","end","frames","type": "cut|whip"}], "diff": [...]}"""
import argparse, numpy as np, cv2
from vrvideo import read_frames, probe
from vrlib import jdump

ap = argparse.ArgumentParser(); ap.add_argument('video'); ap.add_argument('out')
ap.add_argument('--k', type=float, default=3.2); ap.add_argument('--floor', type=float, default=6.0); ap.add_argument('--min-shot', type=int, default=8)
a = ap.parse_args()
p = probe(a.video)
prev, d, hd = None, [], []
for i, f in read_frames(a.video, (90, 160)):
    lab = cv2.cvtColor(f, cv2.COLOR_RGB2LAB).astype(np.float32)
    h = cv2.calcHist([cv2.cvtColor(f, cv2.COLOR_RGB2HSV)], [0, 1, 2], None, [12, 4, 4], [0, 180, 0, 256, 0, 256]).ravel(); h /= h.sum()
    d.append(0.0 if prev is None else float(np.abs(lab - prev[0]).mean())); hd.append(0.0 if prev is None else float(0.5 * np.abs(h - prev[1]).sum())); prev = (lab, h)
d = np.array(d); hd = np.array(hd); n = len(d)
# hard cut inside fast action: a ONE-frame spike (1.6x its neighbours) that also changes the colour content
spike = np.zeros(n, bool)
for k in range(3, n - 3):
    nb = np.r_[d[k - 3:k], d[k + 1:k + 4]]
    spike[k] = d[k] >= 1.6 * np.median(nb) and d[k] >= a.floor and hd[k] >= 0.15
loc = np.array([np.median(d[max(0, k - 20):k + 20]) for k in range(n)])
hot = (d > np.maximum(a.floor, a.k * loc)) | spike
runs, k = [], 0
while k < n:
    if hot[k]:
        j = k
        while j + 1 < n and (hot[j + 1] or (j + 2 < n and hot[j + 2])):
            j += 1
        runs.append([k, j]); k = j + 1
    else:
        k += 1
trans = [{'start': s, 'end': e, 'frames': e - s + 1, 'type': 'cut' if e - s < 2 else 'whip'} for s, e in runs]
shots, s0 = [], 0
for t in trans:
    if t['start'] - s0 >= a.min_shot:
        shots.append({'start': s0, 'end': t['start'] - 1})
    s0 = t['end'] + 1
if n - s0 >= a.min_shot:
    shots.append({'start': s0, 'end': n - 1})
for i, s in enumerate(shots):
    s.update({'id': i, 'dur_s': round((s['end'] - s['start'] + 1) / p['fps'], 2), 't0': round(s['start'] / p['fps'], 2)})
jdump({'fps': p['fps'], 'frames': n, 'shots': shots, 'transitions': trans, 'diff': [round(x, 2) for x in d]}, a.out)
print(f"{len(shots)} shots, {len(trans)} transitions ({sum(t['type'] == 'whip' for t in trans)} whips), mean shot {np.mean([s['dur_s'] for s in shots]):.2f} s")
