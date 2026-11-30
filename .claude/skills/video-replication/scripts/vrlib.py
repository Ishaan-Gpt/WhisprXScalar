"""Shared helpers: OKLab/OKLCH, SSIM, io. Needs numpy, opencv-python, Pillow, scipy, scikit-learn (no GPU)."""
import json, math, numpy as np, cv2

def srgb2lin(c): c = np.asarray(c, np.float64); return np.where(c <= 0.04045, c/12.92, ((c+0.055)/1.055)**2.4)
def lin2srgb(c): c = np.clip(c, 0, 1); return np.where(c <= 0.0031308, c*12.92, 1.055*c**(1/2.4)-0.055)
_M1 = np.array([[0.4122214708,0.5363325363,0.0514459929],[0.2119034982,0.6806995451,0.1073969566],[0.0883024619,0.2817188376,0.6299787005]])
_M2 = np.array([[0.2104542553,0.7936177850,-0.0040720468],[1.9779984951,-2.4285922050,0.4505937099],[0.0259040371,0.7827717662,-0.8086757660]])
def rgb2oklab(rgb01):
    """rgb01: (...,3) sRGB 0..1 -> OKLab (...,3)"""
    l = srgb2lin(rgb01) @ _M1.T
    return np.cbrt(l) @ _M2.T
def oklab2rgb(lab):
    lms = (np.asarray(lab, np.float64) @ np.linalg.inv(_M2).T) ** 3
    return lin2srgb(lms @ np.linalg.inv(_M1).T)
def oklab2oklch(lab):
    L, a, b = lab[..., 0], lab[..., 1], lab[..., 2]
    return np.stack([L, np.hypot(a, b), (np.degrees(np.arctan2(b, a)) % 360)], -1)
def oklch2oklab(lch):
    L, C, h = lch[..., 0], lch[..., 1], np.radians(lch[..., 2])
    return np.stack([L, C*np.cos(h), C*np.sin(h)], -1)
def hexof(rgb01): r = np.clip(np.round(np.asarray(rgb01)*255), 0, 255).astype(int); return '#%02X%02X%02X' % tuple(r)
def read_rgb(p):
    im = cv2.imread(str(p), cv2.IMREAD_COLOR)
    if im is None: raise SystemExit(f'cannot read {p}')
    return cv2.cvtColor(im, cv2.COLOR_BGR2RGB)
def write_rgb(p, rgb): cv2.imwrite(str(p), cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
def img_lab(rgb8): return rgb2oklab(rgb8.astype(np.float64)/255)
def ssim_map(a, b):
    """Gaussian SSIM (11x11, sigma 1.5), a,b float 0..255 gray; returns the map."""
    a = a.astype(np.float64); b = b.astype(np.float64); C1, C2 = (0.01*255)**2, (0.03*255)**2
    g = lambda x: cv2.GaussianBlur(x, (11, 11), 1.5)
    ma, mb = g(a), g(b); saa = g(a*a)-ma*ma; sbb = g(b*b)-mb*mb; sab = g(a*b)-ma*mb
    return ((2*ma*mb+C1)*(2*sab+C2))/((ma*ma+mb*mb+C1)*(saa+sbb+C2))
def gray(rgb8): return cv2.cvtColor(rgb8, cv2.COLOR_RGB2GRAY)
def jdump(o, p):
    with open(p, 'w', encoding='utf8') as f: json.dump(o, f, indent=1, default=lambda x: x.tolist() if hasattr(x, 'tolist') else float(x))
def jload(p):
    with open(p, encoding='utf8') as f: return json.load(f)
