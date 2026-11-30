"""Round builder for a multi-shot replication (here the Zack D. butter Short, frames 0-359): measured set (blender_set.py) +
extra set pieces + props + MPFB people with keyed poses / procedural run cycles + floating counter text + keyed camera, then
renders every frame. Everything comes from spec.json (written by plan12.py from measurements).
  blender -b -P blender_scene12.py -- <spec.json> <outdir>"""
import bpy, json, math, os, sys
from mathutils import Vector, Euler, Matrix
argv = sys.argv[sys.argv.index('--') + 1:]; SP = json.load(open(argv[0])); OUT = argv[1]; os.makedirs(OUT, exist_ok=True)
HERE = os.path.dirname(os.path.abspath(__file__))
P = json.load(open(SP['set_params'])); P['size'] = SP['size']
src = open(os.path.join(HERE, 'blender_set.py'), encoding='utf8').read()
src = src[:src.index("if 'person' in P:")]
src = src.replace("argv = sys.argv[sys.argv.index('--') + 1:]\nP = json.load(open(argv[0])); out = argv[1]", "out = os.path.join(OUT, 'x.png')")
src = src.replace("engine = argv[argv.index('--engine') + 1] if '--engine' in argv else 'BLENDER_EEVEE'", "engine = 'BLENDER_EEVEE'")
src = src.replace("samples = int(argv[argv.index('--samples') + 1]) if '--samples' in argv else 32", "samples = SP.get('samples', 12)")
exec(compile(src, 'blender_set', 'exec'))
lin = lambda c: c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
HX = lambda h: [lin(int(h[i:i + 2], 16) / 255) for i in (1, 3, 5)] + [1]
sc.render.fps = 30; sc.frame_start, sc.frame_end = SP['frames'][0], SP['frames'][1]
try:
    sc.render.use_motion_blur = True; sc.render.motion_blur_shutter = 0.5
except Exception:
    pass


def box(name, loc, size, colour, rough=0.8, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc, rotation=rot); o = bpy.context.object; o.name = name; o.scale = size
    o.data.materials.append(mat(name, HX(colour), rough)); return o


def cyl(name, loc, r, depth, colour, rough=0.4, rot=(0, 0, 0), verts=32):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=depth, location=loc, rotation=rot); o = bpy.context.object; o.name = name
    bpy.ops.object.shade_smooth(); o.data.materials.append(mat(name, HX(colour), rough)); return o


# ---- extra set: grandstand, poles, cones, props ----
for g in SP.get('stands', []):
    for k in range(g['steps']):
        box('stand%d' % k, (g['x'], g['y'] - k * 0.8, g['z0'] + k * 0.45), (g['len'], 0.8, 0.45 + k * 0.0), g['hex'], rot=(0, 0, g.get('rot', 0)))
    box('roof', (g['x'], g['y'] - g['steps'] * 0.4, g['z0'] + g['steps'] * 0.45 + 2.5), (g['len'], g['steps'] * 0.8 + 1.5, 0.15), g.get('roof_hex', '#5A5E66'), rot=(0, 0, g.get('rot', 0)))
for p in SP.get('poles', []):
    cyl('pole', (p[0], p[1], 6), 0.08, 12, '#B8BCC2', 0.5)
for c in SP.get('cones', []):
    bpy.ops.mesh.primitive_cone_add(vertices=24, radius1=0.12, radius2=0.015, depth=0.3, location=(c[0], c[1], 0.15)); o = bpy.context.object; o.data.materials.append(mat('cone', HX('#E86A1C'), 0.6))
for b in SP.get('batons', []):
    cyl('kidbaton', b['loc'], P['baton']['radius'], P['baton']['height'], b['hex'], 0.3, rot=b.get('rot', (0, 0, 0)))
# carton (box + gable), cream stream, cream disc, cork
props = {}
if 'carton' in SP:
    C = SP['carton']; props['carton'] = box('carton', C['keys'][0]['loc'], (C['w'], C['d'], C['h']), C['hex'], 0.5)
    for k in C['keys']:
        props['carton'].location = k['loc']; props['carton'].rotation_euler = k['rot']
        props['carton'].keyframe_insert('location', frame=k['f']); props['carton'].keyframe_insert('rotation_euler', frame=k['f'])
if 'stream' in SP:
    S = SP['stream']; crv = bpy.data.curves.new('stream', 'CURVE'); crv.dimensions = '3D'; crv.bevel_depth = S['r']; sp_ = crv.splines.new('POLY'); sp_.points.add(1)
    sp_.points[0].co = list(S['a']) + [1]; sp_.points[1].co = list(S['b']) + [1]
    so_ = bpy.data.objects.new('stream', crv); sc.collection.objects.link(so_); so_.data.materials.append(mat('cream', HX('#F4F1EA'), 0.25))
    for f_, vis in S['visible']:
        so_.hide_render = not vis; so_.keyframe_insert('hide_render', frame=f_)
B_ = P['baton']; top_ = Vector(B_['base']) + Vector((0, 0, B_['height']))
if SP.get('cream_in_baton'):
    d_ = cyl('cream_disc', top_ - Vector((0, 0, 0.012)), B_['radius'] * 0.86, 0.004, '#F2EEE6', 0.3)
    for f_, vis in SP['cream_in_baton']:
        d_.hide_render = not vis; d_.keyframe_insert('hide_render', frame=f_)
if 'cork' in SP:
    K = SP['cork']; ck = cyl('cork', K['keys'][0]['loc'], B_['radius'] * 1.02, 0.03, '#C8A57A', 0.8)
    for k in K['keys']:
        ck.location = k['loc']; ck.keyframe_insert('location', frame=k['f'])
# ---- floating counter text ----
TXT = None
if 'counter' in SP:
    T_ = SP['counter']; td = bpy.data.curves.new('counter', 'FONT'); td.body = T_['values'][0][1]; td.extrude = 0.06; td.bevel_depth = 0.01; td.align_x = 'CENTER'; td.size = T_['size']
    TXT = bpy.data.objects.new('counter', td); sc.collection.objects.link(TXT); TXT.location = T_['loc']; TXT.rotation_euler = T_['rot']
    TXT.data.materials.append(mat('counter', HX(T_['hex']), 0.35))
# ---- people ----
sys.path.insert(0, r"C:\Ishaan GPT\hackthons\moovi\docs\agents\story\avatar-ishaan")
import addon_utils; addon_utils.enable('rigify', default_set=True, persistent=False)
from bl_ext.user_default.mpfb.services.humanservice import HumanService
from bl_ext.user_default.mpfb.services.rigservice import RigService
from bl_ext.user_default.mpfb.services.locationservice import LocationService
import poses
UD = LocationService.get_user_data(); RIGS = {}


def make_person(pp):
    macro = {'gender': pp['gender'], 'age': pp['age'], 'muscle': 0.5, 'weight': pp.get('weight', 0.5), 'proportions': 0.75, 'height': pp.get('height', 0.5),
             'cupsize': 0.5, 'firmness': 0.5, 'race': pp['race']}
    h = HumanService.create_human(macro_detail_dict=macro); h.name = pp['id'] + '.body'
    sk = pp.get('skin', 'young_caucasian_male')
    HumanService.set_character_skin(os.path.join(UD, 'skins', sk, sk + '.mhmat'), h, skin_type='ENHANCED_SSS')
    meta = HumanService.add_builtin_rig(h, 'rigify.human', import_weights=True); rig = RigService.generate_rigify_rig(meta, name=pp['id'] + '.rig', meta_rig_action='hide')
    parts = [('Eyes', 'eyes/high-poly/high-poly.mhclo'), ('Eyebrows', 'eyebrows/eyebrow010/eyebrow010.mhclo'), ('Eyelashes', 'eyelashes/eyelashes01/eyelashes01.mhclo')]
    if pp.get('hair'): parts.append(('Hair', 'hair/%s/%s.mhclo' % (pp['hair'], pp['hair'])))
    for c_ in pp.get('clothes', []): parts.append(('Clothes', 'clothes/%s/%s.mhclo' % (c_, c_)))
    for typ, rel in parts:
        p_ = os.path.join(UD, *rel.split('/'))
        if os.path.isfile(p_): HumanService.add_mhclo_asset(p_, h, asset_type=typ, subdiv_levels=0, material_type='MAKESKIN')
    for o in [h] + [c for c in rig.children_recursive if c.type == 'MESH']:
        arms = [mm for mm in o.modifiers if mm.type == 'ARMATURE']
        for mm in arms[1:]: o.modifiers.remove(mm)
        for mm in arms[:1]: mm.object = rig
    rig.data.pose_position = 'POSE'; poses.relaxed(rig)
    # colours: clothes by part name -> measured hex; hair tint
    for c in rig.children_recursive:
        if c.type != 'MESH': continue
        key = next((k for k in pp.get('colours', {}) if k in c.name.lower()), None)
        if key:
            for ms in c.data.materials:
                if ms and ms.use_nodes:
                    for n in ms.node_tree.nodes:
                        if n.type == 'BSDF_PRINCIPLED':
                            for l in list(ms.node_tree.links):
                                if l.to_node == n and l.to_socket.name == 'Base Color': ms.node_tree.links.remove(l)
                            n.inputs['Base Color'].default_value = HX(pp['colours'][key]); n.inputs['Roughness'].default_value = 0.6
    s_ = pp.get('scale', 1.0); rig.scale = (s_, s_, s_); rig.location = pp['loc']; rig.rotation_euler = (0, 0, pp['yaw']); bpy.context.view_layer.update()
    return rig


def key_pose(rig, f):
    for pb in rig.pose.bones:
        if pb.name.endswith(('_fk.L', '_fk.R')) or pb.name in ('head', 'neck', 'torso', 'chest', 'spine_fk.001'):
            try:
                pb.keyframe_insert('rotation_quaternion', frame=f)
            except Exception:
                pass


def two_bone(rig, side, target, hint=(0, 0, -1)):
    sh = rig.matrix_world @ rig.pose.bones['upper_arm_fk.' + side].head; s_ = rig.scale[0]
    l1 = rig.pose.bones['upper_arm_fk.' + side].length * s_; l2 = rig.pose.bones['forearm_fk.' + side].length * s_
    T = Vector(target); d = T - sh; dist = min(d.length, (l1 + l2) * 0.999); dn = d.normalized()
    a = max(-1, min(1, (l1 * l1 + dist * dist - l2 * l2) / (2 * l1 * dist))); ang = math.acos(a)
    hv = Vector(hint); perp = (hv - dn * hv.dot(dn)).normalized(); elbow = sh + (dn * math.cos(ang) + perp * math.sin(ang)) * l1
    poses.aim(rig, 'upper_arm_fk.' + side, tuple(elbow - sh)); poses.aim(rig, 'forearm_fk.' + side, tuple(T - elbow))


for pp in SP.get('people', []):
    rig = make_person(pp); RIGS[pp['id']] = rig
    for k in pp.get('keys', []):
        bpy.context.scene.frame_set(k['f'])
        if 'loc' in k:
            rig.location = k['loc']; rig.keyframe_insert('location', frame=k['f'])
        if 'yaw' in k:
            rig.rotation_euler = (0, 0, k['yaw']); rig.keyframe_insert('rotation_euler', frame=k['f'])
        bpy.context.view_layer.update(); poses.relaxed(rig)
        for side, tgt in k.get('hands', {}).items():
            two_bone(rig, side, tgt, k.get('elbow_hint', (0, 0, -1)))
        if 'look' in k:
            hd = rig.matrix_world @ rig.pose.bones['head'].head; poses.aim(rig, 'head', tuple(Vector(k['look']) - hd))
        key_pose(rig, k['f'])
    if 'run' in pp:
        R_ = pp['run']; fwd = Vector(R_['dir']).normalized(); side_v = fwd.cross(Vector((0, 0, 1)))
        for f_ in range(R_['f0'], R_['f1'] + 1):
            ph = 2 * math.pi * (f_ - R_['f0']) / R_.get('period', 16); t_ = (f_ - R_['f0']) / 30.0
            rig.location = Vector(R_['start']) + fwd * R_['speed'] * t_ + Vector((0, 0, 0.03 * abs(math.sin(ph)))); rig.keyframe_insert('location', frame=f_)
            bpy.context.view_layer.update()
            for side, sg in (('L', 1), ('R', -1)):
                sw = math.sin(ph) * sg
                poses.aim(rig, 'thigh_fk.' + side, tuple(fwd * (0.75 * sw) + Vector((0, 0, -1))))
                poses.aim(rig, 'shin_fk.' + side, tuple(fwd * (0.75 * sw - 0.55 * (1 + math.cos(ph + (0 if sg > 0 else math.pi))) * 0.8) + Vector((0, 0, -1))))
                poses.aim(rig, 'upper_arm_fk.' + side, tuple(-fwd * (0.8 * sw) + Vector((0, 0, -1)) + side_v * (0.15 * sg)))
                poses.aim(rig, 'forearm_fk.' + side, tuple(fwd * 1.0 + Vector((0, 0, 0.3)) - fwd * (0.4 * sw)))
            key_pose(rig, f_)
# ---- camera keys ----
cam.data.dof.use_dof = True; cam.data.dof.aperture_fstop = SP.get('fstop', 2.8)
for k in SP['camera']:
    cam.location = k['loc']; cam.rotation_euler = Euler(k['rot'], 'XYZ'); cam.data.lens = k.get('lens', cam.data.lens)
    cam.keyframe_insert('location', frame=k['f']); cam.keyframe_insert('rotation_euler', frame=k['f']); cam.data.keyframe_insert('lens', frame=k['f'])
    if 'focus' in k:
        cam.data.dof.focus_distance = k['focus']; cam.data.keyframe_insert('dof.focus_distance', frame=k['f'])
# ---- render loop ----
step = SP.get('step', 1)
for f_ in range(SP.get('render_from', SP['frames'][0]), SP['frames'][1] + 1, step):
    sc.frame_set(f_)
    if TXT is not None:
        TXT.hide_render = not (SP['counter']['f0'] <= f_ <= SP['counter']['f1'])
        val = [v for ff, v in SP['counter']['values'] if ff <= f_]; TXT.data.body = val[-1] if val else SP['counter']['values'][0][1]
    sc.render.filepath = os.path.join(OUT, 'r%05d.png' % f_); bpy.ops.render.render(write_still=True)
    if f_ % 30 == 0: print('FRAME', f_, flush=True)
print('SCENEDONE')
