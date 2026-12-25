"""
Low character maker v1.0.0 - SilVRCine
Writes <name>_low.glb next to a character: same part names, far fewer triangles, for people sitting far away.
  blender --background --factory-startup --python make_char_low_v1.0.0.py -- char.glb
The original file is never modified.
"""
import sys
import bpy

src = sys.argv[sys.argv.index('--') + 1]
# triangles to keep per part (parts not listed keep their mesh)
KEEP = {'head': 60, 'hair': 48, 'body': 60, 'eyes': 8, 'cap': 18, 'handL': 12, 'handR': 12, 'footL': 12, 'footR': 12, 'arms': 24, 'shirt_stripe2': 40}
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
total = 0
for o in [o for o in bpy.data.objects if o.type == 'MESH']:
    bpy.ops.object.select_all(action='DESELECT')
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.mesh.remove_doubles(threshold=0.0005)
    bpy.ops.mesh.quads_convert_to_tris()
    bpy.ops.object.mode_set(mode='OBJECT')
    before = len(o.data.polygons)
    want = KEEP.get(o.name, before)
    if want < before:
        m = o.modifiers.new('low', 'DECIMATE')
        m.ratio = want / before
        m.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier='low')
    total += len(o.data.polygons)
    print('LOW', o.name, before, '->', len(o.data.polygons))
out = src[:-4] + '_low.glb'
bpy.ops.export_scene.gltf(filepath=out, export_yup=True, export_materials='NONE', export_animations=False)
print('LOW total', total, out)
