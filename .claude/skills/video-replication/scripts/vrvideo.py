"""Fast frame access through an ffmpeg pipe (OpenCV's own decoder ran at ~5 fps on Ishaan's PC; ffmpeg is ~100x faster).
read_frames(video, size=(w,h) or None, start=frame, end=frame) yields (index, rgb uint8)."""
import json, subprocess, numpy as np


def probe(video):
    out = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-count_packets', '-show_entries',
                          'stream=width,height,r_frame_rate,nb_read_packets', '-of', 'json', video], capture_output=True, text=True).stdout
    s = json.loads(out)['streams'][0]
    n, d = s['r_frame_rate'].split('/')
    return {'w': int(s['width']), 'h': int(s['height']), 'fps': float(n) / float(d), 'frames': int(s.get('nb_read_packets', 0))}


def read_frames(video, size=None, start=0, end=None):
    p = probe(video)
    w, h = size or (p['w'], p['h'])
    vf = [f'select=gte(n\\,{start})' + (f'*lte(n\\,{end})' if end is not None else '')]
    if size:
        vf.append(f'scale={w}:{h}:flags=area')
    cmd = ['ffmpeg', '-v', 'error', '-i', video, '-vf', ','.join(vf), '-vsync', '0', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-']
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, bufsize=w * h * 3 * 4)
    i = start
    while True:
        buf = proc.stdout.read(w * h * 3)
        if len(buf) < w * h * 3:
            break
        yield i, np.frombuffer(buf, np.uint8).reshape(h, w, 3)
        i += 1
    proc.stdout.close(); proc.wait()
