"""Report what the saved enclosure scene contains and check for interference.

Run:
    blender voice_presence_enclosure.blend --background --python inspect_scene.py

Every component should intersect the printed body with zero volume.  A non-zero
overlap means a part cannot physically be installed.
"""

import bmesh
import bpy

TOLERANCE_MM3 = 0.01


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


print("SCENE_INSPECT_START")
for col in bpy.data.collections:
    print(f"collection={col.name} objects={len(col.objects)}")

body = bpy.data.objects["BODY_PRINT"]
components = bpy.data.collections["03 Components"].objects

print("\n-- placement --")
for obj in sorted(components, key=lambda o: o.name):
    loc = tuple(round(v, 2) for v in obj.location)
    dim = tuple(round(v, 2) for v in obj.dimensions)
    print(f"{obj.name:38} loc={loc} dim={dim}")

lid = bpy.data.objects["LID_PRINT"]
total = 0
for solid in (body, lid):
    print(f"\n-- interference against {solid.name} --")
    clashes = 0
    for obj in sorted(components, key=lambda o: o.name):
        overlap = intersection_volume(obj, solid)
        if overlap > TOLERANCE_MM3:
            clashes += 1
            print(f"CLASH {obj.name:38} overlap={overlap:.3f} mm3")
    total += clashes
    print(f"clashing_components={clashes}/{len(components)}")

# The lid seats on the body across several deliberately coplanar faces.  A
# boolean over coincident faces returns zero-thickness sheets whose "volume" is
# meaningless, so lift the lid clear of its seat first: anything still
# overlapping after that is a genuine collision.
print("\n-- body against lid, lifted 0.1 mm off its seat --")
lid.location.z += 0.1
shell_overlap = intersection_volume(lid, body)
lid.location.z -= 0.1
print(f"body_lid_overlap_mm3={shell_overlap:.3f}")
print(f"total_clashes={total}")
print("SCENE_INSPECT_END")
