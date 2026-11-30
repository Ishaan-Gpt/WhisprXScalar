"""Round-1 planner for the Zack D. butter Short, frames 0-359: turns measurements into spec.json for blender_scene12.py.
Measured: set + frame-0 camera (fit_set), the man's placement (silhouette fit), the dolly (baton width per frame), caption
timing (captions.py detect). Authored for round 1 (to be measured in round 2): kids' table positions, whip-pan, shot-2 path.
usage: plan12.py <workdir> <out_spec.json>"""
import json, math, sys, numpy as np
wd, outp = sys.argv[1], sys.argv[2]
P5 = json.load(open(wd + '/set0/params_v5.json')); P6 = json.load(open(wd + '/set0/params_v6.json')); Pp = json.load(open(wd + '/set0/params_p2.json'))
# set: v5 geometry (shader lanes) with the loop colours of v6
P = dict(P5); P['colors'] = P6['colors']; P['table'] = dict(P5['table'], srgb=P6['table']['srgb']); P['baton'] = dict(P6['baton']); P['berm'] = P6['berm']; P['lane_yaw'] = 0.0
P['table'].setdefault('len_L', 1.8); P['table'].setdefault('len_R', 0.9)
json.dump(P, open(wd + '/r1_set.json', 'w'), indent=1)
cam0 = np.array(P['cam_loc']); rot0 = P['cam_rot']; f = P['fit']['f_px']; lens = f / 640 * 36
B = np.array(P['baton']['base']); top = B + [0, 0, P['baton']['height']]
c0 = np.array(P['table']['corner']); uL = np.array(P['table']['uL']); uR = np.array(P['table']['uR']); zt = P['table']['z']
# ---- shot 1 camera: dolly toward the baton top, scale = width0 / width(t) (measured every 5 frames) ----
bt = json.load(open(wd + '/baton_track.json')); w0 = bt[0][1]['w']
cams = []
for fr, m in bt:
    if m is None or fr > 118: continue
    s = w0 / m['w']; C = top + (cam0 - top) * s
    cams.append({'f': fr, 'loc': C.tolist(), 'rot': rot0, 'lens': lens, 'focus': float(np.linalg.norm(C - top))})
# whip-pan to the kids' side of the table, then the wide table view (authored round 1)
mid = c0 + uL * 0.9 + uR * 0.45; mid[2] = zt
kcam = mid - uR * 1.9 + np.array([0, 0, 0.55]); look = mid + uR * 0.6 + np.array([0, 0, 0.25])
def rot_look(C, L):
    d = (L - C) / np.linalg.norm(L - C); yaw = math.atan2(d[1], d[0]) - math.pi / 2; pitch = math.acos(max(-1, min(1, -d[2])))
    return [pitch, 0.0, yaw]
cams.append({'f': 140, 'loc': kcam.tolist(), 'rot': rot_look(kcam, look), 'lens': lens, 'focus': float(np.linalg.norm(look - kcam))})
cams.append({'f': 187, 'loc': (kcam + uL * 0.25).tolist(), 'rot': rot_look(kcam + uL * 0.25, look + uL * 0.1), 'lens': lens, 'focus': float(np.linalg.norm(look - kcam))})
# ---- people ----
man = Pp['person']; S = 0.752
people = [{'id': 'man', 'gender': 1.0, 'age': 0.5, 'race': {'african': 0.0, 'caucasian': 1.0, 'asian': 0.0}, 'skin': 'young_caucasian_male', 'hair': 'short02',
           'clothes': ['male_casualsuit02'], 'colours': {'suit': man['jacket_hex']}, 'scale': S, 'loc': man['root'], 'yaw': man['yaw'],
           'keys': [{'f': 0, 'hands': {'R': man['hands']['R']}, 'look': top.tolist()}, {'f': 70, 'hands': {'R': man['hands']['R']}, 'look': top.tolist()},
                    {'f': 82, 'hands': {'R': (top + [0.02, -0.03, 0.09]).tolist()}, 'look': top.tolist()}, {'f': 100, 'hands': {'R': (top + [0, -0.02, 0.03]).tolist()}, 'look': top.tolist()},
                    {'f': 112, 'hands': {'R': (top + [0.08, -0.12, 0.14]).tolist()}, 'look': top.tolist()}, {'f': 126, 'hands': {'R': (B + [0, -0.03, 0.15]).tolist()}, 'look': top.tolist()}]}]
kid_specs = [('kidA', 0.0, 'caucasian', 'young_caucasian_male', 'short02', '#D673C9', 0.25), ('kidB', 0.0, 'african', 'young_african_female', 'afro01', '#5B7FD6', 0.55),
             ('kidC', 1.0, 'african', 'young_african_male', 'short02', '#F2F2F0', 0.85), ('kidD', 0.0, 'caucasian', 'young_caucasian_female', 'bob02', '#D673C9', 1.25)]
for kid, g, race, skin, hair, shirt, along in kid_specs:
    loc = c0 + uL * along + uR * (P['table']['len_R'] + 0.32); loc[2] = 0.0
    yaw = math.atan2(-uR[1], -uR[0]) + math.pi / 2
    gender = 1.0 if kid in ('kidA', 'kidC') else 0.0
    people.append({'id': kid, 'gender': gender, 'age': 0.13, 'race': {'african': 1.0 if race == 'african' else 0.0, 'caucasian': 1.0 if race == 'caucasian' else 0.0, 'asian': 0.0},
                   'skin': skin, 'hair': hair, 'clothes': ['%s_casualsuit01' % ('male' if gender > 0.5 else 'female')], 'colours': {'suit': shirt}, 'scale': S,
                   'loc': loc.tolist(), 'yaw': yaw,
                   'keys': [{'f': 130}, {'f': 165, 'hands': {'R': (c0 + uL * along + uR * (P['table']['len_R'] - 0.12) + [0, 0, zt + 0.05]).tolist()}}]})
# ---- shot 2: runners on the track lanes (straight along world x) ----
lanes = sorted(P.get('lanes_y', [-4.0, -5.2]))
lane_y = (lanes[0] + lanes[1]) / 2 if len(lanes) > 1 else -5.0
gx0 = 18.0
people.append({'id': 'girl', 'gender': 0.0, 'age': 0.13, 'race': {'african': 0.0, 'caucasian': 1.0, 'asian': 0.0}, 'skin': 'young_caucasian_female', 'hair': 'bob02',
               'clothes': ['female_casualsuit01'], 'colours': {'suit': '#D673C9'}, 'scale': S, 'loc': [gx0, lane_y, 0.0], 'yaw': math.pi / 2,
               'run': {'f0': 194, 'f1': 280, 'start': [gx0, lane_y, 0.0], 'dir': [-1, 0, 0], 'speed': 4.2, 'period': 14}})
people.append({'id': 'boy', 'gender': 1.0, 'age': 0.13, 'race': {'african': 0.0, 'caucasian': 1.0, 'asian': 0.0}, 'skin': 'young_caucasian_male', 'hair': 'short02',
               'clothes': ['male_casualsuit01'], 'colours': {'suit': '#D673C9'}, 'scale': S, 'loc': [gx0 - 9.0, lane_y + 0.3, 0.0], 'yaw': math.pi / 2,
               'run': {'f0': 236, 'f1': 359, 'start': [gx0 - 9.0, lane_y + 0.3, 0.0], 'dir': [-1, 0, 0], 'speed': 4.4, 'period': 14}})
def runner_pos(st, f0, spd, f): return np.array(st) + np.array([-1, 0, 0]) * spd * (f - f0) / 30.0
for fr in (194, 236, 262):
    g = runner_pos([gx0, lane_y, 0], 194, 4.2, fr); C = g + np.array([-3.4 + 0.004 * (fr - 194), 0.4, 0.95])
    cams.append({'f': fr, 'loc': C.tolist(), 'rot': rot_look(C, g + [0, 0, 0.7]), 'lens': lens, 'focus': float(np.linalg.norm(C - g))})
for fr in (274, 300, 330, 344):
    b = runner_pos([gx0 - 9.0, lane_y + 0.3, 0], 236, 4.4, fr); C = b + np.array([0.3, 2.6, 0.75])
    cams.append({'f': fr, 'loc': C.tolist(), 'rot': rot_look(C, b + [0, 0, 0.6]), 'lens': lens, 'focus': float(np.linalg.norm(C - b))})
b = runner_pos([gx0 - 9.0, lane_y + 0.3, 0], 236, 4.4, 359); C = b + np.array([0.0, 0.7, 0.85])
cams.append({'f': 350, 'loc': (runner_pos([gx0 - 9.0, lane_y + 0.3, 0], 236, 4.4, 350) + [0, 0.7, 0.85]).tolist(), 'rot': rot_look(C, b + [0, 0, 0.75]), 'lens': lens, 'focus': 0.7})
cams.append({'f': 359, 'loc': C.tolist(), 'rot': rot_look(C, b + [0, 0, 0.75]), 'lens': lens, 'focus': 0.7})
cams.sort(key=lambda k: k['f'])
g0 = runner_pos([gx0, lane_y, 0], 194, 4.2, 230)
spec = {'set_params': wd + '/r1_set.json', 'size': [480, 854], 'frames': [0, 359], 'samples': 12, 'camera': cams, 'people': people,
        'carton': {'w': 0.075, 'd': 0.075, 'h': 0.19, 'hex': '#DCE4EE', 'keys': [{'f': 0, 'loc': man['carton']['center'], 'rot': man['carton']['rot']}, {'f': 72, 'loc': man['carton']['center'], 'rot': man['carton']['rot']},
                                                                              {'f': 80, 'loc': (np.array(man['carton']['center']) + [0.3, -0.2, 0.3]).tolist(), 'rot': man['carton']['rot']}]},
        'stream': {'a': (np.array(man['carton']['center']) + [-0.02, 0.0, -0.06]).tolist(), 'b': (top - [0, 0, 0.02]).tolist(), 'r': 0.005, 'visible': [[0, True], [70, True], [71, False]]},
        'cream_in_baton': [[0, False], [40, True]],
        'cork': {'keys': [{'f': 0, 'loc': [0, 0, -5]}, {'f': 77, 'loc': [0, 0, -5]}, {'f': 78, 'loc': (top + [0.02, -0.03, 0.09]).tolist()}, {'f': 100, 'loc': (top + [0, 0, 0.005]).tolist()}]},
        'counter': {'f0': 194, 'f1': 300, 'size': 0.5, 'hex': '#E58AD6', 'loc': (g0 + [-1.0, -0.9, 2.2]).tolist(), 'rot': [math.pi / 2, 0, -math.pi / 2],
                    'values': [[194, '65\nMETERS'], [205, '80\nMETERS'], [215, '92\nMETERS'], [225, '99\nMETERS'], [240, '101\nMETERS'], [252, '103\nMETERS'], [264, '105\nMETERS']]},
        'batons': [{'loc': (c0 + uL * a + uR * (P['table']['len_R'] - 0.15) + [0, 0, zt + P['baton']['height'] / 2]).tolist(), 'hex': h} for a, h in ((0.3, '#D23A2A'), (0.6, '#2F55D4'), (0.95, '#D23A2A'), (1.3, '#2F55D4'))],
        'stands': [{'x': 6.0, 'y': lane_y - 9.0, 'z0': 0.3, 'steps': 8, 'len': 40.0, 'hex': '#8C9096'}],
        'poles': [[-8, lane_y - 12], [20, lane_y - 12]], 'cones': [[2, lane_y + 1.5], [6, lane_y + 1.5], [10, lane_y + 1.5]],
        'captions': [[0, 14, 'They would pour'], [15, 41, 'heavy cream'], [42, 77, 'into the baton'], [78, 113, 'Then shove a cork'], [114, 137, 'in the end'],
                     [138, 158, 'Each student'], [159, 183, 'would grab one'], [184, 235, 'sprint 100 meters'], [236, 261, 'and violently'], [262, 273, 'hand it'],
                     [274, 307, 'to the next kid'], [308, 318, 'You see.'], [319, 344, 'every stride'], [345, 359, 'shakes the cream']]}
json.dump(spec, open(outp, 'w'), indent=1); print('spec', outp, 'camera keys', len(cams), 'people', len(people))
