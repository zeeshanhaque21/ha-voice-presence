"""Measure whether a USB-C cable can actually reach the ESP32 socket.

Builds the swept envelope a plug must occupy, from outside the shell through to
the socket face, and intersects it with both printed parts.  Any non-zero
volume is plastic standing in the cable's way.

Run:
    blender voice_presence_enclosure.blend --background --python probe_overlap.py
"""

import bmesh
import bpy

# The plug direction is stated rather than inferred.  Guessing it from the
# socket's coordinates picks the wrong wall whenever the board sits near a
# corner, which silently probes solid plastic and reports a false obstruction.
PLUG_AXIS = 1  # Y
PLUG_SIGN = 1  # towards +Y, the lid's rear panel
REAR_INNER_Y = 32.0 / 2 - 2.4

usb = bpy.data.objects["ESP32S3_usb_c"]


def volume(obj):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.transform(obj.matrix_world)
    value = abs(bm.calc_volume(signed=True))
    bm.free()
    return value


def intersection(envelope, solid):
    probe = envelope.copy()
    probe.data = envelope.data.copy()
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


print("PROBE_START")
print(f"usb_socket_center={tuple(round(v, 2) for v in usb.location)}")
print(f"usb_socket_dims={tuple(round(v, 2) for v in usb.dimensions)}")

# Fail loudly if the board has been moved away from the wall the aperture is
# cut in, instead of quietly measuring the wrong direction.
socket_face = usb.location[PLUG_AXIS] + PLUG_SIGN * usb.dimensions[PLUG_AXIS] / 2
setback = REAR_INNER_Y - socket_face
print(f"socket_face_y={socket_face:.2f} setback_from_rear_wall_mm={setback:.2f}")
assert -0.5 <= setback <= 3.0, "socket is not presented to the rear panel"

# Overmold envelope of a typical USB-C cable: 13 x 8 mm cross section, run from
# the socket face outward well clear of the shell.
run = 40.0
size = [13.0, 13.0, 8.0]
size[PLUG_AXIS] = run
location = list(usb.location)
location[PLUG_AXIS] = socket_face + PLUG_SIGN * (run / 2 - 2.0)

bpy.ops.mesh.primitive_cube_add(size=1, location=location)
envelope = bpy.context.object
envelope.name = "usb_cable_envelope"
envelope.dimensions = size
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
print(f"envelope_axis={'XYZ'[PLUG_AXIS]} center={tuple(round(v, 2) for v in location)}")

for name in ("BODY_PRINT", "LID_PRINT"):
    blocked = intersection(envelope, bpy.data.objects[name])
    print(f"{name}_blocking_volume_mm3={blocked:.3f}")
print("PROBE_END")
