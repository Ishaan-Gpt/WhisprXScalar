"""Blender (background) builder for a measured outdoor set: ground with colour zones and lane lines, a table slab, an upright
cylinder prop, a far berm, sky, sun. Everything from params.json (measured by the calibration step).
  blender -b -P blender_set.py -- <params.json> <out.png> [--engine EEVEE|CYCLES] [--samples N]"""
import bpy, bmesh, json, math, sys
from mathutils import Vector, Euler
argv = sys.argv[sys.argv.index('--') + 1:]
P = json.load(open(argv[0])); out = argv[1]
engine = argv[argv.index('--engine') + 1] if '--engine' in argv else 'BLENDER_EEVEE'
samples = int(argv[argv.index('--samples') + 1]) if '--samples' in argv else 32
sc = bpy.context.scene
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)
sc.render.engine = engine; sc.render.resolution_x, sc.render.resolution_y = P['size']; sc.render.resolution_percentage = 100
sc.view_settings.view_transform = 'Standard'; sc.view_settings.look = 'None'
if engine == 'CYCLES':
    sc.cycles.samples = samples; sc.cycles.use_denoising = True; sc.cycles.device = 'CPU'
else:
    try:
        sc.eevee.taa_render_samples = samples
    except Exception:
        pass
lin = lambda c: c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
hx = lambda h: [lin(int(h[i:i + 2], 16) / 255) for i in (1, 3, 5)] + [1]


def mat(name, rgba, rough=0.5, spec=0.5, coat=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True; p = m.node_tree.nodes['Principled BSDF']
    p.inputs['Base Color'].default_value = rgba; p.inputs['Roughness'].default_value = rough
    try:
        p.inputs['Coat Weight'].default_value = coat; p.inputs['Specular IOR Level'].default_value = spec
    except Exception:
        pass
    return m


# camera
cd = bpy.data.cameras.new('cam'); cd.lens = P['lens_mm']; cd.sensor_fit = 'VERTICAL'; cd.sensor_height = P['sensor_mm']; cd.clip_start = 0.02; cd.clip_end = 2000
cam = bpy.data.objects.new('cam', cd); sc.collection.objects.link(cam); sc.camera = cam
cam.location = P['cam_loc']; cam.rotation_euler = Euler(P['cam_rot'], 'XYZ')
if 'dof' in P:
    cd.dof.use_dof = True; cd.dof.focus_distance = P['dof']['focus_m']; cd.dof.aperture_fstop = P['dof']['fstop']
# world (sky)
w = bpy.data.worlds.new('W'); sc.world = w; w.use_nodes = True
wt = w.node_tree; bgn = wt.nodes['Background']; bgn.inputs[0].default_value = hx(P['colors']['sky']); bgn.inputs[1].default_value = 1.0
if 'light_fit' in P:
    amb = wt.nodes.new('ShaderNodeBackground'); amb.inputs[0].default_value = list(P['light_fit']['ambient_lin']) + [1]; amb.inputs[1].default_value = P.get('ambient_gain', 1.0)
    lp = wt.nodes.new('ShaderNodeLightPath'); mixs = wt.nodes.new('ShaderNodeMixShader')
    wt.links.new(lp.outputs['Is Camera Ray'], mixs.inputs[0]); wt.links.new(amb.outputs[0], mixs.inputs[1]); wt.links.new(bgn.outputs[0], mixs.inputs[2])
    wt.links.new(mixs.outputs[0], wt.nodes['World Output'].inputs[0])
# ground: zones by world Y, lane lines
bpy.ops.mesh.primitive_plane_add(size=400, location=(0, 0, 0), rotation=(0, 0, P.get('lane_yaw', 0.0))); g = bpy.context.object
m = bpy.data.materials.new('ground'); m.use_nodes = True; nt = m.node_tree; p = nt.nodes['Principled BSDF']; p.inputs['Roughness'].default_value = 0.85
geo = nt.nodes.new('ShaderNodeTexCoord'); sep = nt.nodes.new('ShaderNodeSeparateXYZ'); nt.links.new(geo.outputs['Object'], sep.inputs[0])
col = nt.nodes.new('ShaderNodeRGB'); col.outputs[0].default_value = hx(P['colors']['grass'] if P.get('track_decals') else P['colors']['track']); last = col.outputs[0]
far = nt.nodes.new('ShaderNodeMath'); far.operation = 'LESS_THAN'; far.inputs[1].default_value = P['track_far_y']; nt.links.new(sep.outputs['Y'], far.inputs[0])
gc = nt.nodes.new('ShaderNodeRGB'); gc.outputs[0].default_value = hx(P['colors']['grass'])
mx = nt.nodes.new('ShaderNodeMix'); mx.data_type = 'RGBA'; nt.links.new(far.outputs[0], mx.inputs['Factor']); nt.links.new(last, mx.inputs[6]); nt.links.new(gc.outputs[0], mx.inputs[7]); last = mx.outputs[2]
lc = nt.nodes.new('ShaderNodeRGB'); lc.outputs[0].default_value = hx(P['colors']['line'])
for y0 in P['lanes_y']:
    sub = nt.nodes.new('ShaderNodeMath'); sub.operation = 'SUBTRACT'; sub.inputs[1].default_value = y0; nt.links.new(sep.outputs['Y'], sub.inputs[0])
    ab = nt.nodes.new('ShaderNodeMath'); ab.operation = 'ABSOLUTE'; nt.links.new(sub.outputs[0], ab.inputs[0])
    lt = nt.nodes.new('ShaderNodeMath'); lt.operation = 'LESS_THAN'; lt.inputs[1].default_value = P.get('line_w', 0.05) / 2; nt.links.new(ab.outputs[0], lt.inputs[0])
    mx2 = nt.nodes.new('ShaderNodeMix'); mx2.data_type = 'RGBA'; nt.links.new(lt.outputs[0], mx2.inputs['Factor']); nt.links.new(last, mx2.inputs[6]); nt.links.new(lc.outputs[0], mx2.inputs[7]); last = mx2.outputs[2]
nt.links.new(last, p.inputs['Base Color']); g.data.materials.append(m)
# ground decals: paint marks back-projected from the reference onto the ground plane (exact by construction)
def decal_obj(name, polys, z, colour, rough=0.8):
    me = bpy.data.meshes.new(name); bm2 = bmesh.new()
    for poly in polys:
        vs = [bm2.verts.new((x, y, z)) for x, y in poly]
        try:
            bm2.faces.new(vs)
        except Exception:
            pass
    bmesh.ops.triangulate(bm2, faces=bm2.faces[:]); bm2.to_mesh(me); bm2.free()
    o = bpy.data.objects.new(name, me); sc.collection.objects.link(o); o.data.materials.append(mat(name, hx(colour), rough)); return o
if P.get('track_decals'):
    decal_obj('trackdecal', P['track_decals'], 0.001, P['colors']['track'], 0.85)
if P.get('decals'):
    me = bpy.data.meshes.new('decals'); bm2 = bmesh.new()
    for poly in P['decals']:
        vs = [bm2.verts.new((x, y, 0.002)) for x, y in poly]
        try:
            bm2.faces.new(vs)
        except Exception:
            pass
    bmesh.ops.triangulate(bm2, faces=bm2.faces[:]); bm2.to_mesh(me); bm2.free()
    do = bpy.data.objects.new('decals', me); sc.collection.objects.link(do); do.data.materials.append(mat('paint', hx(P['colors']['line']), 0.8))
# far berm card (grass), facing the camera
if 'berm' in P:
    B = P['berm']; bpy.ops.mesh.primitive_plane_add(size=1, location=B['center'], rotation=(B.get('tilt', math.pi / 2), 0, B.get('rot_z', 0)))
    bo = bpy.context.object; bo.scale = (B['width'], B['height'], 1); bo.data.materials.append(mat('berm', hx(P['colors']['grass']), 0.9))
# table slab
T = P['table']; c0 = Vector(T['corner']); uL = Vector(T['uL']); uR = Vector(T['uR'])
me = bpy.data.meshes.new('table'); bm = bmesh.new()
z0, z1 = T['z'] - T['thick'], T['z']
quad = [c0, c0 + uL * T['len_L'], c0 + uL * T['len_L'] + uR * T['len_R'], c0 + uR * T['len_R']]
vb = [bm.verts.new((q.x, q.y, z0)) for q in quad]; vt = [bm.verts.new((q.x, q.y, z1)) for q in quad]
bm.faces.new(vt); bm.faces.new(vb[::-1])
for i in range(4):
    bm.faces.new([vb[i], vb[(i + 1) % 4], vt[(i + 1) % 4], vt[i]])
bm.normal_update(); bm.to_mesh(me); bm.free()
to = bpy.data.objects.new('table', me); sc.collection.objects.link(to); to.data.materials.append(mat('table', [lin(c) for c in T['srgb']] + [1], T.get('rough', 0.45)))
bev = to.modifiers.new('bev', 'BEVEL'); bev.width = 0.008; bev.segments = 3
# baton
Bt = P['baton']; bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=Bt['radius'], depth=Bt['height'], location=(Bt['base'][0], Bt['base'][1], Bt['base'][2] + Bt['height'] / 2))
bt = bpy.context.object; bpy.ops.object.shade_smooth(); bt.data.materials.append(mat('baton', [lin(c) for c in Bt['srgb']] + [1], Bt.get('rough', 0.25), spec=Bt.get('spec', 0.5), coat=Bt.get('coat', 0.6)))
# sun: placed ahead of the camera (backlight) by default; azim is measured from the camera's forward direction
fwd = cam.matrix_world.to_3x3() @ Vector((0, 0, -1)); az0 = math.atan2(fwd.y, fwd.x)
S = P['sun']; az = az0 + math.radians(S.get('azim_from_fwd_deg', 0)); el = math.radians(S['elev_deg'])
to_sun = Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)))
sd = bpy.data.lights.new('sun', 'SUN'); sd.angle = math.radians(S.get('soft_deg', 1.0))
if 'light_fit' in P:  # radiance added on a flat white surface = albedo * E * sin(elev) / pi  ->  E = pi * sun / sin(elev)
    sl = P['light_fit']['sun_lin']; mx_ = max(sl); sd.color = [c / mx_ for c in sl]; sd.energy = math.pi * mx_ / max(math.sin(el), 0.05) * P.get('sun_gain', 1.0)
else:
    sd.energy = S['strength']
so = bpy.data.objects.new('sun', sd); sc.collection.objects.link(so); so.rotation_euler = (-to_sun).to_track_quat('-Z', 'Y').to_euler()
if 'person' in P:
    exec(open(__import__('os').path.join(__import__('os').path.dirname(__import__('os').path.abspath(__file__)), 'person_block.py'), encoding='utf8').read())
if 'fit_person' in P:
    exec(open(__import__('os').path.join(__import__('os').path.dirname(__import__('os').path.abspath(__file__)), 'blender_fit_person.py'), encoding='utf8').read())
sc.render.filepath = out; bpy.ops.render.render(write_still=True)
print('DONE', out)
