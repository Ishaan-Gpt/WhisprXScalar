"""Easing and timing extraction from a tracked 1-D series (x, y, scale, rotation, camera pan...).
Method (deterministic, no LLM):
 1. smooth lightly (Savitzky-Golay), speed = |dv/dt|; a MOVE is a run of frames whose speed is above max(noise floor, 4 percent
    of the peak); runs closer than 3 frames merge; HOLDS are the gaps (exact frame ranges).
 2. per move, fit v(t) = v0 + (v1 - v0) * E((t - t0) / (t1 - t0)) with SUB-FRAME t0, t1, and E one of:
    - cubic-bezier(x1, y1, x2, y2), the CSS / After Effects / Lottie / GSAP form (y may leave 0..1 = overshoot or anticipation)
    - damped spring (zeta, omega) for settles that ring
    - the named family (linear, sine, quad, cubic, quart, quint, expo, circ, back) in / out / inOut, for naming only
    the move is fitted on NORMALISED progress, so the same curve is reused at any distance.
 3. the best model is the one with the lowest RMS (in source units and as percent of the travel); a named easing is
    reported when it is within 0.5 percent of the free bezier, so the builder can use its own preset.
usage: easing.py <series.json> [--key x]  where series.json = {"fps": 30, "t": [...frames], "x": [...], ...}
lib: fit_moves(t_frames, v, fps) -> list of moves"""
import argparse, json, math, numpy as np
from scipy.optimize import least_squares
from scipy.signal import savgol_filter

# ---- named easings (Penner / easings.net) ----
def _in(p): return p
NAMED = {
    'linear': lambda u: u,
    'sine.in': lambda u: 1 - np.cos(u * math.pi / 2), 'sine.out': lambda u: np.sin(u * math.pi / 2), 'sine.inOut': lambda u: -(np.cos(math.pi * u) - 1) / 2,
}
for name, k in (('quad', 2), ('cubic', 3), ('quart', 4), ('quint', 5)):
    NAMED[f'{name}.in'] = (lambda k: lambda u: u ** k)(k)
    NAMED[f'{name}.out'] = (lambda k: lambda u: 1 - (1 - u) ** k)(k)
    NAMED[f'{name}.inOut'] = (lambda k: lambda u: np.where(u < .5, 2 ** (k - 1) * u ** k, 1 - (-2 * u + 2) ** k / 2))(k)
NAMED['expo.out'] = lambda u: np.where(u >= 1, 1, 1 - 2 ** (-10 * u))
NAMED['expo.in'] = lambda u: np.where(u <= 0, 0, 2 ** (10 * u - 10))
NAMED['expo.inOut'] = lambda u: np.where(u < .5, 2 ** (20 * u - 10) / 2, (2 - 2 ** (-20 * u + 10)) / 2)
NAMED['circ.out'] = lambda u: np.sqrt(np.clip(1 - (u - 1) ** 2, 0, 1))
NAMED['circ.in'] = lambda u: 1 - np.sqrt(np.clip(1 - u ** 2, 0, 1))
NAMED['back.out'] = lambda u: 1 + 2.70158 * (u - 1) ** 3 + 1.70158 * (u - 1) ** 2
NAMED['back.in'] = lambda u: 2.70158 * u ** 3 - 1.70158 * u ** 2
# CSS / GSAP equivalents of the commonest ones, so a builder can paste them
BEZIER_OF = {'linear': (0, 0, 1, 1), 'sine.inOut': (0.37, 0, 0.63, 1), 'sine.out': (0.61, 1, 0.88, 1), 'sine.in': (0.12, 0, 0.39, 0),
             'quad.inOut': (0.45, 0, 0.55, 1), 'quad.out': (0.5, 1, 0.89, 1), 'cubic.inOut': (0.65, 0, 0.35, 1), 'cubic.out': (0.33, 1, 0.68, 1),
             'quart.out': (0.25, 1, 0.5, 1), 'quint.out': (0.22, 1, 0.36, 1), 'expo.out': (0.16, 1, 0.3, 1), 'expo.inOut': (0.87, 0, 0.13, 1),
             'back.out': (0.34, 1.56, 0.64, 1), 'circ.out': (0, 0.55, 0.45, 1)}


def bezier(u, x1, y1, x2, y2):
    """cubic-bezier easing value at progress u (vectorised; solve x(s)=u by bisection, 28 steps = 4e-9)."""
    u = np.clip(np.asarray(u, float), 0, 1)
    lo, hi = np.zeros_like(u), np.ones_like(u)
    for _ in range(28):
        s = (lo + hi) / 2
        x = 3 * (1 - s) ** 2 * s * x1 + 3 * (1 - s) * s ** 2 * x2 + s ** 3
        lo = np.where(x < u, s, lo); hi = np.where(x < u, hi, s)
    s = (lo + hi) / 2
    return 3 * (1 - s) ** 2 * s * y1 + 3 * (1 - s) * s ** 2 * y2 + s ** 3


def spring(u, zeta, omega):
    """unit step response of a damped spring, time scaled so u=1 is the move end (overshoot when zeta < 1)."""
    t = np.clip(u, 0, None) * omega
    if zeta < 1:
        wd = math.sqrt(1 - zeta ** 2)
        return 1 - np.exp(-zeta * t) * (np.cos(wd * t) + zeta / wd * np.sin(wd * t))
    return 1 - np.exp(-t) * (1 + t)


def _model(kind, p, t):
    t0, t1, v0, v1 = p[:4]
    u = np.clip((t - t0) / max(t1 - t0, 1e-3), 0, 1)
    if kind == 'bezier':
        e = bezier(u, *p[4:8])
    elif kind == 'spring':
        e = spring((t - t0) / max(t1 - t0, 1e-3), p[4], p[5])
    else:
        e = NAMED[kind](u)
    return v0 + (v1 - v0) * e


def fit_window(t, v, kind, guess):
    t0, t1, v0, v1 = guess
    span = max(t1 - t0, 1.0)
    lo = [t[0] - 1, t0 + 1, -np.inf, -np.inf]; hi = [t1 - 1, t[-1] + 1, np.inf, np.inf]
    best = None
    inits = {'bezier': [[.42, 0, .58, 1], [.25, .1, .25, 1], [.16, 1, .3, 1], [.7, 0, .84, 0], [.34, 1.4, .64, 1]], 'spring': [[.5, 8], [.3, 12], [.8, 6]]}.get(kind, [[]])
    for ini in inits:
        p0 = [t0, t1, v0, v1] + ini
        l = lo + ([0, -1, 0, -1] if kind == 'bezier' else [0.05, 1] if kind == 'spring' else [])
        h = hi + ([1, 2, 1, 2] if kind == 'bezier' else [1.5, 40] if kind == 'spring' else [])
        p0 = np.clip(p0, np.array(l) + 1e-6, np.array(h) - 1e-6)
        try:
            r = least_squares(lambda p: _model(kind, p, t) - v, p0, bounds=(l, h), max_nfev=400)
        except Exception:
            continue
        if best is None or r.cost < best.cost:
            best = r
    rms = float(np.sqrt(np.mean((_model(kind, best.x, t) - v) ** 2)))
    return best.x, rms


def reproduce(move, tf):
    """the move as the builder will play it: value per frame from the fitted bezier (for checking against the track)"""
    p = [move['start_frame'], move['end_frame'], move['from'], move['to']] + move['bezier']
    return _model('bezier', np.array(p, float), np.asarray(tf, float))


def fit_moves(tf, v, fps, floor=None, frac=0.04, pad=4):
    tf = np.asarray(tf, float); v = np.asarray(v, float)
    if len(v) < 7:
        return [], []
    vs = savgol_filter(v, 5 if len(v) >= 5 else len(v) | 1, 2)
    sp = np.abs(np.gradient(vs, tf))
    noise = np.median(np.abs(np.diff(v - vs))) * 1.5 + 1e-9
    thr = max(floor if floor is not None else noise * 2, frac * sp.max())
    mv = sp > thr
    runs, k = [], 0
    while k < len(mv):
        if mv[k]:
            j = k
            while j + 1 < len(mv) and (mv[j + 1] or any(mv[j + 1:j + 4])):
                j += 1
            if j - k >= 2:
                runs.append((k, j))
            k = j + 1
        else:
            k += 1
    # an overshoot's settle is part of its move: a reverse run within 6 frames and under 35 percent of the travel merges back
    merged = []
    for r in runs:
        if merged:
            pa, pb = merged[-1]; d0 = vs[pb] - vs[pa]; d1 = vs[r[1]] - vs[r[0]]
            if r[0] - pb <= 6 and d0 * d1 < 0 and abs(d1) < 0.35 * abs(d0):
                merged[-1] = (pa, r[1]); continue
        merged.append(tuple(r))
    runs = merged
    moves = []
    for ri, (a, b) in enumerate(runs):
        # window = from halfway through the hold before to halfway through the hold after, so ease tails are fitted, not cut
        lo = max(0, a - pad) if ri == 0 else max((runs[ri - 1][1] + a) // 2, a - 40)
        hi = len(v) - 1 if ri == len(runs) - 1 else min((b + runs[ri + 1][0]) // 2, b + 40)
        lo = min(lo, max(0, a - pad)); hi = max(hi, min(len(v) - 1, b + pad))
        t, y = tf[lo:hi + 1], v[lo:hi + 1]
        guess = (tf[a], tf[b], float(vs[lo]), float(vs[hi]))
        travel = abs(guess[3] - guess[2]) + 1e-9
        res = {}
        for kind in ['bezier', 'spring'] + list(NAMED):
            p, rms = fit_window(t, y, kind, guess)
            res[kind] = (p, rms)
        bp, brms = res['bezier']
        named = min((k for k in NAMED), key=lambda k: res[k][1])
        best = min(res, key=lambda k: res[k][1])
        out = {'start_frame': round(float(bp[0]), 2), 'end_frame': round(float(bp[1]), 2), 'start_s': round(float(bp[0]) / fps, 3),
               'dur_s': round(float(bp[1] - bp[0]) / fps, 3), 'from': round(float(bp[2]), 3), 'to': round(float(bp[3]), 3),
               'bezier': [round(float(x), 3) for x in bp[4:8]], 'bezier_rms': round(brms, 4), 'bezier_rms_pct': round(100 * brms / travel, 2),
               'nearest_named': named, 'named_rms_pct': round(100 * res[named][1] / travel, 2),
               'use_named': bool(res[named][1] <= brms + 0.005 * travel),
               'spring': {'zeta': round(float(res['spring'][0][4]), 3), 'omega': round(float(res['spring'][0][5]), 2), 'rms_pct': round(100 * res['spring'][1] / travel, 2)},
               'best': best, 'overshoot': bool(max(bp[5], bp[7]) > 1.02 or min(bp[5], bp[7]) < -0.02),
               'peak_speed_per_s': round(float(sp[a:b + 1].max() * fps), 3)}
        moves.append(out)
    holds, last = [], tf[0]
    for m in moves:
        if m['start_frame'] - last >= 2:
            holds.append([round(float(last), 2), round(m['start_frame'], 2)])
        last = m['end_frame']
    if tf[-1] - last >= 2:
        holds.append([round(float(last), 2), float(tf[-1])])
    return moves, holds


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('series'); ap.add_argument('--key', nargs='*'); a = ap.parse_args()
    d = json.load(open(a.series)); fps = d.get('fps', 30)
    for k in a.key or [k for k in d if k not in ('fps', 't')]:
        m, h = fit_moves(d['t'], d[k], fps)
        print(json.dumps({'key': k, 'moves': m, 'holds': h}, indent=1))
