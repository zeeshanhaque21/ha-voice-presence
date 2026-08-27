"""Move the two functional rear screws inward: (x=+/-53.5, z=9) -> (x=+/-51.0, z=9).

The old counterbores clipped the lid's side faces at x=+/-55.25 (1.45 mm of the
3.2 mm-radius circle hung off the panel). New centers leave a 1.05 mm margin.

Also erases the vestigial circle imprints at (+/-53.06, z=39.9): they have no
counterbore recess, no through hole, and no body boss behind them.

The body's screw block is rebuilt as a solid rectangular lobe, which both plugs
the old pilot bore (its wall was exactly tangent to the new pilot at x=52.25,
which produced degenerate boolean geometry) and gives the new pilot full radial
support.

All coordinates are world space. Must run headless (booleans applied through a
live blender-mcp session were unreliable on this mesh):

    /Applications/Blender.app/Contents/MacOS/Blender \
        voice_presence_enclosure.blend --background --python move_rear_screws.py
"""

from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

BLEND = Path(__file__).resolve().parent / "voice_presence_enclosure.blend"

NEW_X = 51.0
LOWER_Z = 9.0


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


def add_cyl(name, r, depth, loc):
    # axis along world Y (the screw axis)
    bpy.ops.mesh.primitive_cylinder_add(
        radius=r, depth=depth, location=loc, rotation=(1.5707963, 0, 0), vertices=48
    )
    obj = bpy.context.active_object
    obj.name = name
    return obj


def bool_apply(target, cutter, operation="DIFFERENCE", delete=True):
    prep(target)
    mod = target.modifiers.new(name="ScrewBool", type="BOOLEAN")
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


def heal(obj):
    """Merge near-coincident verts and fill boundary holes the EXACT boolean
    solver occasionally leaves at pre-existing sliver geometry."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0005)
    boundary = [e for e in bm.edges if len(e.link_faces) == 1]
    if boundary:
        bmesh.ops.holes_fill(bm, edges=boundary, sides=16)
    bm.to_mesh(obj.data)
    bm.free()


def manifold_counts(obj):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    nm = sum(1 for e in bm.edges if not e.is_manifold)
    bm.free()
    return nm


def ray_hits(obj_name, x, z):
    """Y-crossings of the vertical screw-axis line, from outside (y=17) inward."""
    deps = bpy.context.evaluated_depsgraph_get()
    ob = bpy.data.objects[obj_name].evaluated_get(deps)
    mwi = ob.matrix_world.inverted()
    mw = ob.matrix_world
    o = Vector((x, 17.0, z))
    d = Vector((0, -1, 0))
    hits = []
    for _ in range(40):
        ok, loc, _n, _i = ob.ray_cast(mwi @ o, (mwi.to_3x3() @ d).normalized())
        if not ok:
            break
        w = mw @ loc
        hits.append(round(w.y, 2))
        o = w + d * 0.001
        if w.y < -2:
            break
    return hits


def main():
    body = bpy.data.objects["BODY_PRINT"]
    lid = bpy.data.objects["LID_PRINT"]
    lid_nm_before = manifold_counts(lid)

    for sgn, side in ((1, "R"), (-1, "L")):
        nx = sgn * NEW_X

        # --- LID: fill old lower cbore + clearance + edge notch, trim flush.
        patch_volume(
            lid, f"FILL_LOW_{side}", (sgn * 53.3, 14.9, LOWER_Z), (7.0, 3.8, 8.0)
        )
        bool_apply(
            lid,
            add_cube(
                f"TRIM_OUT_LOW_{side}", (sgn * 53.0, 17.0, LOWER_Z), (10.0, 2.0, 10.0)
            ),
        )
        bool_apply(
            lid,
            add_cube(
                f"TRIM_SIDE_LOW_{side}", (sgn * 56.65, 15.0, 8.85), (2.8, 6.0, 9.3)
            ),
        )
        bool_apply(
            lid,
            add_cube(
                f"TRIM_IN_LOW_{side}", (sgn * 52.5, 12.8, LOWER_Z), (7.0, 1.6, 10.0)
            ),
        )

        # --- LID: erase vestigial upper imprint circle (flush, no real hole).
        patch_volume(lid, f"FILL_UP_{side}", (sgn * 53.05, 14.9, 39.9), (7.5, 3.8, 7.4))
        bool_apply(
            lid,
            add_cube(f"TRIM_OUT_UP_{side}", (sgn * 53.0, 17.0, 39.9), (10.0, 2.0, 9.0)),
        )
        bool_apply(
            lid,
            add_cube(
                f"TRIM_SIDE_UP_{side}", (sgn * 56.65, 15.0, 39.65), (2.8, 6.0, 9.3)
            ),
        )
        bool_apply(
            lid,
            add_cube(f"TRIM_IN_UP_{side}", (sgn * 52.5, 12.8, 39.9), (7.0, 1.6, 8.0)),
        )

        # --- LID: new counterbore (r3.2, floor at y=14.6) + clearance (r1.7).
        bool_apply(lid, add_cyl(f"NEW_CBORE_{side}", 3.2, 2.6, (nx, 15.9, LOWER_Z)))
        bool_apply(lid, add_cyl(f"NEW_CLEAR_{side}", 1.7, 2.6, (nx, 13.75, LOWER_Z)))

        # --- BODY: rebuild screw block solid (plugs old bore), drill new pilot.
        patch_volume(
            body, f"BOSSBLOCK_{side}", (sgn * 51.25, 10.1, 9.05), (7.5, 6.6, 7.1)
        )
        bool_apply(body, add_cyl(f"NEW_PILOT_{side}", 1.25, 7.6, (nx, 10.2, LOWER_Z)))

    heal(lid)  # body stays manifold on its own; remove_doubles harms its seams

    # --- Verification. Save only if every check passes.
    checks = []
    for sgn in (1, -1):
        ox, nx = sgn * 53.5, sgn * NEW_X
        # (55.0, z9) is inside the old cbore but outside the new one.
        checks.append(
            (
                "lid old site filled",
                ray_hits("LID_PRINT", sgn * 55.0, LOWER_Z)[:2] == [16.0, 13.6],
            )
        )
        checks.append(
            (
                "lid upper imprint flush",
                ray_hits("LID_PRINT", sgn * 53.06, 39.87)[:2] == [16.0, 13.6],
            )
        )
        checks.append(
            ("lid new clearance open", ray_hits("LID_PRINT", nx, LOWER_Z)[:1] != [14.6])
        )
        checks.append(
            (
                "lid new cbore floor",
                ray_hits("LID_PRINT", nx + sgn * 2.5, LOWER_Z)[:2] == [14.6, 13.6],
            )
        )
        checks.append(
            (
                "body block solid",
                ray_hits("BODY_PRINT", nx + sgn * 2.0, LOWER_Z)[:1] == [13.4],
            )
        )
        body_axis = ray_hits("BODY_PRINT", nx, LOWER_Z)
        checks.append(("body pilot open", not body_axis or body_axis[0] < 7.0))
        checks.append(
            ("body old bore plugged", ray_hits("BODY_PRINT", ox, LOWER_Z)[:1] == [13.4])
        )
    checks.append(("body manifold", manifold_counts(body) == 0))
    lid_nm_after = manifold_counts(lid)
    if lid_nm_after > lid_nm_before:
        bm = bmesh.new()
        bm.from_mesh(lid.data)
        mw = lid.matrix_world
        for e in bm.edges:
            if not e.is_manifold:
                a, b = (mw @ e.verts[0].co), (mw @ e.verts[1].co)
                print(
                    f"  lid nm edge ({a.x:.2f},{a.y:.2f},{a.z:.2f})-({b.x:.2f},{b.y:.2f},{b.z:.2f}) lf={len(e.link_faces)}"
                )
        bm.free()
    checks.append(("lid manifold not worse", lid_nm_after <= lid_nm_before))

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
