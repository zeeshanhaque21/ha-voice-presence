"""Remove the old-countersink shell bulging through the lid's side faces at
(x=+/-55.25..56.9, y 5.5..13.2, z 44.4..46) - remnant of the y=9.5 top screw
hole saga. Hidden by the body's rim when assembled; visible with body hidden.

Run headless:
    /Applications/Blender.app/Contents/MacOS/Blender \
        voice_presence_enclosure.blend --background --python cleanup_side_bulge.py
"""

from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

BLEND = Path(__file__).resolve().parent / "voice_presence_enclosure.blend"


def prep(obj):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    if bpy.context.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")


def bool_diff_cube(target, loc, dim):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    cutter = bpy.context.active_object
    cutter.dimensions = dim
    prep(target)
    mod = target.modifiers.new(name="B", type="BOOLEAN")
    mod.operation = "DIFFERENCE"
    mod.solver = "EXACT"
    mod.object = cutter
    bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.data.objects.remove(cutter, do_unlink=True)


def purge_verts(lid):
    bm = bmesh.new()
    bm.from_mesh(lid.data)
    mw = lid.matrix_world
    doomed = [
        v
        for v in bm.verts
        if abs((mw @ v.co).x) > 55.26
        and 5.5 < (mw @ v.co).y < 13.2
        and 44.25 < (mw @ v.co).z < 46.05
    ]
    bmesh.ops.delete(bm, geom=doomed, context="VERTS")
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0005)
    boundary = [e for e in bm.edges if len(e.link_faces) == 1]
    if boundary:
        res = bmesh.ops.holes_fill(bm, edges=boundary, sides=0)
        if res.get("faces"):
            bmesh.ops.triangulate(bm, faces=res["faces"])
    bm.to_mesh(lid.data)
    bm.free()
    return len(doomed)


def probe():
    deps = bpy.context.evaluated_depsgraph_get()
    ob = bpy.data.objects["LID_PRINT"].evaluated_get(deps)
    mwi = ob.matrix_world.inverted()
    mw = ob.matrix_world
    worst = 0.0
    for sgn in (1, -1):
        for y in (6.5, 7.5, 9.5, 11.0, 12.0):
            for z in (44.6, 45.0, 45.4, 45.8):
                ok, loc, _n, _i = ob.ray_cast(
                    mwi @ Vector((sgn * 70.0, y, z)),
                    (mwi.to_3x3() @ Vector((-sgn, 0, 0))).normalized(),
                )
                if ok:
                    worst = max(worst, abs((mw @ loc).x))
    return worst


def nm(obj):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    n = sum(1 for e in bm.edges if not e.is_manifold)
    bm.free()
    return n


def main():
    lid = bpy.data.objects["LID_PRINT"]
    nm0 = nm(lid)
    for sgn in (1, -1):
        bool_diff_cube(lid, (sgn * 56.35, 9.35, 45.17), (2.2, 7.7, 1.75))
    w = probe()
    print("after boolean, worst |x| =", round(w, 2), "nm:", nm(lid))
    if w > 55.30 or nm(lid) > nm0:
        print("boolean insufficient; vertex purge fallback")
        n = purge_verts(lid)
        w = probe()
        print("purged", n, "verts; worst |x| =", round(w, 2), "nm:", nm(lid))
    ok = w <= 55.30 and nm(lid) <= nm0
    print("PASS" if ok else "FAIL", "side flush + manifold")
    if ok:
        bpy.ops.wm.save_mainfile(filepath=str(BLEND))
        print("saved", BLEND)
    else:
        print("NOT SAVED")


if __name__ == "__main__":
    main()
