"""Blender (bpy, background mode) renderer for a measured sphere field. Run:
  blender -b -P blender_field.py -- calib <scene.json> <outdir>    renders calibration spheres at known depths
  blender -b -P blender_field.py -- render <scene.json> <outdir>   renders every frame of the solved field
scene.json: {"size":[w,h], "fps", "lens_mm", "sensor_mm", "focus_m", "fstop", "world_srgb":[r,g,b] (0-1),
             "groups": [{"base_srgb":[r,g,b], "rough":0.55, "bump":0.15}], "light": {...},
             "frames": [{"f":386, "elements":[[X,Y,Z,Rel,group], ...]}], "calib": [[Z, Rel], ...]}
Colour is exact only with the Standard view transform (AgX/Filmic re-tone every pixel): always set it."""
import bpy, json, math, os, sys
argv = sys.argv[sys.argv.index('--') + 1:]
mode, scene_path, outdir = argv[0], argv[1], argv[2]
S = json.load(open(scene_path)); os.makedirs(outdir, exist_ok=True)
sc = bpy.context.scene
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)
sc.render.engine = 'BLENDER_EEVEE'
sc.render.resolution_x, sc.render.resolution_y = S['size']; sc.render.resolution_percentage = 100
sc.render.fps = int(round(S.get('fps', 30)))
sc.view_settings.view_transform = 'Standard'; sc.view_settings.look = 'None'; sc.view_settings.exposure = 0; sc.view_settings.gamma = 1
try:
    sc.eevee.taa_render_samples = S.get('samples', 48)
except Exception:
    pass
srgb2lin = lambda c: c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
w = bpy.data.worlds.new('W'); sc.world = w; w.use_nodes = True
bg = w.node_tree.nodes['Background']; bg.inputs[0].default_value = [srgb2lin(c) for c in S['world_srgb']] + [1]; bg.inputs[1].default_value = 1.0
cam_data = bpy.data.cameras.new('cam'); cam = bpy.data.objects.new('cam', cam_data); sc.collection.objects.link(cam); sc.camera = cam
cam.location = (0, 0, 0); cam.rotation_euler = (0, 0, 0)  # looks down -Z, +Y up
cam_data.lens = S['lens_mm']; cam_data.sensor_fit = 'VERTICAL'; cam_data.sensor_height = S['sensor_mm']
cam_data.clip_start = 0.05; cam_data.clip_end = 500
cam_data.dof.use_dof = True; cam_data.dof.focus_distance = S['focus_m']; cam_data.dof.aperture_fstop = S['fstop']
L = S['light']
ld = bpy.data.lights.new('key', 'AREA'); ld.energy = L['energy']; ld.size = L['size']; ld.color = L.get('color', (1, 1, 1))
lo = bpy.data.objects.new('key', ld); sc.collection.objects.link(lo); lo.location = L['location']
lo.rotation_euler = L.get('rotation', (0, 0, 0))
mats = []
for gi, g in enumerate(S['groups']):
    m = bpy.data.materials.new(f'g{gi}'); m.use_nodes = True
    nt = m.node_tree; p = nt.nodes['Principled BSDF']
    p.inputs['Base Color'].default_value = [srgb2lin(c) for c in g['base_srgb']] + [1]
    p.inputs['Roughness'].default_value = g.get('rough', 0.55)
    if g.get('bump', 0) > 0:
        tex = nt.nodes.new('ShaderNodeTexNoise'); tex.inputs['Scale'].default_value = g.get('bump_scale', 40.0); tex.inputs['Detail'].default_value = 8
        try:
            tex.inputs['Distortion'].default_value = g.get('distortion', 1.5)
        except Exception:
            pass
        bmp = nt.nodes.new('ShaderNodeBump'); bmp.inputs['Strength'].default_value = g['bump']
        nt.links.new(tex.outputs['Fac'], bmp.inputs['Height']); nt.links.new(bmp.outputs['Normal'], p.inputs['Normal'])
    mats.append(m)


def build(elements):
    for o in [o for o in sc.objects if o.type == 'META']:
        bpy.data.objects.remove(o)
    for d in list(bpy.data.metaballs):
        bpy.data.metaballs.remove(d)
    objs = {}
    for X, Y, Z, R, gi in elements:
        if gi not in objs:
            mb = bpy.data.metaballs.new(f'mb{gi}'); mb.resolution = 0.02; mb.render_resolution = S.get('mb_res', 0.01); mb.threshold = S.get('mb_threshold', 0.6)
            ob = bpy.data.objects.new(f'mb{gi}', mb); sc.collection.objects.link(ob); ob.data.materials.append(mats[gi]); objs[gi] = ob
        mb = objs[gi].data
        el = mb.elements.new(); el.co = (X, Y, -Z); el.radius = R
        # metaball polygon size must follow the ball size or small balls vanish / big ones are slow
        mb.render_resolution = min(mb.render_resolution, max(R * 0.08, 0.002)); mb.resolution = mb.render_resolution * 2


if mode == 'calib':
    for i, (Z, R) in enumerate(S['calib']):
        build([[0, 0, Z, R, 0]])
        sc.render.filepath = os.path.join(outdir, f'calib_{i:02d}.png'); bpy.ops.render.render(write_still=True)
else:
    only = set(S.get('only_frames', []))
    for fr in S['frames']:
        if only and fr['f'] not in only:
            continue
        build(fr['elements'])
        sc.render.filepath = os.path.join(outdir, f"r{fr['f']:05d}.png"); bpy.ops.render.render(write_still=True)
print('DONE', mode)
