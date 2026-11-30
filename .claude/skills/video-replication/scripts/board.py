"""Labelled side-by-side board for every render (THEIRS | BEFORE | AFTER ...), all panels resized to the first one's height.
usage: board.py <out.png> "THEIRS=ref.png" "BEFORE v1=v1.png" "AFTER v2=v2.png" [--note "text under the board"]"""
import sys, numpy as np, cv2
from vrlib import read_rgb, write_rgb

out = sys.argv[1]; args = sys.argv[2:]
note = ''
if '--note' in args:
    i = args.index('--note'); note = args[i + 1]; args = args[:i] + args[i + 2:]
items = [a for a in args if '=' in a]
panels = []
for it in items:
    lab, p = it.split('=', 1); im = read_rgb(p)
    panels.append((lab, im))
H = panels[0][1].shape[0]
row = []
for lab, im in panels:
    im = cv2.resize(im, (int(round(im.shape[1] * H / im.shape[0])), H), interpolation=cv2.INTER_AREA if im.shape[0] > H else cv2.INTER_CUBIC).copy()
    cv2.rectangle(im, (0, 0), (min(im.shape[1], 14 + 15 * len(lab)), 34), (0, 0, 0), -1)
    cv2.putText(im, lab, (8, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (255, 230, 0), 2, cv2.LINE_AA)
    row += [im, np.full((H, 6, 3), 30, np.uint8)]
board = np.concatenate(row[:-1], 1)
if note:
    bar = np.full((40, board.shape[1], 3), 20, np.uint8); cv2.putText(bar, note[:160], (8, 27), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (230, 230, 230), 1, cv2.LINE_AA)
    board = np.concatenate([board, bar], 0)
write_rgb(out, board); print('board', out, board.shape[1], 'x', board.shape[0])
