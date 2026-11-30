"""Sample frames: 1 fps, plus --dense fps for the first --first seconds, plus a frame on every detected cut.
usage: extract_frames.py <video> <outdir> [--dense 5] [--first 2] [--cut 0.45] [--max 40]"""
import argparse, os, cv2, numpy as np
from vrlib import jdump
ap = argparse.ArgumentParser(); ap.add_argument('video'); ap.add_argument('out')
ap.add_argument('--dense', type=float, default=5); ap.add_argument('--first', type=float, default=2)
ap.add_argument('--cut', type=float, default=0.45, help='histogram-distance threshold (0..1) for a cut'); ap.add_argument('--max', type=int, default=0)
a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
cap = cv2.VideoCapture(a.video); fps = cap.get(cv2.CAP_PROP_FPS) or 30; n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
W, H = int(cap.get(3)), int(cap.get(4))
want = {}  # frame index -> reason
def add(t, why):
    i = int(round(t*fps)); 
    if 0 <= i < n and i not in want: want[i] = why
t = 0.0
while t < n/fps: add(t, 'sec'); t += 1.0
t = 0.0
while t < a.first: add(t, 'dense'); t += 1.0/a.dense
prev = None; hist = lambda f: cv2.normalize(cv2.calcHist([cv2.cvtColor(cv2.resize(f, (96, 170)), cv2.COLOR_BGR2HSV)], [0, 1], None, [16, 8], [0, 180, 0, 256]), None, 1, 0, cv2.NORM_L1).ravel()
cuts = []
for i in range(n):
    ok, f = cap.read()
    if not ok: break
    h = hist(f)
    if prev is not None and 0.5*np.abs(h-prev).sum() > a.cut: cuts.append(i); want.setdefault(i, 'cut')
    prev = h
frames = []; 
for i in sorted(want):
    cap.set(cv2.CAP_PROP_POS_FRAMES, i); ok, f = cap.read()
    if not ok: continue
    name = f'f{i:05d}.png'; cv2.imwrite(os.path.join(a.out, name), f); frames.append({'file': name, 'frame': i, 't': round(i/fps, 3), 'why': want[i]})
    if a.max and len(frames) >= a.max: break
jdump({'video': os.path.basename(a.video), 'fps': fps, 'size': [W, H], 'frames': frames, 'cut_frames': cuts}, os.path.join(a.out, 'index.json'))
print(f'{len(frames)} frames, {len(cuts)} cuts, {W}x{H}@{fps:.2f}')
