"""
Aisle light bake v1.1.0 - SilVRCine
Bakes the light of the glowing steps onto the floor of a room model, as a light map on a second UV set (UV1).

Run (nothing is opened or changed in your Blender windows):
  blender --background --factory-startup --python bake_aisle_v1.1.0.py -- room.glb out_dir [size] [samples] [seat_kit.glb]
Reads the room, writes out_dir/aisle_floor.glb (the floor mesh with UV0 + UV1) and out_dir/aisle_lightmap.jpg.
With a seat kit it also puts every seat in place, so they block the light, and writes out_dir/floor_ao.jpg: the soft
shadows under the seats and along the steps.
The room file is never modified. Bake again whenever the floor or the steps change.
"""
import sys
import bpy
import numpy as np
from mathutils import Matrix, Vector

argv = sys.argv[sys.argv.index('--') + 1:]
room, out = argv[0], argv[1]
size = int(argv[2]) if len(argv) > 2 else 1024
samples = int(argv[3]) if len(argv) > 3 else 4096
seats = argv[4] if len(argv) > 4 else ''

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=room)
sc = bpy.context.scene
sc.render.engine = 'CYCLES'
sc.cycles.samples = samples
sc.cycles.use_denoising = False
sc.cycles.max_bounces = 2
sc.cycles.sample_clamp_indirect = 4
try:
    prefs = bpy.context.preferences.addons['cycles'].preferences
    for kind in ('OPTIX', 'CUDA', 'HIP'):
        try:
            prefs.compute_device_type = kind
            prefs.get_devices()
            used = [d for d in prefs.devices if d.type == kind]
            if used:
                for d in prefs.devices:
                    d.use = d.type == kind
                sc.cycles.device = 'GPU'
                print('BAKE device', kind)
                break
        except Exception as e:
            print('BAKE no', kind, e)
except Exception as e:
    print('BAKE cpu', e)

floor = bpy.data.objects['Floor']
lights = 0
for o in list(bpy.data.objects):
    if o.type != 'MESH':
        continue
    n = o.name.lower()
    if n.startswith('cubelight') or n.startswith('screen') or n.startswith('exit'):
        o.hide_render = True  # markers, the screen and the EXIT sign do not light the bake
    if n.startswith('steplights'):
        lights += 1
        for m in o.data.materials:
            for nd in m.node_tree.nodes:
                if nd.type == 'BSDF_PRINCIPLED':
                    nd.inputs['Emission Strength'].default_value = 5.0
print('BAKE light meshes', lights)

if seats:
    # same seat grid as the app (buildDefaultRoom): 12 rows, 0.6 m apart, an armrest on each side
    known = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=seats)
    kit = [o for o in bpy.data.objects if o not in known]
    parts = {'seat': [], 'arm': []}
    for o in kit:
        if o.type != 'MESH':
            continue
        p, arm = o, False
        while p:
            arm = arm or 'arm' in p.name.lower()
            p = p.parent
        parts['arm' if arm else 'seat'].append(o)
    xs = [(o.matrix_world @ Vector(c)).x for o in parts['arm'] for c in o.bound_box]
    mid = (min(xs) + max(xs)) / 2 if xs else 0
    spots = {'seat': [], 'arm': {}}
    for i in range(12):
        for k in range(23):
            x = -6.6 + k * 0.6
            if abs(abs(x) - 4.2) < 0.05:
                continue
            y, z = 3 - i * 1.1, i * 0.3
            spots['seat'].append((x, y, z))
            for ax in (x - 0.3, x + 0.3):
                spots['arm'][(i, round(ax, 2))] = (ax - mid, y, z)
    spots['arm'] = list(spots['arm'].values())
    for kind, objs in parts.items():
        for o in objs:
            for p in spots[kind]:
                c = o.copy()
                c.parent = None
                c.matrix_world = Matrix.Translation(p) @ o.matrix_world
                sc.collection.objects.link(c)
    for o in kit:
        o.hide_render = True
    print('BAKE seats', len(spots['seat']), 'armrests', len(spots['arm']))

# UV1 for the light map (UV0 keeps the carpet tiling)
me = floor.data
uv0 = me.uv_layers[0]
uv0.name = 'UVMap'
uv1 = me.uv_layers.new(name='UV1')
me.uv_layers.active = uv1
bpy.ops.object.select_all(action='DESELECT')
floor.select_set(True)
bpy.context.view_layer.objects.active = floor
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=0.004, area_weight=0.0, correct_aspect=True, scale_to_bounds=False)
bpy.ops.object.mode_set(mode='OBJECT')

img = bpy.data.images.new('aisle_lightmap', size, size, float_buffer=True)
for m in me.materials:
    nt = m.node_tree
    t = nt.nodes.new('ShaderNodeTexImage')
    t.image = img
    nt.nodes.active = t
sc.render.bake.margin = 8
bpy.ops.object.bake(type='DIFFUSE', pass_filter={'DIRECT', 'INDIRECT'}, margin=8, use_clear=True)

px = np.empty(size * size * 4, dtype=np.float32)
img.pixels.foreach_get(px)
rgb = px.reshape(size, size, 4)[..., :3]
# the steps are tiny lights, so the bake is grainy: 5x5 median (drops sparkles), then a small blur
def shifts(a, r):
    return [np.roll(a, (y, x), axis=(0, 1)) for y in range(-r, r + 1) for x in range(-r, r + 1)]
def median(a):
    return np.median(np.stack(shifts(a, 2)), axis=0)
def blur(a, sigma):
    r = int(3 * sigma + 0.5)
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    for ax in (0, 1):
        a = sum(w * np.roll(a, d, axis=ax) for w, d in zip(k, range(-r, r + 1)))
    return a
rgb = np.stack([blur(median(rgb[..., c]), size / 1024 * 1.3) for c in range(3)], axis=-1)
lum = rgb.max(axis=2)
top = float(np.percentile(lum[lum > 1e-5], 98.0)) if (lum > 1e-5).any() else 1.0
print('BAKE max', float(lum.max()), 'p98', top)
# soft shoulder on the brightness (keeps the orange hue right next to the steps)
l = lum / top
v = rgb / top * (1.0 / (1.0 + l))[..., None]
v = np.clip(v, 0, 1)
v = np.where(v <= 0.0031308, v * 12.92, 1.055 * np.power(v, 1 / 2.4) - 0.055)  # sRGB
o8 = bpy.data.images.new('aisle_out', size, size, float_buffer=False)
o8.colorspace_settings.name = 'Non-Color'
buf = np.ones((size, size, 4), dtype=np.float32)
buf[..., :3] = v
o8.pixels.foreach_set(buf.ravel())
o8.filepath_raw = out + '/aisle_lightmap.jpg'
o8.file_format = 'JPEG'
o8.save(quality=94)

if seats:
    sc.world = sc.world or bpy.data.worlds.new('w')
    sc.world.light_settings.distance = 0.9
    sc.cycles.samples = 1024
    bpy.ops.object.bake(type='AO', margin=8, use_clear=True)
    img.pixels.foreach_get(px)
    ao = blur(px.reshape(size, size, 4)[..., 0], size / 1024 * 0.8)
    buf[..., :3] = np.clip(ao, 0, 1)[..., None]
    o8.pixels.foreach_set(buf.ravel())
    o8.filepath_raw = out + '/floor_ao.jpg'
    o8.save(quality=92)
    print('BAKE ao min', float(ao.min()), 'mean', float(ao.mean()))

# floor only, both UV sets, no materials
me.materials.clear()
me.uv_layers.active = me.uv_layers['UVMap']
bpy.ops.object.select_all(action='DESELECT')
floor.select_set(True)
bpy.ops.export_scene.gltf(filepath=out + '/aisle_floor.glb', use_selection=True, export_yup=True, export_materials='NONE', export_animations=False, export_apply=False)
print('BAKE done', [l.name for l in me.uv_layers])
