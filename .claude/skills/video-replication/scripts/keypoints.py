"""Body and hand keypoints per frame on CPU (MediaPipe Tasks: pose_landmarker_full + hand_landmarker; models are ~17 MB,
downloaded once into --models). Outputs 2D pixel keypoints (33 body, 21 per hand) with visibility, plus MediaPipe's
metric 3D 'world' landmarks (hip-centred) that give limb directions for posing a rig.
usage: keypoints.py <video|frame.png> <out.json> [--start N --end N] [--models DIR] [--draw out.png]"""
import argparse, json, os, numpy as np, cv2
import mediapipe as mp
from mediapipe.tasks import python as mpt
from mediapipe.tasks.python import vision

NAMES = ['nose', 'l_eye_in', 'l_eye', 'l_eye_out', 'r_eye_in', 'r_eye', 'r_eye_out', 'l_ear', 'r_ear', 'mouth_l', 'mouth_r', 'l_shoulder', 'r_shoulder',
         'l_elbow', 'r_elbow', 'l_wrist', 'r_wrist', 'l_pinky', 'r_pinky', 'l_index', 'r_index', 'l_thumb', 'r_thumb', 'l_hip', 'r_hip', 'l_knee', 'r_knee',
         'l_ankle', 'r_ankle', 'l_heel', 'r_heel', 'l_foot', 'r_foot']

ap = argparse.ArgumentParser(); ap.add_argument('src'); ap.add_argument('out'); ap.add_argument('--start', type=int, default=0); ap.add_argument('--end', type=int, default=0)
ap.add_argument('--models', default=os.path.join(os.environ.get('TEMP', '.'), 'vr-test', 'models')); ap.add_argument('--draw'); ap.add_argument('--people', type=int, default=6)
a = ap.parse_args()
pose = vision.PoseLandmarker.create_from_options(vision.PoseLandmarkerOptions(base_options=mpt.BaseOptions(model_asset_path=os.path.join(a.models, 'pose_landmarker_full.task')),
                                                                             num_poses=a.people, min_pose_detection_confidence=0.3))
hand = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(base_options=mpt.BaseOptions(model_asset_path=os.path.join(a.models, 'hand_landmarker.task')),
                                                                              num_hands=6, min_hand_detection_confidence=0.3))
if a.src.lower().endswith(('.png', '.jpg')):
    frames = [(0, cv2.cvtColor(cv2.imread(a.src), cv2.COLOR_BGR2RGB))]
else:
    from vrvideo import read_frames
    frames = read_frames(a.src, None, a.start, a.end)
res = []
for i, f in frames:
    H, W = f.shape[:2]; img = mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(f))
    pr = pose.detect(img); hr = hand.detect(img)
    people = []
    for k, lm in enumerate(pr.pose_landmarks):
        wl = pr.pose_world_landmarks[k] if pr.pose_world_landmarks else []
        people.append({'kp': {n: [round(p.x * W, 2), round(p.y * H, 2), round(float(p.visibility or 0), 3)] for n, p in zip(NAMES, lm)},
                       'world': {n: [round(p.x, 4), round(p.y, 4), round(p.z, 4)] for n, p in zip(NAMES, wl)}})
    hands = []
    for k, lm in enumerate(hr.hand_landmarks):
        side = hr.handedness[k][0].category_name if hr.handedness else '?'
        hands.append({'side': side, 'kp': [[round(p.x * W, 2), round(p.y * H, 2)] for p in lm],
                      'world': [[round(p.x, 4), round(p.y, 4), round(p.z, 4)] for p in hr.hand_world_landmarks[k]] if hr.hand_world_landmarks else []})
    res.append({'f': i, 'people': people, 'hands': hands})
    if a.draw:
        vis = f.copy()
        for pp in people:
            for n, (x, y, v) in pp['kp'].items():
                if v > 0.3: cv2.circle(vis, (int(x), int(y)), 3, (0, 255, 0), -1)
        for hh in hands:
            for x, y in hh['kp']: cv2.circle(vis, (int(x), int(y)), 2, (255, 0, 255), -1)
        cv2.imwrite(a.draw, cv2.cvtColor(vis, cv2.COLOR_RGB2BGR))
json.dump(res, open(a.out, 'w'))
print(len(res), 'frames;', 'people per frame', [len(r['people']) for r in res][:10], 'hands', [len(r['hands']) for r in res][:10])
