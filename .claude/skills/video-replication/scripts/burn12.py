"""Burn the measured caption track onto rendered frames and encode the round video (480p) plus a side-by-side with the reference.
Caption style comes from captions.json (face, size, tracking, outline measured on the reference), scaled to the render width.
usage: burn12.py <spec.json> <render_dir> <captions.json> <ref.mp4> <out_prefix>"""
import json, os, subprocess, sys, numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont
from vrlib import read_rgb, write_rgb
spec, rdir, capj, refv, outp = sys.argv[1:6]
S = json.load(open(spec)); CJ = json.load(open(capj)); W, H = S['size']; k = W / 360.0
st = CJ['captions'][1]['font']; face = st['file']; size = int(round(st['size_px'] * k)); track = st['tracking_px'] * k
ytop = int(round(np.median([c['origin'][1] for c in CJ['captions']]) * k))
font = ImageFont.truetype(face, size); fdir = os.path.join(os.path.dirname(outp), os.path.basename(outp) + '_frames'); os.makedirs(fdir, exist_ok=True)
for fr in range(S['frames'][0], S['frames'][1] + 1):
    p = os.path.join(rdir, 'r%05d.png' % fr)
    if not os.path.exists(p): continue
    im = Image.open(p).convert('RGB'); d = ImageDraw.Draw(im)
    txt = next((t for a, b, t in S['captions'] if a <= fr <= b), None)
    if txt:
        wtot = sum(font.getlength(ch) + track for ch in txt) - track; x = (W - wtot) / 2
        bb = font.getbbox(txt, anchor='la'); y = ytop - bb[1]
        for ch in txt:
            d.text((x, y), ch, font=font, fill=(255, 255, 255), anchor='la', stroke_width=max(1, int(round(k))), stroke_fill=(16, 16, 16)); x += font.getlength(ch) + track
    im.save(os.path.join(fdir, 'f%05d.png' % fr))
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-framerate', '29.97', '-start_number', str(S['frames'][0]), '-i', os.path.join(fdir, 'f%05d.png'),
                '-c:v', 'libx264', '-crf', '18', '-pix_fmt', 'yuv420p', outp + '.mp4'], check=True)
n = S['frames'][1] - S['frames'][0] + 1
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', refv, '-i', outp + '.mp4', '-filter_complex',
                f"[0:v]trim=start_frame={S['frames'][0]}:end_frame={S['frames'][1] + 1},setpts=PTS-STARTPTS,scale={W}:{H}[a];[1:v]scale={W}:{H}[b];[a][b]hstack=2",
                '-frames:v', str(n), '-c:v', 'libx264', '-crf', '20', '-pix_fmt', 'yuv420p', outp + '_side_by_side.mp4'], check=True)
print('wrote', outp + '.mp4', 'and', outp + '_side_by_side.mp4')
