"""Blind-judge sheet: puts the reference and the rebuilt frame side by side in a random left/right order, labelled A and B, and writes
the key to a separate file. Give ONLY the PNG to a judge subagent (never the key, never the words 'reference' or 'rebuilt').
usage: judge_sheet.py <ref.png> <rebuilt.png> <out.png> [--seed N]   -> out.png and out.key.json
Ask the judge: "Which of A/B is the real frame? Score the other one 0-10 for how close it is as a copy: shapes, colour, light, text,
edges. List every difference with a position." A copy the judge cannot tell from the real frame scores 10. Gate: 8 or more."""
import sys, random, numpy as np, cv2
from vrlib import *

ref, out, dst = read_rgb(sys.argv[1]), read_rgb(sys.argv[2]), sys.argv[3]
seed = int(sys.argv[sys.argv.index('--seed') + 1]) if '--seed' in sys.argv else random.randrange(1 << 30)
rnd = random.Random(seed)
flip = rnd.random() < 0.5
a, b = (out, ref) if flip else (ref, out)
gap = np.full((a.shape[0], 12, 3), 40, np.uint8)
sheet = np.concatenate([a, gap, b], 1)
cv2.putText(sheet, 'A', (8, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 0), 2)
cv2.putText(sheet, 'B', (a.shape[1] + 20, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 0), 2)
write_rgb(dst, sheet)
jdump({'A_is': 'rebuilt' if flip else 'reference', 'B_is': 'reference' if flip else 'rebuilt', 'seed': seed}, dst.rsplit('.', 1)[0] + '.key.json')
print('wrote', dst)
