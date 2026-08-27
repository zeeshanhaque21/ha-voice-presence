"""Try to pull every component out of the closed enclosure.

Run:
    blender voice_presence_enclosure.blend --background --python probe_capture.py

Zero interference only proves that parts fit.  It says nothing about whether
they are held, which is the whole claim of a screwless design.  This probe
walks each component group outwards along all six axes in small steps and
reports how far it travels before printed plastic stops it.

A group that reaches the end of its sweep without colliding is not captured on
that axis, and the design needs a feature there.  Some free travel is expected
and harmless: a board that can lift 1.8 mm and then hits its retaining lips is
captured, it just rattles.
"""

import sys
from pathlib import Path

import bmesh
import bpy

sys.path.insert(0, str(Path(bpy.data.filepath).parent))
from build_enclosure import (
    CONFIG,
)

STEP_MM = 0.3
SWEEP_MM = 6.0
TOLERANCE_MM3 = 0.05

# Components are rigid assemblies of many small meshes, so they have to be
# swept as groups rather than individually.
GROUPS = {
    "speaker": "SPK_",
    "radar LD2410C": "LD2410C_",
    "left microphone INMP441": "INMP441_L_",
    "right microphone INMP441": "INMP441_R_",
    "amplifier MAX98357": "MAX98357_",
    "ESP32-S3": "ESP32S3_",
}
AXES = (
    ("-X", (-1, 0, 0)),
    ("+X", (1, 0, 0)),
    ("-Y toward front", (0, -1, 0)),
    ("+Y toward rear", (0, 1, 0)),
    ("-Z toward floor", (0, 0, -1)),
    ("+Z toward lid", (0, 0, 1)),
)

# Retention and assembly pull in opposite directions: every lip that captures a
# part is a candidate for blocking the part going in.  These are the reverse of
# each part's installation move, checked against the body alone because that is
# the real assembly condition, with the lid off.
#
# The third value is the travel the part actually needs, the fourth selects
# which printed part exists during that assembly move, and the fifth is a
# deliberate lateral service offset before the axial move.  Most parts install
# into the body with the lid off.  The microphones are carried by the lid itself
# and slide forward out of its C channels while the lid is off the body.
#
# Each microphone has a one-sided detent.  The channel is 14.7 mm wide around a
# 14.0 mm disc and the detent narrows it to 14.2 mm, so a 0.2 mm nudge toward
# the enclosure centre clears the latch without flexing printed plastic.  A
# straight pull remains captured, which is exactly the service distinction this
# probe should enforce.
OPEN_FACE_MM = 12.0
MIC_EXIT_MM = CONFIG["mic_diameter"] + CONFIG["fit"] + 0.5
EXTRACTION = {
    "speaker": (
        "+Z, up out of its channels",
        (0, 0, 1),
        OPEN_FACE_MM,
        "body",
        (0, 0, 0),
    ),
    "radar LD2410C": (
        "+Z, up out of its channel",
        (0, 0, 1),
        OPEN_FACE_MM,
        "body",
        (0, 0, 0),
    ),
    "left microphone INMP441": (
        "-Y, forward out of its lid pocket",
        (0, -1, 0),
        MIC_EXIT_MM,
        "lid",
        (0.2, 0, 0),
    ),
    "right microphone INMP441": (
        "-Y, forward out of its lid pocket",
        (0, -1, 0),
        MIC_EXIT_MM,
        "lid",
        (-0.2, 0, 0),
    ),
    "amplifier MAX98357": (
        "+Y, back out of its pocket",
        (0, 1, 0),
        OPEN_FACE_MM,
        "body",
        (0, 0, 0),
    ),
    "ESP32-S3": (
        "+Y, back out of its pocket",
        (0, 1, 0),
        OPEN_FACE_MM,
        "body",
        (0, 0, 0),
    ),
}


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


def hits_plastic(objects, solids):
    for obj in objects:
        for solid in solids:
            if intersection_volume(obj, solid) > TOLERANCE_MM3:
                return True
    return False


def free_travel(objects, solids, axis, sweep=SWEEP_MM):
    """Distance the group moves along axis before touching body or lid."""
    origins = [obj.location.copy() for obj in objects]
    travelled = 0.0
    try:
        steps = int(sweep / STEP_MM)
        for i in range(1, steps + 1):
            distance = i * STEP_MM
            for obj, origin in zip(objects, origins):
                obj.location = (
                    origin[0] + axis[0] * distance,
                    origin[1] + axis[1] * distance,
                    origin[2] + axis[2] * distance,
                )
            bpy.context.view_layer.update()
            if hits_plastic(objects, solids):
                return distance - STEP_MM, True
            travelled = distance
    finally:
        for obj, origin in zip(objects, origins):
            obj.location = origin
        bpy.context.view_layer.update()
    return travelled, False


def service_travel(objects, solid, axis, preoffset, sweep):
    """Apply a deliberate service nudge, then measure the axial path."""
    original = [obj.location.copy() for obj in objects]
    try:
        for obj, origin in zip(objects, original):
            obj.location = (
                origin[0] + preoffset[0],
                origin[1] + preoffset[1],
                origin[2] + preoffset[2],
            )
        bpy.context.view_layer.update()
        if hits_plastic(objects, [solid]):
            return 0.0, True, False
        travel, blocked = free_travel(objects, [solid], axis, sweep=sweep)
        return travel, blocked, True
    finally:
        for obj, origin in zip(objects, original):
            obj.location = origin
        bpy.context.view_layer.update()


print("CAPTURE_PROBE_START")
body = bpy.data.objects["BODY_PRINT"]
lid = bpy.data.objects["LID_PRINT"]
solids = [body, lid]
components = list(bpy.data.collections["03 Components"].objects)

print("\n== retention, lid closed ==")
escapes = 0
for label, prefix in GROUPS.items():
    group = [obj for obj in components if obj.name.startswith(prefix)]
    print(f"\n{label} ({len(group)} meshes)")
    for axis_name, axis in AXES:
        travel, blocked = free_travel(group, solids, axis)
        if blocked:
            print(f"  {axis_name:16} captured, {travel:.1f} mm free play")
        else:
            escapes += 1
            print(
                f"  {axis_name:16} ESCAPES, clear for the full {SWEEP_MM:.0f} mm sweep"
            )

print("\n== assembly, lid off: can each part still get in? ==")
blocked_paths = 0
for label, prefix in GROUPS.items():
    group = [obj for obj in components if obj.name.startswith(prefix)]
    axis_name, axis, needed, assembly_part, preoffset = EXTRACTION[label]
    assembly_solid = body if assembly_part == "body" else lid
    travel, blocked, nudge_clear = service_travel(
        group,
        assembly_solid,
        axis,
        preoffset,
        sweep=max(needed, OPEN_FACE_MM),
    )
    nudge = ""
    if preoffset != (0, 0, 0):
        nudge = f" after {abs(preoffset[0]):.1f} mm lateral nudge"
    if not nudge_clear:
        blocked_paths += 1
        print(f"{label:22} BLOCKED by service nudge{nudge}")
        continue
    if not blocked:
        print(f"{label:22} clear{nudge}, needs {needed:.1f} mm along {axis_name}")
    elif travel >= needed:
        print(
            f"{label:22} ok{nudge}, {travel:.1f} mm available and {needed:.1f} mm needed "
            f"along {axis_name}"
        )
    else:
        blocked_paths += 1
        print(
            f"{label:22} BLOCKED, only {travel:.1f} mm available of {needed:.1f} mm needed "
            f"along {axis_name}"
        )

print(f"\nunrestrained_axes={escapes}")
print(f"blocked_insertion_paths={blocked_paths}")
print("CAPTURE_PROBE_END")
