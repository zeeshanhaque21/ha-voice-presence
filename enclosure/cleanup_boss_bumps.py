"""Remove bore-remnant bumps on the body's vertical lid-boss columns.

The old rear screw pilots (axis Y at z=9 and z=40, x=+/-53.5) drilled into the
vertical boss columns at (x=+/-53.5, y=1.0, r3.25). Leftovers on each column's
rear flank: protruding tube rims (~0.5 mm, the visible bumps), a through
tunnel at z=40, and a dimple at z=9.

Per side: union plugs through the tunnels/dimples, then shave everything
outside the column's cylindrical surface with a shaped cutter (cube minus the
column cylinder), leaving the curved flank flush.

Run headless:
    /Applications/Blender.app/Contents/MacOS/Blender \
        voice_presence_enclosure.blend --background --python cleanup_boss_bumps.py
"""

import math
from pathlib import Path

import bmesh
import bpy

BLEND = Path(__file__).resolve().parent / "voice_presence_enclosure.blend"


def prep(obj):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    if bpy.context.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")


def add_cube(name, loc, dim):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    obj = bpy.context.active_object
    obj.name = name
    obj.dimensions = dim
    return obj


def add_cyl(name, r, depth, loc, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cylinder_add(
        radius=r, depth=depth, location=loc, rotation=rot, vertices=64
    )
    obj = bpy.context.active_object
    obj.name = name
    return obj


def bool_apply(target, cutter, operation="DIFFERENCE", delete=True):
    prep(target)
    mod = target.modifiers.new(name="BumpBool", type="BOOLEAN")
    mod.operation = operation
    mod.solver = "EXACT"
    mod.object = cutter
    bpy.ops.object.modifier_apply(modifier=mod.name)
    if delete:
        bpy.data.objects.remove(cutter, do_unlink=True)


def manifold_counts(obj):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    nm = sum(1 for e in bm.edges if not e.is_manifold)
    bm.free()
    return nm


def ring_stubs(obj):
    """Count small ring/peg features near the four bore sites on the column
    flank (y around 3.4..5, small radius around x=+/-53.5)."""
    from collections import defaultdict

    vs = [obj.matrix_world @ v.co for v in obj.data.vertices]
    sel = defaultdict(list)
    for v in vs:
        if (
            3.3 < v.y < 5.2
            and abs(abs(v.x) - 53.5) < 1.6
            and (6.5 < v.z < 11.5 or 37.5 < v.z < 42.5)
        ):
            sel[round(v.z, 1)].append(v)
    rings = 0
    for g in sel.values():
        if len(g) < 5:
            continue
        for sx in (1, -1):
            grp = [v for v in g if sx * v.x > 0]
            if len(grp) < 5:
                continue
            cx = sum(v.x for v in grp) / len(grp)
            cy = sum(v.y for v in grp) / len(grp)
            rs = [math.hypot(v.x - cx, v.y - cy) for v in grp]
            if 0.2 < max(rs) < 1.3:
                rings += 1
    return rings


def main():
    body = bpy.data.objects["BODY_PRINT"]
    print("stub verts before:", ring_stubs(body))

    for sgn in (1, -1):
        # plugs through both bore sites (tunnel at z=40, dimple at z=9)
        for z0 in (9.0, 40.0):
            bool_apply(
                body,
                add_cyl(
                    "BUMP_PLUG", 1.4, 5.4, (sgn * 53.5, 2.1, z0), rot=(1.5707963, 0, 0)
                ),
                "UNION",
            )
        # shaped cutter: cube over the rear flank minus the column cylinder
        cutter = add_cube("SHAVE", (sgn * 53.0, 4.3, 24.25), (5.0, 2.2, 37.5))
        col = add_cyl("COLBITE", 3.24, 50.0, (sgn * 53.5, 1.0, 24.0))
        bool_apply(cutter, col, "DIFFERENCE")
        bool_apply(body, cutter, "DIFFERENCE")

    print("stub verts after:", ring_stubs(body))
    checks = [
        ("bumps gone", ring_stubs(body) == 0),
        ("body manifold", manifold_counts(body) == 0),
    ]
    ok = True
    for name, passed in checks:
        print(("PASS" if passed else "FAIL"), name)
        ok = ok and passed
    if ok:
        bpy.ops.wm.save_mainfile(filepath=str(BLEND))
        print("saved", BLEND)
    else:
        print("NOT SAVED: verification failed")


if __name__ == "__main__":
    main()
