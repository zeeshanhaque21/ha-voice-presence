"""Identify which mesh blocks either microphone's lid-pocket insertion path.

Run:
    blender voice_presence_enclosure.blend --background --python probe_mic_path.py

The capture probe reports a group result, so it does not say whether the disc,
MEMS can, or one of the soldered pins is catching.  The microphones now slide
toward the front (-Y) out of C channels carried by the lid, so this walks every
submesh separately against the lid.
"""

import bmesh
import bpy

STEP_MM = 0.3
SWEEP_MM = 16.0
TOLERANCE_MM3 = 0.05


def volume(obj):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.transform(obj.matrix_world)
    value = bm.calc_volume(signed=True)
    bm.free()
    return abs(value)


def intersection_volume(component, solid):
    probe = component.copy()
    probe.data = component.data.copy()
    bpy.context.scene.collection.objects.link(probe)
    mod = probe.modifiers.new("probe", "BOOLEAN")
    mod.operation = "INTERSECT"
    mod.solver = "EXACT"
    mod.object = solid
    bpy.context.view_layer.objects.active = probe
    bpy.ops.object.modifier_apply(modifier=mod.name)
    result = volume(probe) if probe.data.polygons else 0.0
    mesh = probe.data
    bpy.data.objects.remove(probe, do_unlink=True)
    bpy.data.meshes.remove(mesh)
    return result


print("MIC_PATH_START")
lid = bpy.data.objects["LID_PRINT"]
group = [
    o
    for o in bpy.data.collections["03 Components"].objects
    if o.name.startswith("INMP441_")
]

origins = {obj.name: obj.location.copy() for obj in group}
steps = int(SWEEP_MM / STEP_MM)
for obj in group:
    origin = origins[obj.name]
    first_hit = None
    for i in range(1, steps + 1):
        distance = i * STEP_MM
        obj.location = (origin[0], origin[1] - distance, origin[2])
        bpy.context.view_layer.update()
        if intersection_volume(obj, lid) > TOLERANCE_MM3:
            first_hit = distance
            break
    obj.location = origin
    bpy.context.view_layer.update()
    y_span = (
        round(origin[1] - obj.dimensions[1] / 2, 2),
        round(origin[1] + obj.dimensions[1] / 2, 2),
    )
    if first_hit is None:
        print(f"{obj.name:24} clear {SWEEP_MM:.1f} mm   y={y_span}")
    else:
        print(f"{obj.name:24} HITS at {first_hit:.1f} mm  y={y_span}")
print("MIC_PATH_END")
