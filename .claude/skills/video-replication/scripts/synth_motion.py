"""Ground-truth test for the motion tools: renders a clip with KNOWN camera and object motion and easing, runs track.py and
easing.py on it, and prints the recovery errors. Run it after any change to the motion tools.
usage: synth_motion.py <workdir>"""
import json, math, os, subprocess, sys, numpy as np, cv2
from easing import bezier, fit_moves, reproduce

wd = sys.argv[1]; os.makedirs(wd, exist_ok=True)
W, H, N, FPS = 360, 640, 100, 30
rng = np.random.default_rng(3)
world = cv2.GaussianBlur((rng.random((H + 200, W + 300, 3)) * 255).astype(np.uint8), (0, 0), 2.0)  # textured ground
sprite = np.zeros((70, 70, 3), np.uint8); cv2.circle(sprite, (35, 35), 30, (230, 60, 40), -1); cv2.putText(sprite, 'Z', (20, 50), 0, 1.3, (255, 255, 255), 3)
spr_mask = np.zeros((70, 70), np.uint8); cv2.circle(spr_mask, (35, 35), 30, 255, -1)

def ease_seg(f, f0, f1, v0, v1, curve):
    u = np.clip((f - f0) / (f1 - f0), 0, 1)
    return v0 + (v1 - v0) * float(curve(u))

TRUTH = {'camera_x': dict(f0=8, f1=48, v0=0, v1=60, bez=(0.37, 0, 0.63, 1)),       # sine.inOut pan
         'object_x': dict(f0=20, f1=52, v0=70, v1=250, bez=(0.16, 1, 0.3, 1)),      # expo.out slide
         'object_scale': dict(f0=62, f1=82, v0=1.0, v1=1.5, bez=(0.34, 1.56, 0.64, 1))}  # back.out pop (overshoot)
vid = os.path.join(wd, 'synth.mp4')
vw = cv2.VideoWriter(os.path.join(wd, 'synth.avi'), cv2.VideoWriter_fourcc(*'MJPG'), FPS, (W, H))
for f in range(N):
    g = {k: ease_seg(f, v['f0'], v['f1'], v['v0'], v['v1'], lambda u, b=v['bez']: bezier(u, *b)) for k, v in TRUTH.items()}
    cx = int(round(g['camera_x']))
    frame = world[100:100 + H, 100 + cx:100 + cx + W].copy()
    s = g['object_scale']; size = max(4, int(round(70 * s)))
    sp = cv2.resize(sprite, (size, size), interpolation=cv2.INTER_LINEAR); sm = cv2.resize(spr_mask, (size, size)) > 127
    ox, oy = g['object_x'] - size / 2, 320 - size / 2  # object in SCREEN coords (it moves on the screen, independent of camera)
    x0, y0 = int(round(ox)), int(round(oy))
    region = frame[y0:y0 + size, x0:x0 + size]; region[sm] = sp[sm]
    vw.write(cv2.cvtColor(frame, cv2.COLOR_RGB2BGR))
vw.release()
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', os.path.join(wd, 'synth.avi'), '-c:v', 'libx264', '-crf', '14', '-pix_fmt', 'yuv420p', vid], check=True)
here = os.path.dirname(os.path.abspath(__file__))
subprocess.run([sys.executable, os.path.join(here, 'track.py'), vid, '0', str(N - 1), os.path.join(wd, 'track.json'), '--box', 'ball', '35', '285', '70', '70'], check=True)
tr = json.load(open(os.path.join(wd, 'track.json')))
t = np.array(tr['t'], float)
# camera x: the content moves left by cx, so the tracked camera x is -cx
series = {'camera_x': -np.array(tr['camera']['x']), 'object_x': np.array(tr['objects']['ball']['x']), 'object_scale': np.array(tr['objects']['ball']['scale'])}
report = {}
for k, truth in TRUTH.items():
    moves, holds = fit_moves(t, series[k], FPS)
    if not moves:
        report[k] = 'NO MOVE FOUND'; continue
    m = max(moves, key=lambda m: abs(m['to'] - m['from']))
    u = np.linspace(0, 1, 200)
    curve_err = float(np.abs(bezier(u, *m['bezier']) - bezier(u, *truth['bez'])).max())
    tv = np.array([ease_seg(f, truth['f0'], truth['f1'], truth['v0'], truth['v1'], lambda u, b=truth['bez']: bezier(u, *b)) for f in t])
    rep = reproduce(m, t)
    travel = abs(truth['v1'] - truth['v0'])
    report[k] = {'replay_max_err': round(float(np.abs(rep - tv).max()), 3), 'replay_max_err_pct_of_travel': round(100 * float(np.abs(rep - tv).max()) / travel, 2),
                 'replay_mean_err': round(float(np.abs(rep - tv).mean()), 3),'truth': {'start': truth['f0'], 'end': truth['f1'], 'from': truth['v0'], 'to': truth['v1'], 'bezier': truth['bez']},
                 'found': {'start': m['start_frame'], 'end': m['end_frame'], 'from': m['from'], 'to': m['to'], 'bezier': m['bezier'], 'nearest_named': m['nearest_named']},
                 'timing_err_frames': round(max(abs(m['start_frame'] - truth['f0']), abs(m['end_frame'] - truth['f1'])), 2),
                 'curve_max_err_pct': round(100 * curve_err, 2), 'fit_rms_pct': m['bezier_rms_pct'], 'moves_found': len(moves)}
json.dump(report, open(os.path.join(wd, 'synth_report.json'), 'w'), indent=1)
print(json.dumps(report, indent=1))
