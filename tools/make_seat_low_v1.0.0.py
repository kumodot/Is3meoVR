"""
Low seat kit maker v1.0.0 - SilVRCine
Writes seat_kit_low.glb next to the seat kit: a light seat + armrest for the rows far from you.
The look (color + roughness + metal) is baked from the full model onto the light one, 1K, no normal map.
  blender --background --factory-startup --python make_seat_low_v1.0.0.py -- seat_kit.glb out.glb [seat_tris] [arm_tris]
The original file is never modified.
"""
import sys
import bpy
import numpy as np

argv = sys.argv[sys.argv.index('--') + 1:]
src, out = argv[0], argv[1]
want = {'Seat': int(argv[2]) if len(argv) > 2 else 300, 'Armrest': int(argv[3]) if len(argv) > 3 else 110}
SIZE = 1024

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
sc = bpy.context.scene
high = [o for o in bpy.data.objects if o.type == 'MESH']


def is_arm(o):
    while o:
        if 'arm' in o.name.lower():
            return True
        o = o.parent
    return False


def only(*objs):
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]


lows = []
for name in want:
    parts = [o for o in high if is_arm(o) == (name == 'Armrest')]
    copies = []
    for o in parts:
        c = o.copy()
        c.data = o.data.copy()
        c.parent = None
        c.matrix_world = o.matrix_world
        sc.collection.objects.link(c)
        copies.append(c)
    only(*copies)
    if len(copies) > 1:
        bpy.ops.object.join()
    lo = bpy.context.view_layer.objects.active
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    lo.data.materials.clear()
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.mesh.customdata_custom_splitnormals_clear()
    bpy.ops.mesh.remove_doubles(threshold=0.0005)
    bpy.ops.mesh.quads_convert_to_tris()
    bpy.ops.object.mode_set(mode='OBJECT')
    before = len(lo.data.polygons)
    m = lo.modifiers.new('low', 'DECIMATE')
    m.ratio = min(1, want[name] / before)
    m.use_collapse_triangulate = True
    m.use_symmetry = name == 'Seat'
    m.symmetry_axis = 'X'
    bpy.ops.object.modifier_apply(modifier='low')
    bpy.ops.object.shade_smooth_by_angle(angle=0.75)  # cushions stay soft, hard corners stay hard
    lo.name = lo.data.name = name + '_low'
    lows.append(lo)
    print('LOW', name, before, '->', len(lo.data.polygons))

# one UV layout for both parts
for lo in lows:
    while lo.data.uv_layers:
        lo.data.uv_layers.remove(lo.data.uv_layers[0])
    lo.data.uv_layers.new(name='UVMap')
only(*lows)
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=0.006)
bpy.ops.uv.pack_islands(margin=0.006, rotate=True)
bpy.ops.object.mode_set(mode='OBJECT')

mat = bpy.data.materials.new('seat')
nt = mat.node_tree
bsdf = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
imgs = {}
for key in ('color', 'rough', 'metal'):
    img = bpy.data.images.new('seat_low_' + key, SIZE, SIZE)
    if key != 'color':
        img.colorspace_settings.name = 'Non-Color'
    t = nt.nodes.new('ShaderNodeTexImage')
    t.image = img
    imgs[key] = t
for lo in lows:
    lo.data.materials.append(mat)

sc.render.engine = 'CYCLES'
sc.cycles.samples = 16
b = sc.render.bake
b.use_selected_to_active = True
b.cage_extrusion = 0.03
b.max_ray_distance = 0.08
b.margin = 8
# metal parts bake black in a color pass: read the metal amount apart (as emission), with metallic off on the source
src_mats = {m for o in high for m in o.data.materials}
metal = {}
for mm in src_mats:
    n = next(n for n in mm.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    sock = n.inputs['Metallic']
    metal[mm] = (n, sock.links[0].from_socket if sock.links else None, sock.default_value)
    for l in list(sock.links):
        mm.node_tree.links.remove(l)
    sock.default_value = 0


def metal_as_light(on):
    for mm, (n, link, value) in metal.items():
        e = n.inputs['Emission Color']
        for l in list(e.links):
            mm.node_tree.links.remove(l)
        n.inputs['Emission Strength'].default_value = 1 if on else 0
        if on and link:
            mm.node_tree.links.new(link, e)
        elif on:
            e.default_value = (value, value, value, 1)


first = True
for lo in lows:
    parts = [o for o in high if is_arm(o) == lo.name.startswith('Armrest')]
    for key, kind in (('color', 'DIFFUSE'), ('rough', 'ROUGHNESS'), ('metal', 'EMIT')):
        metal_as_light(kind == 'EMIT')
        nt.nodes.active = imgs[key]
        only(lo, *parts)
        args = {'type': kind, 'use_clear': first, 'margin': 8}
        if kind == 'DIFFUSE':
            args['pass_filter'] = {'COLOR'}
        bpy.ops.object.bake(**args)
    first = False

# glTF wants roughness in green and metal in blue of one image
def pixels(img):
    a = np.empty(SIZE * SIZE * 4, dtype=np.float32)
    img.pixels.foreach_get(a)
    return a.reshape(-1, 4)


orm = pixels(imgs['rough'].image)
orm[:, 2] = pixels(imgs['metal'].image)[:, 0]
print('LOW metal max', float(orm[:, 2].max()), 'mean', float(orm[:, 2].mean()))
imgs['rough'].image.pixels.foreach_set(orm.ravel())
imgs['rough'].image.update()
imgs['rough'].image.pack()

nt.links.new(imgs['color'].outputs['Color'], bsdf.inputs['Base Color'])
sep = nt.nodes.new('ShaderNodeSeparateColor')
nt.links.new(imgs['rough'].outputs['Color'], sep.inputs['Color'])
nt.links.new(sep.outputs['Green'], bsdf.inputs['Roughness'])
nt.links.new(sep.outputs['Blue'], bsdf.inputs['Metallic'])
only(*lows)
bpy.ops.export_scene.gltf(filepath=out, use_selection=True, export_yup=True, export_image_format='JPEG', export_image_quality=90, export_animations=False)
print('LOW saved', out)
