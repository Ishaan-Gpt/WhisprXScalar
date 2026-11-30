# person_block.py: executed inside blender_set.py when params has 'person' (MPFB human, Rigify, posed by measured 3D targets)
import bpy, math, os, sys
from mathutils import Vector
sys.path.insert(0, r"C:\Ishaan GPT\hackthons\moovi\docs\agents\story\avatar-ishaan")
import addon_utils; addon_utils.enable('rigify', default_set=True, persistent=False)
from bl_ext.user_default.mpfb.services.humanservice import HumanService
from bl_ext.user_default.mpfb.services.rigservice import RigService
from bl_ext.user_default.mpfb.services.locationservice import LocationService
import poses
PS = P['person']; UD = LocationService.get_user_data()
macro = {'gender': PS.get('gender', 1.0), 'age': PS.get('age', 0.5), 'muscle': 0.5, 'weight': PS.get('weight', 0.55), 'proportions': 0.75, 'height': PS.get('height', 0.55),
         'cupsize': 0.5, 'firmness': 0.5, 'race': {'african': 0.0, 'caucasian': 1.0, 'asian': 0.0}}
h = HumanService.create_human(macro_detail_dict=macro); h.name = 'person.body'
HumanService.set_character_skin(os.path.join(UD, 'skins', PS.get('skin', 'young_caucasian_male'), PS.get('skin', 'young_caucasian_male') + '.mhmat'), h, skin_type='ENHANCED_SSS')
meta = HumanService.add_builtin_rig(h, 'rigify.human', import_weights=True)
rig = RigService.generate_rigify_rig(meta, name='person.rig', meta_rig_action='hide')
for typ, rel in [('Eyes', 'eyes/high-poly/high-poly.mhclo'), ('Eyebrows', 'eyebrows/eyebrow010/eyebrow010.mhclo'), ('Eyelashes', 'eyelashes/eyelashes01/eyelashes01.mhclo'),
                 ('Clothes', 'clothes/%s/%s.mhclo' % (PS.get('outfit', 'male_casualsuit02'), PS.get('outfit', 'male_casualsuit02')))]:
    p_ = os.path.join(UD, *rel.split('/'))
    if os.path.isfile(p_): HumanService.add_mhclo_asset(p_, h, asset_type=typ, subdiv_levels=1, material_type='MAKESKIN')
for o in [h] + [c for c in rig.children_recursive if c.type == 'MESH']:
    arms = [mm for mm in o.modifiers if mm.type == 'ARMATURE']
    for mm in arms[1:]: o.modifiers.remove(mm)
    for mm in arms[:1]: mm.object = rig
rig.data.pose_position = 'POSE'; poses.relaxed(rig)
# outfit colour: every clothes material tinted to the measured jacket colour
lin = lambda c: c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
jc = [lin(int(PS['jacket_hex'][i:i + 2], 16) / 255) for i in (1, 3, 5)] + [1]
for c in rig.children_recursive:
    if c.type == 'MESH' and 'suit' in c.name.lower():
        for ms in c.data.materials:
            if ms and ms.use_nodes:
                for n in ms.node_tree.nodes:
                    if n.type == 'BSDF_PRINCIPLED': n.inputs['Base Color'].default_value = jc; n.inputs['Roughness'].default_value = 0.55
                    for l in list(ms.node_tree.links):
                        if l.to_node == n and l.to_socket.name == 'Base Color': ms.node_tree.links.remove(l)
# place: chest target and facing
s_ = PS.get('scale', 1.0); rig.scale = (s_, s_, s_); rig.location = PS['root']; rig.rotation_euler = (0, 0, PS['yaw']); bpy.context.view_layer.update()
# right arm (his right = Rigify .R) to the hand target with a two-bone solve; head looks at the target
def two_bone(side, target, bend_hint):
    sh = rig.matrix_world @ rig.pose.bones['upper_arm_fk.' + side].head
    l1 = rig.pose.bones['upper_arm_fk.' + side].length; l2 = rig.pose.bones['forearm_fk.' + side].length
    T = Vector(target); d = (T - sh); dist = min(d.length, (l1 + l2) * 0.999); dn = d.normalized()
    a = (l1 * l1 + dist * dist - l2 * l2) / (2 * l1 * dist); a = max(-1, min(1, a)); ang = math.acos(a)
    hint = Vector(bend_hint); perp = (hint - dn * hint.dot(dn)).normalized()
    elbow = sh + (dn * math.cos(ang) + perp * math.sin(ang)) * l1
    poses.aim(rig, 'upper_arm_fk.' + side, tuple(elbow - sh)); poses.aim(rig, 'forearm_fk.' + side, tuple(T - elbow))
for side, tgt in PS.get('hands', {}).items():
    two_bone(side, tgt, PS.get('elbow_hint', (0, 0, -1)))
if 'look_at' in PS:
    hd = rig.matrix_world @ rig.pose.bones['head'].head; poses.aim(rig, 'head', tuple(Vector(PS['look_at']) - hd))
poses.update()
# cap: dome + brim, dark
if PS.get('cap'):
    hb = rig.pose.bones['head']; top = rig.matrix_world @ hb.tail; fwd = (rig.matrix_world.to_3x3() @ (hb.matrix.to_3x3() @ Vector((0, 0, 1)))).normalized()
    up = (rig.matrix_world.to_3x3() @ (hb.matrix.to_3x3() @ Vector((0, 1, 0)))).normalized()
    cen = top - up * 0.075
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.105, location=cen, segments=48, ring_count=24); dome = bpy.context.object
    bpy.ops.object.mode_set(mode='EDIT'); import bmesh
    bm = bmesh.from_edit_mesh(dome.data); [bm.verts.remove(v) for v in [v for v in bm.verts if (v.co @ Vector(tuple(dome.matrix_world.inverted().to_3x3() @ up))) < -0.01]]
    bmesh.update_edit_mesh(dome.data); bpy.ops.object.mode_set(mode='OBJECT'); dome.scale = (1.0, 1.0, 1.0)
    bpy.ops.mesh.primitive_cylinder_add(radius=0.09, depth=0.008, location=cen + fwd * 0.11 - up * 0.005, vertices=48); brim = bpy.context.object
    brim.rotation_euler = up.to_track_quat('Z', 'Y').to_euler(); brim.scale = (1.0, 0.75, 1.0)
    capm = mat('cap', [lin(int(PS['cap'][i:i + 2], 16) / 255) for i in (1, 3, 5)] + [1], 0.7)
    for o in (dome, brim):
        bpy.ops.object.select_all(action='DESELECT'); o.select_set(True); bpy.context.view_layer.objects.active = o; bpy.ops.object.shade_smooth(); o.data.materials.append(capm)
# carton: gable-top box in the pouring hand
if 'carton' in PS:
    C_ = PS['carton']; bpy.ops.mesh.primitive_cube_add(size=1, location=C_['center']); cb = bpy.context.object
    cb.scale = (C_['w'] / 2, C_['d'] / 2, C_['h'] / 2); cb.rotation_euler = C_['rot']
    cb.data.materials.append(mat('carton', [lin(int(C_['hex'][i:i + 2], 16) / 255) for i in (1, 3, 5)] + [1], 0.5))
print('PERSON OK')
