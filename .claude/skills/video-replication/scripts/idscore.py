"""Face IDENTITY similarity (the likeness metric): FaceNet InceptionResnetV1 (VGGFace2) embeddings on CPU, faces aligned by
MediaPipe landmarks (eye centres + mouth centre -> fixed positions in a 160x160 crop). Cosine similarity: frames of the same
person score high, different people well below. Loads the network file directly, so torchvision is not needed.
usage: idscore.py <ref.png> <img1.png> [img2.png ...]   -> cosine similarity of each image to the reference
       idscore.py --serve <port>                          -> tiny TCP server: send an image path, get the score vs --ref
lib:   embed(rgb) -> 512-d unit vector or None"""
import importlib.util, os, sys, json, socket, numpy as np, cv2, torch
import mediapipe as mp
from mediapipe.tasks import python as mpt
from mediapipe.tasks.python import vision

pkg = importlib.util.find_spec('facenet_pytorch').submodule_search_locations[0]
spec = importlib.util.spec_from_file_location('irv1', os.path.join(pkg, 'models', 'inception_resnet_v1.py'))
src = open(spec.origin, encoding='utf8').read().replace('from .utils.download import download_url_to_file', 'from torch.hub import download_url_to_file')
mod = type(sys)('irv1'); mod.__file__ = spec.origin; exec(compile(src, spec.origin, 'exec'), mod.__dict__)
NET = mod.InceptionResnetV1(pretrained='vggface2').eval()
MODELS = os.environ.get('VR_MODELS', os.path.join(os.environ.get('TEMP', '.'), 'vr-test', 'models'))
DET = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(base_options=mpt.BaseOptions(model_asset_path=os.path.join(MODELS, 'face_landmarker.task')), num_faces=2))
DST = np.float32([[54.7, 66.5], [105.3, 66.5], [80.0, 118.0]])  # left eye, right eye, mouth centre in the 160 crop


def align(rgb):
    H, W = rgb.shape[:2]; r = DET.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb)))
    if not r.face_landmarks:
        return None
    lm = np.array([[p.x * W, p.y * H] for p in max(r.face_landmarks, key=lambda f: max(p.x for p in f) - min(p.x for p in f))])
    le = lm[[33, 133]].mean(0); re = lm[[362, 263]].mean(0); mo = lm[[61, 291]].mean(0)
    src_ = np.float32([le, re, mo]) if le[0] < re[0] else np.float32([re, le, mo])
    M = cv2.getAffineTransform(src_, DST); return cv2.warpAffine(rgb, M, (160, 160), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT)


@torch.no_grad()
def embed(rgb):
    a = align(rgb)
    if a is None:
        return None
    x = torch.tensor((a.astype(np.float32) - 127.5) / 128.0).permute(2, 0, 1)[None]
    e = NET(x)[0].numpy(); return e / np.linalg.norm(e)


def load(p):
    return cv2.cvtColor(cv2.imread(p), cv2.COLOR_BGR2RGB)


if __name__ == '__main__':
    if sys.argv[1] == '--serve':
        port = int(sys.argv[2]); ref = embed(load(sys.argv[sys.argv.index('--ref') + 1]))
        s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); s.bind(('127.0.0.1', port)); s.listen(4); print('IDSERVE ready', flush=True)
        while True:
            c, _ = s.accept(); p = c.recv(4096).decode().strip()
            if p == 'QUIT':
                c.close(); break
            e = embed(load(p)); c.sendall(json.dumps({'sim': None if e is None else float(e @ ref)}).encode()); c.close()
    else:
        ref = embed(load(sys.argv[1]))
        for p in sys.argv[2:]:
            e = embed(load(p)); print(os.path.basename(os.path.dirname(p)) + '/' + os.path.basename(p), 'identity similarity', None if e is None else round(float(e @ ref), 4))
