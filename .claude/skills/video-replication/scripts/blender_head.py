"""MPFB head toolkit (Blender, background). Modes:
  basis  <cfg.json> <outdir> : build the human from cfg (macro, skin, eyes, brows), render a frontal head image for landmark
                               correspondence, export head vertex coords (world), camera, and every face target's per-vertex
                               delta (loaded at weight 1 and read back, so MPFB's own conventions are exact) -> basis.npz
  render <cfg.json> <out.png>: build with cfg['targets'] weights applied (+ optional 'cam' dict) and render
cfg: {"macro": {...}, "skin": "...", "targets_dirs": ["nose","mouth",...], "res": 720, "lens": 85, "dist": 1.4}"""
import bpy, json, math, os, sys, glob
import numpy as np
from mathutils import Vector
argv = sys.argv[sys.argv.index('--') + 1:]; mode, cfgp, out = argv[0], argv[1], argv[2]
cfg = json.load(open(cfgp))
from bl_ext.user_default.mpfb.services.humanservice import HumanService
from bl_ext.user_default.mpfb.services.targetservice import TargetService
from bl_ext.user_default.mpfb.services.locationservice import LocationService
UD = LocationService.get_user_data(); SYS = LocationService.get_mpfb_data('targets') if hasattr(LocationService, 'get_mpfb_data') else None
sc = bpy.context.scene
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)
h = HumanService.create_human(macro_detail_dict=cfg['macro']); h.name = 'head.body'
skin = cfg.get('skin', 'young_caucasian_male')
HumanService.set_character_skin(os.path.join(UD, 'skins', skin, skin + '.mhmat'), h, skin_type=cfg.get('skin_type', 'ENHANCED_SSS'))
for typ, rel in [('Eyes', 'eyes/high-poly/high-poly.mhclo'), ('Eyebrows', 'eyebrows/%s/%s.mhclo' % (cfg.get('brows', 'eyebrow010'), cfg.get('brows', 'eyebrow010'))),
                 ('Eyelashes', 'eyelashes/eyelashes01/eyelashes01.mhclo')] + ([('Hair', 'hair/%s/%s.mhclo' % (cfg['hair'], cfg['hair']))] if cfg.get('hair') else []):
    p_ = os.path.join(UD, *rel.split('/'))
    if os.path.isfile(p_):
        HumanService.add_mhclo_asset(p_, h, asset_type=typ, subdiv_levels=1, material_type='MAKESKIN')
tdir = os.path.join(os.path.dirname(os.path.dirname(TargetService.target_full_path('nose-base-up') or '')), '') if TargetService.target_full_path('nose-base-up') else None


def target_path(name):
    p_ = TargetService.target_full_path(name)
    return p_


if cfg.get('photofit_npz'):
    PF = np.load(cfg['photofit_npz'])
    if not h.data.shape_keys: h.shape_key_add(name='Basis', from_mix=False)
    sk = h.shape_key_add(name='photofit', from_mix=False); co = np.empty(len(h.data.vertices) * 3); sk.data.foreach_get('co', co); co = co.reshape(-1, 3)
    Mi = np.linalg.inv(np.array(h.matrix_world)[:3, :3]); co[PF['ids']] += PF['offsets'] @ Mi.T; sk.data.foreach_set('co', co.ravel()); sk.value = 1.0
for name, w in cfg.get('expression', {}).items():
    p_ = os.path.join(os.path.dirname(TargetService.target_full_path('nose-base-up')), '..', 'expression', 'units', cfg.get('expr_race', 'african'), name + '.target.gz')
    if os.path.isfile(p_):
        TargetService.load_target(h, p_, weight=w, name='x_' + name)
for name, w in cfg.get('targets', {}).items():
    p_ = target_path(name)
    if p_:
        TargetService.load_target(h, p_, weight=w, name=name)


try:
    HumanService.refit(h)  # proxies (eyes, brows, lashes, clothes) were fitted to the head BEFORE the fitted shape: refit them
    print('REFIT ok')
except Exception as ex_:
    print('REFIT failed', ex_)
for o_ in bpy.data.objects:  # proxies with alpha textures: dithered so EEVEE shows them
    if o_.type == 'MESH' and any(k in o_.name.lower() for k in ('brow', 'lash')):
        for m_ in o_.data.materials:
            if m_ and hasattr(m_, 'surface_render_method'): m_.surface_render_method = 'DITHERED'


def coords(obj):
    dg = bpy.context.evaluated_depsgraph_get(); ev = obj.evaluated_get(dg); me = ev.to_mesh()
    a = np.empty(len(me.vertices) * 3); me.vertices.foreach_get('co', a); ev.to_mesh_clear()
    M = np.array(obj.matrix_world); a = a.reshape(-1, 3); return a @ M[:3, :3].T + M[:3, 3]


V0 = coords(h)
if mode == 'mesh':
    # raw basemesh with shape keys, no modifiers: vertex indices stay MPFB's, so offsets can come back as a shape key
    for m_ in h.modifiers: m_.show_viewport = False
    dg = bpy.context.evaluated_depsgraph_get(); ev = h.evaluated_get(dg); me = ev.to_mesh()
    Vall = np.empty(len(me.vertices) * 3); me.vertices.foreach_get('co', Vall); Vall = Vall.reshape(-1, 3) @ np.array(h.matrix_world)[:3, :3].T + np.array(h.matrix_world)[:3, 3]
    me.calc_loop_triangles(); tris = np.empty(len(me.loop_triangles) * 3, np.int64); me.loop_triangles.foreach_get('vertices', tris); tris = tris.reshape(-1, 3)
    body = set()
    vg = h.vertex_groups.get('body')
    if vg:
        for v in me.vertices:
            for g_ in v.groups:
                if g_.group == vg.index and g_.weight > 0.5: body.add(v.index)
    ev.to_mesh_clear()
    for m_ in h.modifiers: m_.show_viewport = True
    MESH_OUT = dict(V=Vall, tris=tris, body=np.array(sorted(body)))
if cfg.get('proc_hair'):
    # procedural strand hair: scalp = vertices above the hairline (fitted landmark 10 height) and above the ears behind it
    PH = cfg['proc_hair']; me = h.data; Vw = V0
    zt_ = Vw[:, 2].max(); hair_z = PH.get('hairline_z', zt_ + PH.get('hairline_off', -0.075)); front_y = Vw[Vw[:, 2] > zt_ - 0.3, 1].min()
    ear_z = PH.get('side_z', zt_ - 0.12)
    vg_d = h.vertex_groups.new(name='hair_density'); vg_l = h.vertex_groups.new(name='hair_length')
    for i, (x, y, z) in enumerate(Vw):
        if z < ear_z or z < zt_ - 0.30:
            continue
        frontness = (y - front_y)  # 0 at the face front, grows toward the back
        if z < hair_z and frontness < 0.07:
            continue  # the face
        top = min(1.0, max(0.0, (z - (zt_ - 0.06)) / 0.05))  # 1 on the crown, 0 on the sides
        if z < zt_ + PH.get('side_cut', -0.10) and abs(x - Vw[:, 0].mean()) > PH.get('side_x', 0.055):
            continue  # temples/ears: skin fade, no strands
        vg_d.add([i], PH.get('side_density', 0.45) + (1 - PH.get('side_density', 0.45)) * top, 'REPLACE')
        vg_l.add([i], PH.get('side_length', 0.35) + (1 - PH.get('side_length', 0.35)) * top, 'REPLACE')
    ps_mod = h.modifiers.new('hair', 'PARTICLE_SYSTEM'); pset = h.particle_systems[-1].settings
    pset.type = 'HAIR'; pset.count = PH.get('count', 6000); pset.hair_length = PH.get('length', 0.035); pset.use_advanced_hair = True
    pset.child_type = 'INTERPOLATED'; pset.child_percent = PH.get('children', 12); pset.rendered_child_count = PH.get('children', 12)
    pset.kink = 'CURL'; pset.kink_amplitude = PH.get('kink_amp', 0.004); pset.kink_frequency = PH.get('kink_freq', 6.0); pset.kink_shape = 0.0
    print('HAIRDEFAULTS normal', pset.normal_factor, 'align', tuple(pset.object_align_factor))
    if 'align' in PH: pset.object_align_factor = PH['align']
    if 'normal' in PH: pset.normal_factor = PH['normal']
    pset.roughness_endpoint = PH.get('rough_end', 0.0); pset.clump_shape = PH.get('clump_shape', 0.0)
    if PH.get('kink', 'CURL') == 'NO': pset.kink = 'NO'
    pset.roughness_1 = PH.get('rough', 0.004); pset.roughness_2 = PH.get('rough2', 0.003); pset.clump_factor = PH.get('clump', 0.3)
    pset.root_radius = PH.get('root_mm', 0.06) / 1000 * 1000 if False else 1.0; pset.radius_scale = PH.get('radius', 0.0009); pset.root_radius = PH.get('root', 1.0); pset.tip_radius = PH.get('tip', 0.0)
    ps = h.particle_systems[-1]; ps.vertex_group_density = 'hair_density'; ps.vertex_group_length = 'hair_length'
    hm = bpy.data.materials.new('strands'); hm.use_nodes = True; nt_ = hm.node_tree; out_ = nt_.nodes['Material Output']
    for n in list(nt_.nodes):
        if n.type == 'BSDF_PRINCIPLED': nt_.nodes.remove(n)
    if PH.get('hair_hex'):
        hb = nt_.nodes.new('ShaderNodeBsdfPrincipled'); hb.inputs['Base Color'].default_value = [((int(PH['hair_hex'][i:i + 2], 16) / 255 + 0.055) / 1.055) ** 2.4 for i in (1, 3, 5)] + [1]
        hb.inputs['Roughness'].default_value = PH.get('hair_rough', 0.5)
        nt_.links.new(hb.outputs[0], out_.inputs['Surface']); h.data.materials.append(hm); pset.material = len(h.data.materials); hb = None
    else:
        hb = nt_.nodes.new('ShaderNodeBsdfHairPrincipled'); hb.parametrization = 'MELANIN'
    if hb is not None:
        hb.inputs['Melanin'].default_value = PH.get('melanin', 0.92); hb.inputs['Melanin Redness'].default_value = PH.get('redness', 0.5); hb.inputs['Roughness'].default_value = PH.get('hair_rough', 0.45)
        nt_.links.new(hb.outputs[0], out_.inputs['Surface']); h.data.materials.append(hm); pset.material = len(h.data.materials)
    # hide the MPFB hair proxy if both were requested
head_ids = np.nonzero(V0[:, 2] > V0[:, 2].max() - cfg.get('head_h', 0.30))[0]
# camera: frontal on the face (MPFB faces -Y)
hc = V0[head_ids].mean(0); face_c = Vector((hc[0], V0[head_ids, 1].min(), hc[2] - 0.02))
cd = bpy.data.cameras.new('c'); cd.lens = cfg.get('lens', 85); cd.sensor_fit = 'VERTICAL'; cd.sensor_height = 24
cam = bpy.data.objects.new('c', cd); sc.collection.objects.link(cam); sc.camera = cam
cc = cfg.get('cam')
if cc:
    cam.location = cc['loc']; cam.rotation_euler = cc['rot']; cd.lens = cc.get('lens', cd.lens)
else:
    cam.location = face_c + Vector((0, -cfg.get('dist', 1.4), 0)); cam.rotation_euler = (math.pi / 2, 0, 0)
R = cfg.get('res', 720); sc.render.resolution_x = cfg.get('res_x', R); sc.render.resolution_y = cfg.get('res_y', R); sc.render.resolution_percentage = 100
sc.render.engine = cfg.get('engine', 'BLENDER_EEVEE'); sc.view_settings.view_transform = 'Standard'
w = bpy.data.worlds.new('W'); sc.world = w; w.use_nodes = True; w.node_tree.nodes['Background'].inputs[0].default_value = list(cfg.get('world', (0.55, 0.62, 0.7))) + [1]
w.node_tree.nodes['Background'].inputs[1].default_value = cfg.get('world_strength', 1.0)
for k, (loc, en, sz) in enumerate(cfg.get('lights', [[(0.6, -1.2, 1.9), 120, 1.5], [(-0.8, -1.0, 1.6), 50, 2.0]])):
    ld = bpy.data.lights.new('l%d' % k, 'AREA'); ld.energy = en; ld.size = sz; lo = bpy.data.objects.new('l%d' % k, ld); sc.collection.objects.link(lo); lo.location = loc
    lo.rotation_euler = (Vector(hc) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
if cfg.get('sky'):
    wt_ = w.node_tree; sky = wt_.nodes.new('ShaderNodeBackground'); sky.inputs[0].default_value = list(cfg['sky']) + [1]
    lp_ = wt_.nodes.new('ShaderNodeLightPath'); mx_ = wt_.nodes.new('ShaderNodeMixShader'); bg_ = wt_.nodes['Background']
    wt_.links.new(lp_.outputs['Is Camera Ray'], mx_.inputs[0]); wt_.links.new(bg_.outputs[0], mx_.inputs[1]); wt_.links.new(sky.outputs[0], mx_.inputs[2]); wt_.links.new(mx_.outputs[0], wt_.nodes['World Output'].inputs[0])
EY = cfg.get('eyes_look')
if EY:
    eye_mats = {m_ for o_ in bpy.data.objects if o_.type == 'MESH' and ('high-poly' in o_.name.lower() or 'eye' in o_.name.lower()) and 'brow' not in o_.name.lower() and 'lash' not in o_.name.lower() for m_ in o_.data.materials if m_}
    print('EYEMATS', [m_.name for m_ in eye_mats])
    for m_ in eye_mats:
        if m_.use_nodes:
            for n in m_.node_tree.nodes:
                if n.type == 'BSDF_PRINCIPLED':
                    lk = [l for l in m_.node_tree.links if l.to_node == n and l.to_socket.name == 'Base Color']
                    if lk:
                        mixn = m_.node_tree.nodes.new('ShaderNodeMix'); mixn.data_type = 'RGBA'; mixn.blend_type = 'MULTIPLY'; mixn.inputs['Factor'].default_value = 1.0
                        mixn.inputs[7].default_value = list(EY.get('mult', (0.62, 0.55, 0.5))) + [1]
                        m_.node_tree.links.new(lk[0].from_socket, mixn.inputs[6]); m_.node_tree.links.new(mixn.outputs[2], n.inputs['Base Color'])
CS = cfg.get('cg_skin')
SKINMAT = h.data.materials[0] if h.data.materials else None
print('SKINMAT', SKINMAT.name if SKINMAT else None)
if CS and SKINMAT:
    # smooth CG skin (Zack-D-like): measured base colour, subsurface, fine bump; replaces the photo texture inside the skin group
    g_ = [n for n in SKINMAT.node_tree.nodes if n.type == 'GROUP'][0]; gt = g_.node_tree
    tex = gt.nodes.get('DiffuseTexture'); pr = [n for n in gt.nodes if n.type == 'BSDF_PRINCIPLED'][0]
    lin_ = lambda h_: [((int(h_[i:i + 2], 16) / 255 + 0.055) / 1.055) ** 2.4 for i in (1, 3, 5)]
    rgb = gt.nodes.new('ShaderNodeRGB'); rgb.name = 'cgskin_rgb'; rgb.outputs[0].default_value = lin_(CS['hex']) + [1]
    nz = gt.nodes.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = CS.get('noise_scale', 180.0); nz.inputs['Detail'].default_value = 3
    mixc = gt.nodes.new('ShaderNodeMix'); mixc.data_type = 'RGBA'; mixc.blend_type = 'OVERLAY'; mixc.inputs['Factor'].default_value = CS.get('mottle', 0.08)
    gt.links.new(rgb.outputs[0], mixc.inputs[6]); gt.links.new(nz.outputs['Color'], mixc.inputs[7])
    for l_ in list(gt.links):
        if l_.to_node == pr and l_.to_socket.name in ('Base Color',):
            gt.links.remove(l_)
    gt.links.new(mixc.outputs[2], pr.inputs['Base Color'])
    try:
        pr.inputs['Subsurface Weight'].default_value = CS.get('sss', 0.25); pr.inputs['Subsurface Radius'].default_value = (1.0, 0.35, 0.2)
    except Exception:
        pass
A_ = cfg.get('appearance')
if A_:
    sg = [n for n in SKINMAT.node_tree.nodes if n.type == 'GROUP'][0] if SKINMAT else None
    if sg:
        sg.inputs['colorMixIn'].default_value = (A_['tint_r'], A_['tint_g'], A_['tint_b'], 1); sg.inputs['colorMixInStrength'].default_value = A_['tint_s']
        sg.inputs['SSS strength'].default_value = A_.get('sss', 0.2); sg.inputs['Pore strength'].default_value = A_.get('pore', 0.2)
        sg.inputs['Brightness'].default_value = A_['bright']; sg.inputs['Contrast'].default_value = A_['contrast']; sg.inputs['Roughness'].default_value = A_['rough']; sg.inputs['Clearcoat'].default_value = 0.0
    kl = bpy.data.objects.get('l0')
    if kl:
        kl.data.energy = A_['key']; az, el = A_.get('key_az', 0.5), A_.get('key_el', 0.35)
        kl.location = Vector(hc) + 2.0 * Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el))); kl.rotation_euler = (Vector(hc) - kl.location).to_track_quat('-Z', 'Y').to_euler()
    w.node_tree.nodes['Background'].inputs[1].default_value = A_['fill']
    sm_ = bpy.data.materials.get('strands')
    if sm_:
        for n in sm_.node_tree.nodes:
            if n.type == 'BSDF_HAIR_PRINCIPLED': n.inputs['Melanin'].default_value = A_.get('mel', 0.97)
sc.render.filepath = out if mode == 'render' else os.path.join(out, 'head_front.png')
bpy.ops.render.render(write_still=True)
if mode == 'mesh':
    f_px = cd.lens / cd.sensor_height * sc.render.resolution_y
    np.savez_compressed(out.replace('.png', '.npz'), cam_world=np.array(cam.matrix_world), f_px=f_px, res=np.array([sc.render.resolution_x, sc.render.resolution_y]), **MESH_OUT)
    print('MESH', len(MESH_OUT['V']), 'verts', len(MESH_OUT['tris']), 'tris, body', len(MESH_OUT['body']))
if mode == 'basis':
    os.makedirs(out, exist_ok=True)
    # camera intrinsics/extrinsics for projecting vertices
    f_px = cd.lens / cd.sensor_height * sc.render.resolution_y
    Mc = np.array(cam.matrix_world)
    names, deltas = [], []
    for d in cfg.get('targets_dirs', ['head', 'forehead', 'eyebrows', 'eyes', 'nose', 'mouth', 'cheek', 'chin', 'ears', 'neck']):
        for p_ in sorted(glob.glob(os.path.join(os.path.dirname(TargetService.target_full_path('nose-base-up')), '..', d, '*.target.gz'))):
            nm = os.path.basename(p_).replace('.target.gz', '')
            TargetService.load_target(h, p_, weight=1.0, name='fit_' + nm)
            V1 = coords(h); TargetService.set_target_value(h, 'fit_' + nm, 0.0, delete_target_on_zero=True)
            dv = (V1 - V0)[head_ids]
            if np.abs(dv).max() > 1e-6:
                names.append(nm); deltas.append(dv.astype(np.float32))
    expr_dirs = [d for d in cfg.get('targets_dirs', []) if d.startswith('expression')]
    expr_names = [os.path.basename(p_).replace('.target.gz', '') for d in expr_dirs for p_ in glob.glob(os.path.join(os.path.dirname(TargetService.target_full_path('nose-base-up')), '..', d, '*.target.gz'))]
    np.savez_compressed(os.path.join(out, 'basis.npz'), expr_names=np.array(expr_names), V0=V0[head_ids].astype(np.float32), head_ids=head_ids, deltas=np.array(deltas), names=np.array(names),
                        cam_world=Mc, f_px=f_px, res=np.array([sc.render.resolution_x, sc.render.resolution_y]))
    print('BASIS', len(names), 'targets on', len(head_ids), 'head verts')
print('DONE')
