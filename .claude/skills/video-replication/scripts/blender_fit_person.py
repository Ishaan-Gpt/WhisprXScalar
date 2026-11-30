# Runs inside Blender after blender_set.py has built set + person (exec'd via params 'fit_person'): fits the person's
# placement (distance along the chest ray, uniform scale, yaw) to the reference silhouette with flat masks.
import bpy, math, numpy as np, json
from mathutils import Vector
FP = P['fit_person']; ref = None
img = bpy.data.images.load(FP['mask']); w0, h0 = img.size; ref = (np.array(img.pixels[:]).reshape(h0, w0, 4)[::-1, :, 0] > 0.5)
rig = bpy.data.objects['person.rig']; person = [o for o in rig.children_recursive if o.type == 'MESH'] + [o for o in bpy.data.objects if o.name.startswith(('Sphere', 'Cylinder'))]
sc.render.engine = 'BLENDER_WORKBENCH'; sc.display.shading.light = 'FLAT'; sc.display.shading.color_type = 'OBJECT'
sc.render.resolution_x, sc.render.resolution_y = w0, h0; sc.view_settings.view_transform = 'Standard'
sc.display.shading.background_type = 'VIEWPORT' if hasattr(sc.display.shading, 'background_type') else None
w_ = sc.world; w_.color = (0, 0, 0); cam.data.dof.use_dof = False
for o in sc.objects:
    if o.type == 'MESH': o.color = (1, 1, 1, 1) if o in person else (0, 0, 0, 1)
    if o.name in ('Plane', 'Plane.001', 'decals', 'trackdecal'): o.hide_render = True
camC = Vector(P['cam_loc']); chest0 = Vector(FP['chest']); dirv = (chest0 - camC).normalized(); base_dist = (chest0 - camC).length
def render_mask(x):
    d, s, yaw = x
    ch = camC + dirv * (base_dist * d)
    rig.scale = (s, s, s); rig.rotation_euler = (0, 0, FP['yaw0'] + yaw)
    rig.location = (ch.x, ch.y, 0.0); bpy.context.view_layer.update()
    sc.render.filepath = FP['tmp']; bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(FP['tmp'], check_existing=False); a = np.array(im.pixels[:]).reshape(h0, w0, 4)[::-1, :, 0] > 0.5; bpy.data.images.remove(im)
    return a
def score(x):
    m = render_mask(x); return 1 - (m & ref).sum() / max((m | ref).sum(), 1)
x = np.array([1.0, 1.0, 0.0]); best = score(x); steps = np.array([0.15, 0.15, 0.4]); log = []
for it in range(5):
    improved = True
    while improved:
        improved = False
        for k in range(3):
            for sg in (1, -1):
                y = x.copy(); y[k] += sg * steps[k]; v = score(y)
                if v < best - 1e-4: x, best, improved = y, v, True
    steps *= 0.45; log.append((it, round(1 - best, 4), x.round(4).tolist())); print('FIT', it, 'IoU', round(1 - best, 4), x.round(4).tolist(), flush=True)
json.dump({'x': x.tolist(), 'iou': 1 - best, 'chest': list(camC + dirv * (base_dist * x[0])), 'scale': float(x[1]), 'yaw': FP['yaw0'] + float(x[2])}, open(FP['out'], 'w'))
print('FITDONE')
raise SystemExit
