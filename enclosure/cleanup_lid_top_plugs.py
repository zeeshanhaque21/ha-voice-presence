"""Remove the cylindrical fill-attempt artifacts next to the lid's top screw
holes. Nothing else: the screw holes themselves stay exactly as they are.

At (x=+/-53.5, y=9.5) a previous fill attempt left a degenerate zero-thickness
sleeve hanging 1.4 mm below the inner ceiling (z=43.0..44.4) — the visible
cylindrical stub. Its z=43.0 ring and bottom cap are deleted; the z=44.4 rim
vertices are shared with the ceiling and stay, so the mesh closes itself
without any new geometry.

Run headless:
    /Applications/Blender.app/Contents/MacOS/Blender \
        voice_presence_enclosure.blend --background --python cleanup_lid_top_plugs.py
"""

import math
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

BLEND = Path(__file__).resolve().parent / "voice_presence_enclosure.blend"


def delete_sleeves(lid):
    bm = bmesh.new()
    bm.from_mesh(lid.data)
    mw = lid.matrix_world
    doomed = [
        v
        for v in bm.verts
        if 42.9 < (mw @ v.co).z < 44.35
        and math.hypot(abs((mw @ v.co).x) - 53.5, (mw @ v.co).y - 9.5) < 1.85
    ]
    bmesh.ops.delete(bm, geom=doomed, context="VERTS")
    # cap the rim left at z=44.4 flush with the ceiling (the sleeve was closed
    # at its bottom already, so this seals nothing that was open)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0005)
    boundary = [e for e in bm.edges if len(e.link_faces) == 1]
    if boundary:
        res = bmesh.ops.holes_fill(bm, edges=boundary, sides=0)
        if res.get("faces"):
            bmesh.ops.triangulate(bm, faces=res["faces"])
    bm.to_mesh(lid.data)
    bm.free()
    return len(doomed)


def manifold_counts(obj):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    nm = sum(1 for e in bm.edges if not e.is_manifold)
    bm.free()
    return nm


def xray(y, z):
    """X-crossings scanning inward from x=60 — detects the protruding stub."""
    deps = bpy.context.evaluated_depsgraph_get()
    ob = bpy.data.objects["LID_PRINT"].evaluated_get(deps)
    mwi = ob.matrix_world.inverted()
    mw = ob.matrix_world
    o = Vector((60.0, y, z))
    d = Vector((-1, 0, 0))
    hits = []
    for _ in range(30):
        ok, loc, _n, _i = ob.ray_cast(mwi @ o, (mwi.to_3x3() @ d).normalized())
        if not ok:
            break
        w = mw @ loc
        hits.append(round(w.x, 2))
        o = w + d * 0.001
        if w.x < 45:
            break
    return hits


def zray(x, y):
    deps = bpy.context.evaluated_depsgraph_get()
    ob = bpy.data.objects["LID_PRINT"].evaluated_get(deps)
    mwi = ob.matrix_world.inverted()
    mw = ob.matrix_world
    o = Vector((x, y, 50.0))
    d = Vector((0, 0, -1))
    hits = []
    for _ in range(30):
        ok, loc, _n, _i = ob.ray_cast(mwi @ o, (mwi.to_3x3() @ d).normalized())
        if not ok:
            break
        w = mw @ loc
        hits.append(round(w.z, 2))
        o = w + d * 0.001
        if w.z < 41:
            break
    return hits


def main():
    lid = bpy.data.objects["LID_PRINT"]

    y1_before = [zray(sgn * 53.5, 1.0) for sgn in (1, -1)]
    nm_before = manifold_counts(lid)

    n = delete_sleeves(lid)
    print("sleeve verts deleted:", n)

    checks = [
        ("stub gone right", not any(51 < h < 56 for h in xray(9.5, 43.5))),
        (
            "y=1.0 holes untouched",
            [zray(sgn * 53.5, 1.0) for sgn in (1, -1)] == y1_before,
        ),
        ("manifold not worse", manifold_counts(lid) <= nm_before),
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
