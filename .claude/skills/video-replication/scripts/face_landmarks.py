"""478 face landmarks (MediaPipe Face Landmarker, CPU) + 52 expression blendshape scores + the face transform, for frames or
images. Used to fit a parametric head (MPFB targets) to a reference face, and to build the landmark<->mesh correspondence by
running the SAME detector on a render of the head.
usage: face_landmarks.py <out.json> <img1.png> [img2.png ...] [--models DIR] [--draw]"""
import json, os, sys, numpy as np, cv2
import mediapipe as mp
from mediapipe.tasks import python as mpt
from mediapipe.tasks.python import vision

args = [a for a in sys.argv[1:] if not a.startswith('--')]; out = args[0]; imgs = args[1:]
models = sys.argv[sys.argv.index('--models') + 1] if '--models' in sys.argv else os.path.join(os.environ.get('TEMP', '.'), 'vr-test', 'models')
if '--models' in sys.argv:
    imgs = [a for a in imgs if a != models]
det = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
    base_options=mpt.BaseOptions(model_asset_path=os.path.join(models, 'face_landmarker.task')), num_faces=4,
    output_face_blendshapes=True, output_facial_transformation_matrixes=True, min_face_detection_confidence=0.2))
res = []
for p in imgs:
    rgb = cv2.cvtColor(cv2.imread(p), cv2.COLOR_BGR2RGB); H, W = rgb.shape[:2]
    r = det.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb)))
    faces = []
    for k, lm in enumerate(r.face_landmarks):
        faces.append({'kp': [[p_.x * W, p_.y * H, p_.z * W] for p_ in lm],
                      'blend': {b.category_name: round(b.score, 4) for b in r.face_blendshapes[k]} if r.face_blendshapes else {},
                      'M': np.array(r.facial_transformation_matrixes[k]).tolist() if r.facial_transformation_matrixes else None})
    faces.sort(key=lambda f: -np.ptp(np.array(f['kp'])[:, 0]))  # biggest face first
    res.append({'image': p, 'size': [W, H], 'faces': faces})
    if '--draw' in sys.argv and faces:
        vis = rgb.copy()
        for x, y, _ in faces[0]['kp']:
            cv2.circle(vis, (int(x), int(y)), 1, (0, 255, 0), -1)
        cv2.imwrite(p.rsplit('.', 1)[0] + '_lm.png', cv2.cvtColor(vis, cv2.COLOR_RGB2BGR))
json.dump(res, open(out, 'w'))
print([(os.path.basename(r_['image']), len(r_['faces']), round(float(np.ptp(np.array(r_['faces'][0]['kp'])[:, 0])), 1) if r_['faces'] else 0) for r_ in res])
