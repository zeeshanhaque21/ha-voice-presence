"""Add the missing left-side groove for the AHT20+BMP280 board.

The board (1.6mm thick, front face on the wall's back at y=-13.6) is held on
its right edge by an existing bracket (channel y -13.5..-11.7). The left edge
had nothing. Add a vertical rib hugging the side wall: the board's left edge
gets clamped between the front wall and the rib with the same 1.8mm channel.

Run headless:
    /Applications/Blender.app/Contents/MacOS/Blender \
        voice_presence_enclosure.blend --background --python add_aht20_groove.py
"""

from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

BLEND = Path(__file__).resolve().parent / "voice_presence_enclosure.blend"


def union_cube(target, lo, hi):
    cx = [(a + b) / 2 for a, b in zip(lo, hi)]
    bpy.ops.mesh.primitive_cube_add(size=1, location=cx)
    cut = bpy.context.active_object
    cut.dimensions = [b - a for a, b in zip(lo, hi)]
    bpy.ops.object.select_all(action="DESELECT")
    target.select_set(True)
    bpy.context.view_layer.objects.active = target
    m = target.modifiers.new(name="B", type="BOOLEAN")
    m.operation = "UNION"
    m.solver = "EXACT"
    m.object = cut
    bpy.ops.object.modifier_apply(modifier=m.name)
    bpy.data.objects.remove(cut, do_unlink=True)


def main():
    body = bpy.data.objects["BODY_PRINT"]
    # rib: 1.1mm wide in x, hugging side wall (inner face -55.6, embeds 0.1);
    # front face at y=-11.8 -> channel -13.6..-11.8 (board 1.6 + 0.2 play);
    # floor 2.4 (embeds 0.4) up to 20.5 (board top 20.8, rib stops short)
    union_cube(body, (-55.70, -11.80, 2.00), (-54.50, -10.60, 20.50))

    # verify: channel open (no material between wall back -13.6 and rib front
    # -11.8 at the board's left edge), rib present, manifold
    deps = bpy.context.evaluated_depsgraph_get()
    be = body.evaluated_get(deps)
    mwi = be.matrix_world.inverted()
    mw = be.matrix_world

    def zdown(x, y):
        o = Vector((x, y, 30.0))
        ok, loc, _n, _i = be.ray_cast(
            mwi @ o, (mwi.to_3x3() @ Vector((0, 0, -1))).normalized()
        )
        return round((mw @ loc).z, 2) if ok else None

    checks = []
    # dropping into the channel: should reach the board's seating shelf
    # (z~4.7, board bottom is 4.8) without hitting the rib on the way down
    for z_probe_x, y in ((-55.0, -12.7), (-54.8, -13.0)):
        hit = zdown(z_probe_x, y)
        checks.append(
            (
                f"channel open at x={z_probe_x} y={y} (hit {hit})",
                hit is not None and hit <= 4.85,
            )
        )
    # rib top: ray at rib body must hit ~20.5
    hit = zdown(-55.0, -11.2)
    checks.append((f"rib present (top {hit})", hit is not None and 20.0 <= hit <= 21.0))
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
