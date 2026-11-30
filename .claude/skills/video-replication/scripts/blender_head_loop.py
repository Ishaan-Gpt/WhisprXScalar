"""Appearance loop for a fitted MPFB head, inside ONE Blender session (build once, render many): skin tint/brightness/contrast/
roughness, key + fill light, and hair colour are tuned by coordinate descent so landmark-defined regions (forehead, cheeks,
nose, chin, hair) match the reference in OKLab. Run after fit_face.py.
  blender -b -P blender_head_loop.py -- <cfg.json> <regions.json> <outdir>
regions.json: {"res":[w,h], "regions": {name: {"poly": [[x,y],...], "lab": [L,a,b], "w": weight}}}"""
import bpy, json, math, os, sys
import numpy as np
from mathutils import Vector
argv = sys.argv[sys.argv.index('--') + 1:]; cfgp, regp, outd = argv[0], argv[1], argv[2]; os.makedirs(outd, exist_ok=True)
cfg = json.load(open(cfgp)); RG = json.load(open(regp))
here = os.path.dirname(os.path.abspath(__file__))
# build with blender_head.py's code path, but stop before its render
src = open(os.path.join(here, 'blender_head.py'), encoding='utf8').read()
src = src[:src.index("sc.render.filepath = out if mode")]
src = src.replace("argv = sys.argv[sys.argv.index('--') + 1:]; mode, cfgp, out = argv[0], argv[1], argv[2]", 'pass').replace('cfg = json.load(open(cfgp))', 'pass')
mode, out = 'render', os.path.join(outd, 'x.png')
exec(compile(src, 'blender_head', 'exec'))
W_, H_ = RG['res']; sc.render.resolution_x, sc.render.resolution_y = W_, H_
try:
    sc.eevee.taa_render_samples = 16
except Exception:
    pass
skin_g = [n for n in h.data.materials[0].node_tree.nodes if n.type == 'GROUP'][0] if h.data.materials else None
print('LOOP skin group', skin_g.node_tree.name if skin_g else None, flush=True)
hair_mats = [m for m in bpy.data.materials if 'short' in m.name.lower() or 'hair' in m.name.lower() or 'afro' in m.name.lower()]
keyl = bpy.data.objects.get('l0'); fill = bpy.data.objects.get('l1'); wbg = sc.world.node_tree.nodes['Background']
masks = {}
yy, xx = np.mgrid[0:H_, 0:W_]
def poly_mask(poly):
    # even-odd ray casting in numpy (Blender's Python has no OpenCV)
    P_ = np.array(poly, float); x = xx + 0.5; y = yy + 0.5; inside = np.zeros((H_, W_), bool)
    for i in range(len(P_)):
        x1, y1 = P_[i]; x2, y2 = P_[(i + 1) % len(P_)]
        cond = ((y1 > y) != (y2 > y)) & (x < (x2 - x1) * (y - y1) / ((y2 - y1) if y2 != y1 else 1e-9) + x1)
        inside ^= cond
    return inside
for k, r in RG['regions'].items():
    masks[k] = poly_mask(r['poly'])
def srgb2lin(c): return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
M1 = np.array([[0.4122214708, 0.5363325363, 0.0514459929], [0.2119034982, 0.6806995451, 0.1073969566], [0.0883024619, 0.2817188376, 0.6299787005]])
M2 = np.array([[0.2104542553, 0.7936177850, -0.0040720468], [1.9779984951, -2.4285922050, 0.4505937099], [0.0259040371, 0.7827717662, -0.8086757660]])
oklab = lambda rgb: np.cbrt(srgb2lin(rgb) @ M1.T) @ M2.T
P = dict(tint_r=1.0, tint_g=0.75, tint_b=0.6, tint_s=0.0, bright=0.0, contrast=0.0, rough=0.6, key=cfg.get('key', 120.0), fill=cfg.get('fill_strength', 0.9),
         hair_v=0.15, key_az=0.5, key_el=0.35, mel=0.97, sss=0.35, pore=0.08, hairL=0.006, hairSpec=0.2, sk_r=0.42, sk_g=0.17, sk_b=0.085)
P.update(cfg.get('appearance', {}))
strand = bpy.data.materials.get('strands'); hcv = Vector(hc)
if RG.get('sky'):
    wt_ = sc.world.node_tree; sky = wt_.nodes.new('ShaderNodeBackground'); sky.inputs[0].default_value = list(RG['sky']) + [1]
    lp_ = wt_.nodes.new('ShaderNodeLightPath'); mx_ = wt_.nodes.new('ShaderNodeMixShader')
    wt_.links.new(lp_.outputs['Is Camera Ray'], mx_.inputs[0]); wt_.links.new(wbg.outputs[0], mx_.inputs[1]); wt_.links.new(sky.outputs[0], mx_.inputs[2]); wt_.links.new(mx_.outputs[0], wt_.nodes['World Output'].inputs[0])
def apply(P):
    cg = skin_g.node_tree.nodes.get('cgskin_rgb') if skin_g else None
    if cg:
        cg.outputs[0].default_value = (P['sk_r'], P['sk_g'], P['sk_b'], 1)
    if skin_g:
        gi = skin_g.inputs; gi['colorMixIn'].default_value = (P['tint_r'], P['tint_g'], P['tint_b'], 1); gi['colorMixInStrength'].default_value = P['tint_s']
        gi['SSS strength'].default_value = P.get('sss', 0.2); gi['Pore strength'].default_value = P.get('pore', 0.2); gi['Brightness'].default_value = P['bright']; gi['Contrast'].default_value = P['contrast']; gi['Roughness'].default_value = P['rough']; gi['Clearcoat'].default_value = 0.0
    if keyl:
        keyl.data.energy = P['key']; az, el = P['key_az'], P['key_el']
        keyl.location = hcv + 2.0 * Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)))
        keyl.rotation_euler = (hcv - keyl.location).to_track_quat('-Z', 'Y').to_euler()
    if strand:
        for n in strand.node_tree.nodes:
            if n.type == 'BSDF_HAIR_PRINCIPLED': n.inputs['Melanin'].default_value = P['mel']
            if n.type == 'BSDF_PRINCIPLED':
                n.inputs['Base Color'].default_value = (P['hairL'], P['hairL'] * 0.8, P['hairL'] * 0.7, 1); n.inputs['Specular IOR Level'].default_value = P['hairSpec']
    wbg.inputs[1].default_value = P['fill']
    for m in hair_mats:
        for n in m.node_tree.nodes:
            if n.type == 'MIX_RGB' and 'diffuse' in n.name.lower():
                n.blend_type = 'MULTIPLY'; n.inputs[0].default_value = 1.0; n.inputs[1].default_value = (P['hair_v'], P['hair_v'] * 0.82, P['hair_v'] * 0.72, 1)
def render():
    sc.render.filepath = os.path.join(outd, 'cur.png'); bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(sc.render.filepath, check_existing=False); a = np.array(im.pixels[:]).reshape(H_, W_, 4)[::-1, :, :3]; bpy.data.images.remove(im); return a
def score(P):
    apply(P); set_keys(P) if 'SHAPE' in globals() else None; a = render(); e = 0.0; per = {}
    if RG.get('id_port'):
        import socket as _so
        try:
            c_ = _so.create_connection(('127.0.0.1', RG['id_port']), timeout=60); c_.sendall(os.path.join(outd, 'cur.png').encode()); sim = json.loads(c_.recv(4096).decode())['sim']; c_.close()
        except Exception as ex_:
            sim = None
        per['id'] = None if sim is None else round(sim, 4); e += RG.get('w_id', 300) * (1 - (sim if sim is not None else 0.0))
    if 'REF' in globals() and REF is not None and CB and RG.get('w_ssim', 60) > 0:
        x0, y0, x1, y1 = CB; ga = a[y0:y1, x0:x1].mean(2); gr = REF[y0:y1, x0:x1].mean(2)
        s1 = ssim(ga, gr); s2 = ssim(grad(ga), grad(gr)); per['ssim'] = round(s1, 4); per['gssim'] = round(s2, 4); e += RG.get('w_ssim', 60) * (1 - s1) + RG.get('w_gssim', 60) * (1 - s2)
    for k, r in RG['regions'].items():
        m = masks[k]
        if m.sum() < 5: continue
        lab = oklab(np.clip(a[m].mean(0), 0, 1)); d = float(np.linalg.norm(lab - np.array(r['lab'])) * 100); per[k] = round(d, 2); e += r.get('w', 1.0) * d
    return e, per
REF = None
if RG.get('ref_png'):
    im_ = bpy.data.images.load(RG['ref_png']); REF = np.array(im_.pixels[:]).reshape(im_.size[1], im_.size[0], 4)[::-1, :, :3]; bpy.data.images.remove(im_)
CB = RG.get('crop')  # [x0, y0, x1, y1]
def gblur(a, s=1.5):
    k = np.exp(-0.5 * (np.arange(-4, 5) / s) ** 2); k /= k.sum()
    a = np.apply_along_axis(lambda r: np.convolve(r, k, 'same'), 0, a); return np.apply_along_axis(lambda r: np.convolve(r, k, 'same'), 1, a)
def ssim(a, b):
    C1, C2 = 0.01 ** 2, 0.03 ** 2; ma, mb = gblur(a), gblur(b); va = gblur(a * a) - ma * ma; vb = gblur(b * b) - mb * mb; cv = gblur(a * b) - ma * mb
    return float((((2 * ma * mb + C1) * (2 * cv + C2)) / ((ma * ma + mb * mb + C1) * (va + vb + C2))).mean())
def grad(a):
    gx = np.zeros_like(a); gy = np.zeros_like(a); gx[:, 1:-1] = a[:, 2:] - a[:, :-2]; gy[1:-1] = a[2:] - a[:-2]; return np.hypot(gx, gy)
SHAPE = {k: v for k, v in RG.get('shape_keys', {}).items()}
def set_keys(P):
    kb = h.data.shape_keys.key_blocks if h.data.shape_keys else {}
    for k in SHAPE:
        for nm in (k, 'x_' + k, 'fit_' + k):
            if nm in kb: kb[nm].value = P['sk_' + k]
for k, v in SHAPE.items():
    if not (h.data.shape_keys and (k in h.data.shape_keys.key_blocks or 'x_' + k in h.data.shape_keys.key_blocks)):
        p_ = TargetService.target_full_path(k) or os.path.join(os.path.dirname(TargetService.target_full_path('nose-base-up')), '..', 'expression', 'units', cfg.get('expr_race', 'african'), k + '.target.gz')
        if p_ and os.path.isfile(p_): TargetService.load_target(h, p_, weight=v, name=k)
    P['sk_' + k] = (cfg.get('targets', {}).get(k) or cfg.get('expression', {}).get(k) or v)
best, per = score(P); print('LOOP start', round(best, 2), per, flush=True)
steps = dict(tint_r=0.2, tint_g=0.2, tint_b=0.2, tint_s=0.25, bright=0.15, contrast=0.15, rough=0.15, key=40.0, fill=0.3, hair_v=0.08, key_az=0.5, key_el=0.3, mel=0.03, sss=0.15, pore=0.06, hairL=0.004, hairSpec=0.15, sk_r=0.06, sk_g=0.03, sk_b=0.02)
lims = dict(tint_r=(0, 1), tint_g=(0, 1), tint_b=(0, 1), tint_s=(0, 1), bright=(-1, 1), contrast=(-1, 1), rough=(0.2, 1), key=(5, 1500), fill=(0.05, 4), hair_v=(0.01, 1), key_az=(-2.5, 2.5), key_el=(-0.5, 1.4), mel=(0.7, 1.0), sss=(0.0, 1.0), pore=(0.0, 0.5), hairL=(0.0005, 0.05), hairSpec=(0.0, 0.6), sk_r=(0.02, 1.0), sk_g=(0.01, 1.0), sk_b=(0.005, 1.0))
for k in SHAPE:
    steps['sk_' + k] = 0.25; lims['sk_' + k] = (0.0, 1.0)
for it in range(cfg.get('loop_rounds', 4)):
    for k in steps:
        for sg in (1, -1):
            Q = dict(P); Q[k] = min(max(P[k] + sg * steps[k], lims[k][0]), lims[k][1])
            if Q[k] == P[k]: continue
            v, pv = score(Q)
            if v < best - 1e-3:
                P, best, per = Q, v, pv; break
    steps = {k: v * 0.55 for k, v in steps.items()}
    print('LOOP', it, round(best, 2), per, flush=True)
apply(P); sc.eevee.taa_render_samples = 64 if hasattr(sc.eevee, 'taa_render_samples') else None
sc.render.filepath = os.path.join(outd, 'final.png'); bpy.ops.render.render(write_still=True)
json.dump({'shape_keys': {k: P['sk_' + k] for k in SHAPE}, 'params': P, 'score': best, 'per_region': per}, open(os.path.join(outd, 'appearance.json'), 'w'), indent=1); print('LOOPDONE')
