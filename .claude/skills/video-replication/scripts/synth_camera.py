"""Known-answer test for solve_camera.py: Blender renders a textured scene along a KNOWN camera path (dolly + pan + rise, lens
40 mm on a 36 mm vertical sensor, 360x640), the solver recovers it, and the path is compared after a similarity alignment.
usage: synth_camera.py <workdir> [--blender PATH]"""
import json, math, os, subprocess, sys, numpy as np
wd = sys.argv[1]; os.makedirs(wd, exist_ok=True)
BL = sys.argv[sys.argv.index('--blender') + 1] if '--blender' in sys.argv else 'C:/Program Files/Blender Foundation/Blender 5.2/blender.exe'
N, LENS = 60, 40.0
scene = r'''
import bpy, math, random, json, sys
random.seed(4)
sc = bpy.context.scene
for o in list(bpy.data.objects): bpy.data.objects.remove(o)
sc.render.engine = 'BLENDER_EEVEE'; sc.render.resolution_x, sc.render.resolution_y = 360, 640; sc.frame_start, sc.frame_end = 1, N
sc.view_settings.view_transform = 'Standard'
w = bpy.data.worlds.new('W'); sc.world = w; w.use_nodes = True; w.node_tree.nodes['Background'].inputs[0].default_value = (0.6, 0.7, 0.8, 1)
def tex_mat(name, scale, col):
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; p = nt.nodes['Principled BSDF']
    t = nt.nodes.new('ShaderNodeTexChecker'); t.inputs['Scale'].default_value = scale
    t.inputs['Color1'].default_value = col + (1,); t.inputs['Color2'].default_value = (0.05, 0.05, 0.05, 1)
    n = nt.nodes.new('ShaderNodeTexNoise'); n.inputs['Scale'].default_value = scale * 3
    mix = nt.nodes.new('ShaderNodeMix'); mix.data_type = 'RGBA'; mix.inputs['Factor'].default_value = 0.5
    nt.links.new(t.outputs['Color'], mix.inputs[6]); nt.links.new(n.outputs['Color'], mix.inputs[7]); nt.links.new(mix.outputs[2], p.inputs['Base Color'])
    return m
bpy.ops.mesh.primitive_plane_add(size=40); bpy.context.object.data.materials.append(tex_mat('g', 30, (0.8, 0.5, 0.3)))
for i in range(40):
    bpy.ops.mesh.primitive_cube_add(size=random.uniform(0.3, 1.2), location=(random.uniform(-6, 6), random.uniform(2, 18), random.uniform(0.2, 1.5)))
    bpy.context.object.rotation_euler = (0, 0, random.uniform(0, 3)); bpy.context.object.data.materials.append(tex_mat('c%d' % i, random.uniform(4, 10), (random.random(), random.random(), random.random())))
sun = bpy.data.lights.new('s', 'SUN'); sun.energy = 3; so = bpy.data.objects.new('s', sun); sc.collection.objects.link(so); so.rotation_euler = (0.7, 0.2, 0.5)
cd = bpy.data.cameras.new('c'); cd.lens = LENS; cd.sensor_fit = 'VERTICAL'; cd.sensor_height = 36
cam = bpy.data.objects.new('c', cd); sc.collection.objects.link(cam); sc.camera = cam
truth = []
for f in range(1, N + 1):
    u = (f - 1) / (N - 1); e = 0.5 - 0.5 * math.cos(math.pi * u)
    cam.location = (-1.0 + 2.0 * e, -4 + 5.0 * e, 1.6 + 0.6 * e)
    cam.rotation_euler = (math.radians(80 - 6 * e), 0, math.radians(-10 + 20 * e))
    cam.keyframe_insert('location', frame=f); cam.keyframe_insert('rotation_euler', frame=f)
    truth.append({'f': f, 'loc': list(cam.location), 'rot': list(cam.rotation_euler)})
json.dump({'lens': LENS, 'frames': truth}, open(OUT + '/truth.json', 'w'))
sc.render.image_settings.file_format = 'PNG'; sc.render.filepath = OUT + '/fr_'
bpy.ops.render.render(animation=True)
print('DONE')
'''.replace('N + 1', str(N + 1)).replace('= 1, N', '= 1, %d' % N).replace('(N - 1)', '(%d)' % (N - 1)).replace('LENS', str(LENS)).replace('OUT', repr(wd.replace('\\', '/')))
p = os.path.join(wd, 'scene.py'); open(p, 'w').write(scene)
if not os.path.exists(os.path.join(wd, 'truth.json')):
    r = subprocess.run([BL, '-b', '-P', p], capture_output=True, text=True); assert 'DONE' in r.stdout, r.stdout[-1500:] + r.stderr[-1500:]
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-framerate', '30', '-start_number', '1', '-i', os.path.join(wd, 'fr_%04d.png'), '-c:v', 'libx264', '-crf', '12', '-pix_fmt', 'yuv420p', os.path.join(wd, 'synth_cam.mp4')], check=True)
here = os.path.dirname(os.path.abspath(__file__))
subprocess.run([sys.executable, os.path.join(here, 'solve_camera.py'), os.path.join(wd, 'synth_cam.mp4'), '0', str(N - 1), os.path.join(wd, 'solved.json')], check=True)
T = json.load(open(os.path.join(wd, 'truth.json'))); S = json.load(open(os.path.join(wd, 'solved.json')))
A = np.array([fr['blender']['loc'] for fr in S['frames']]); B = np.array([fr['loc'] for fr in T['frames']])[:len(A)]
# similarity alignment (Umeyama) of solved path onto truth
ma, mb = A.mean(0), B.mean(0); Ac, Bc = A - ma, B - mb
U, D, Vt = np.linalg.svd(Bc.T @ Ac); Sg = np.eye(3); Sg[2, 2] = np.sign(np.linalg.det(U @ Vt)); Rr = U @ Sg @ Vt
s = np.trace(np.diag(D) @ Sg) / (Ac ** 2).sum(); Al = s * (Rr @ Ac.T).T + mb
err = np.linalg.norm(Al - B, axis=1); path = np.linalg.norm(np.diff(B, axis=0), axis=1).sum()
rep = {'lens_true_mm': LENS, 'lens_solved_mm': S['lens_mm'], 'lens_err_pct': round(100 * abs(S['lens_mm'] - LENS) / LENS, 2),
       'pos_err_mean_m': round(float(err.mean()), 4), 'pos_err_max_m': round(float(err.max()), 4), 'path_length_m': round(float(path), 3),
       'pos_err_pct_of_path': round(100 * float(err.mean()) / path, 3), 'reproj_px': S['reproj_px']}
json.dump(rep, open(os.path.join(wd, 'camera_report.json'), 'w'), indent=1); print(json.dumps(rep, indent=1))
