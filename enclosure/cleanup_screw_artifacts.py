"""Remove leftover geometry from old screw positions on BODY_PRINT and LID_PRINT.

Run:
    blender voice_presence_enclosure.blend --background --python cleanup_screw_artifacts.py

All cutter locations are world coordinates. Boolean modifiers evaluate targets and
cutters in world space, not in each object's local space.
"""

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


def bool_apply(target, cutter, operation="DIFFERENCE", delete=True):
    prep(target)
    mod = target.modifiers.new(name="CleanupBool", type="BOOLEAN")
    mod.operation = operation
    mod.solver = "EXACT"
    mod.object = cutter
    bpy.ops.object.modifier_apply(modifier=mod.name)
    if delete:
        bpy.data.objects.remove(cutter, do_unlink=True)


def patch_volume(target, name, center, size):
    cutter = add_cube(name, center, size)
    bool_apply(target, cutter, "DIFFERENCE", delete=False)
    bool_apply(target, cutter, "UNION", delete=True)


def count_dimples(obj, z_world=40.0):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    mw = obj.matrix_world
    count = len(
        [
            f
            for f in bm.faces
            if (mw @ f.calc_center_median()).y > 15.8
            and abs((mw @ f.calc_center_median()).z - z_world) < 2.0
            and abs((mw @ f.calc_center_median()).x) > 50.0
            and f.normal.y > 0.9
        ]
    )
    bm.free()
    return count


def count_top_artifacts(obj, y_world=12.0):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    mw = obj.matrix_world
    count = len(
        [
            f
            for f in bm.faces
            if abs((mw @ f.calc_center_median()).y - y_world) < 1.5
            and (mw @ f.calc_center_median()).z > 47.5
            and abs((mw @ f.calc_center_median()).x) > 50.0
        ]
    )
    bm.free()
    return count


def manifold_ok(obj):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.edges.ensure_lookup_table()
    nm = sum(1 for e in bm.edges if not e.is_manifold)
    over = sum(1 for e in bm.edges if len(e.link_faces) > 2)
    bm.free()
    return nm, over


def main():
    body = bpy.data.objects["BODY_PRINT"]
    lid = bpy.data.objects["LID_PRINT"]

    print("before lid usb dimples", count_dimples(lid))
    print("before lid top artifacts", count_top_artifacts(lid))

    for side, x in (("L", -56.0), ("R", 56.0)):
        bool_apply(
            body, add_cube(f"OLD_YBOSS_{side}", (x, 12.0, 40.0), (10.0, 6.5, 10.0))
        )

    for side, x in (("L", -55.5), ("R", 55.5)):
        patch_volume(body, f"RIM_PATCH_{side}", (x, 12.0, 45.0), (9.0, 5.5, 5.5))

    for side, x in (("L", -53.5), ("R", 53.5)):
        patch_volume(lid, f"OLD_USB_{side}", (x, 14.5, 40.0), (12.0, 6.5, 10.0))
        patch_volume(lid, f"OLD_TOP_{side}", (x, 12.0, 47.2), (12.0, 8.0, 6.0))

    for side, x in (("L", -53.5), ("R", 53.5)):
        bool_apply(
            lid, add_cube(f"USB_TRIM_{side}", (x, 17.0, 40.0), (12.0, 4.0, 12.0))
        )
        bool_apply(
            lid, add_cube(f"TOP_TRIM_{side}", (x, 12.0, 49.0), (12.0, 10.0, 4.0))
        )

    for side, x in (("L", -59.0), ("R", 59.0)):
        bool_apply(body, add_cube(f"RIM_TRIM_{side}", (x, 12.0, 45.0), (6.0, 6.0, 8.0)))

    for side, x in (("L", -59.5), ("R", 59.5)):
        bool_apply(
            lid, add_cube(f"WIDTH_TRIM_{side}", (x, 0.0, 24.0), (4.0, 40.0, 52.0))
        )

    print("after body nm/over", manifold_ok(body))
    print("after lid nm/over", manifold_ok(lid))
    print("after lid usb dimples", count_dimples(lid))
    print("after lid top artifacts", count_top_artifacts(lid))

    bpy.ops.wm.save_mainfile(filepath=str(BLEND))
    print("saved", BLEND)


if __name__ == "__main__":
    main()
