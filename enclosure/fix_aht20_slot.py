"""Fix the AHT20+BMP280 vent slots in BODY_PRINT's front wall.

History: the original slots were blind (zero-thickness membrane at y=-13.6)
and the sensor chips collided with the wall. A first repair cut per-chip
pockets and membrane punches, which left ugly stepped compound openings on
the inside face.

Current approach: one clean rectangular tray cut into the wall's back half
(y -14.95..-13.6, leaving a 1.05mm outer skin), spanning all three slots and
both chip footprints, with z edges exactly on the slot edges (6.1..13.1).
Inside face shows a single neat rectangle; outside is unchanged; chips
(tips y=-14.6) clear; slots vent through the tray.

Run headless:
    /Applications/Blender.app/Contents/MacOS/Blender \
        voice_presence_enclosure.blend --background --python fix_aht20_slot.py
"""

from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

BLEND = Path(__file__).resolve().parent / "voice_presence_enclosure.blend"


def diff_cube(target, lo, hi):
    cx = [(a + b) / 2 for a, b in zip(lo, hi)]
    bpy.ops.mesh.primitive_cube_add(size=1, location=cx)
    cut = bpy.context.active_object
    cut.dimensions = [b - a for a, b in zip(lo, hi)]
    bpy.ops.object.select_all(action="DESELECT")
    target.select_set(True)
    bpy.context.view_layer.objects.active = target
    m = target.modifiers.new(name="B", type="BOOLEAN")
    m.operation = "DIFFERENCE"
    m.solver = "EXACT"
    m.object = cut
    bpy.ops.object.modifier_apply(modifier=m.name)
    bpy.data.objects.remove(cut, do_unlink=True)


def main():
    body = bpy.data.objects["BODY_PRINT"]
    diff_cube(body, (-53.30, -14.95, 6.10), (-42.40, -13.30, 13.10))

    deps = bpy.context.evaluated_depsgraph_get()
    be = body.evaluated_get(deps)
    mwi = be.matrix_world.inverted()
    mw = be.matrix_world

    def yhits(x, z):
        o = Vector((x, -30.0, z))
        d = Vector((0, 1, 0))
        hits = []
        for _ in range(20):
            ok, loc, _n, _i = be.ray_cast(mwi @ o, (mwi.to_3x3() @ d).normalized())
            if not ok:
                break
            w = mw @ loc
            hits.append(round(w.y, 2))
            o = w + d * 0.001
            if w.y > 0:
                break
        return hits

    checks = []
    for x in (-51.0, -47.3, -43.4):
        h = yhits(x, 11.0)
        checks.append(
            (f"slot vents through at x={x} (hits {h})", (not h) or h[0] > -13.0)
        )
    # tray floor must sit at -14.95 behind the ribs (outer skin intact)
    h = yhits(-45.3, 11.0)  # rib between slots 2 and 3
    checks.append(
        (
            f"rib skin intact (hits {h})",
            bool(h) and h[0] == -16.0 and (len(h) < 2 or h[1] <= -14.9),
        )
    )
    bm = bmesh.new()
    bm.from_mesh(body.data)
    nm = sum(1 for e in bm.edges if not e.is_manifold)
    bm.free()
    checks.append(("manifold", nm == 0))

    ok = True
    for name, passed in checks:
        print(("PASS" if passed else "FAIL"), name)
        ok = ok and passed
    if ok:
        bpy.ops.wm.save_mainfile(filepath=str(BLEND))
        print("saved", BLEND)
    else:
        print("NOT SAVED")


if __name__ == "__main__":
    main()
