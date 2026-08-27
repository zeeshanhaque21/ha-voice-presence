"""Parametric Blender model for the ESPHome voice + presence enclosure.

Run:
    blender --background --python build_enclosure.py

Open the result interactively:
    blender voice_presence_enclosure.blend

Outputs:
    voice_presence_enclosure.blend
    exports/body.stl
    exports/lid.stl
    renders/assembly.png, renders/plan.png, renders/front.png

All dimensions are millimetres.

Packaging strategy
------------------
The 70 x 31 x 16 mm speaker sets the front face.  Everything else is arranged
around it rather than behind it: the speaker slides into front-wall C channels
and rests on floor seats, while the two breakout boards lie underneath it.
That removes the deep dead volume the earlier revision carried behind the
speaker and turns the box into a slim slab.

Service strategy
----------------
The lid is L shaped: one printed part carries both the top plate and the whole
rear face.  Four screws remove it and two adjacent faces of the box open at
once, so the floor boards are reached from behind rather than down a 27 mm
slot past the overhanging speaker.  The body is therefore a tub with a front
wall, two side walls and a floor.

No component is fastened.  Every part slides into a captive feature and the
closed lid is what retains it:

  speaker     drops down two C section channels that trap its flange, lands on
              two floor-supported seats, pressed by two lid posts
  radar       drops down a C channel onto a bottom stop, pinned by a lid post
  microphones slide into two C channels under the lid, 55 mm apart; triangular
              return lips and one-sided detents retain each round PCB
  boards      slide forward from the open rear into floor pockets, under
              retaining lips; the rear panel closes the ESP32 pocket and a
              triangular rear-panel gusset closes the amplifier pocket

There are no flexing snap cantilevers.  Each microphone detent leaves a 14.2 mm
passage around a 14.0 mm disc; a deliberate 0.2 mm sideways nudge clears it,
while a straight pull remains captured.
"""

from __future__ import annotations

import math
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parent
EXPORTS = ROOT / "exports"
RENDERS = ROOT / "renders"

CONFIG = {
    # Printed enclosure
    "outer_width": 116.0,
    "outer_depth": 32.0,
    "outer_height": 46.0,
    "wall": 2.4,
    "floor": 2.4,
    "lid": 2.4,
    "fit": 0.35,
    # DWEII/CQRobot enclosed speaker, ASIN B0B4D2Z35P.  Sits above the boards on
    # the front wall, located by (x, z).  Its own mounting holes are left unused:
    # it drops into two C section channels that grip the flange instead.
    "speaker_width": 70.0,
    "speaker_height": 31.0,
    "speaker_depth": 16.0,
    "speaker_flange": 2.2,
    "speaker_hole_x": 63.0,
    "speaker_hole_z": 24.0,
    "speaker_center": (0.0, 27.0),
    # Channel ribs are thin enough to merge with the radar's left guide rather
    # than intruding into the radar slot.
    "speaker_rib": 1.2,
    "speaker_channel_lip": 1.0,
    "speaker_seat_x": 18.0,
    # HLK-LD2410C, 16 x 22 mm.  Never rotate it: the array is wider in azimuth
    # than elevation, and turning it sideways narrows the horizontal coverage.
    "radar_width": 16.0,
    "radar_height": 22.0,
    "radar_depth": 1.2,
    "radar_center": (45.0, 26.0),
    "radar_channel_lip": 1.0,
    "radar_lip_overlap": 1.2,
    # The RF window is deliberately smaller than the 16 x 22 mm board, so the
    # wall's inner face survives at the sides and bottom as a seat.  With a
    # window larger than the board there was no wall left behind it, and the
    # board could float 1.5 mm forward until its antenna met the outer skin.
    # There is deliberately no top shoulder: the antenna projects into this
    # shallow pocket, so a top shoulder catches it after 1.5 mm and makes the
    # board impossible to slide upward out of its channel.
    #
    # The window is centred on the antenna, not on the board.  The antenna is
    # offset upwards, so a window centred on the board would have left the top of
    # the antenna behind full-thickness wall.
    "radar_window_width": 13.5,
    "radar_window_skin": 1.15,
    "radar_window_bottom_clearance": 1.5,
    "radar_window_top_overrun": 1.0,
    "radar_antenna_offset_z": 4.0,
    "radar_antenna_size": (11.0, 9.0),
    # Two round INMP441s, ASIN B0GYDQC6WL: 14 mm discs with bottom acoustic
    # ports.  They share one I2S data line, with L/R strapped oppositely, so the
    # acoustic centres need a useful baseline rather than merely fitting wherever
    # space remains.  Espressif recommends 40-65 mm; 55 mm keeps both capsules
    # symmetric about the enclosure centre and clear of the radar.
    "mic_diameter": 14.0,
    "mic_thickness": 1.2,
    "mic_seat_wall": 1.4,
    "mic_lip_thickness": 1.0,
    "mic_lip_overlap": 1.2,
    "mic_rail_width": 1.4,
    # Do not model the PCB coplanar with the lid.  Exact tangency passed the
    # assembled clash check only while the acoustic hole relieved it; once the
    # disc slid 2.4 mm and moved away from that hole, the boolean probe measured
    # the nominally tangent faces as interference.  This is also realistic FDM
    # fit clearance.
    "mic_axial_clearance": 0.2,
    "mic_centers": ((-27.5, 6.5), (27.5, 6.5)),
    "mic_acoustic_spacing": 55.0,
    # Teyleten MAX98357, 20 x 18 mm, flat on the floor under the speaker.
    "amp_width": 20.0,
    "amp_depth": 18.0,
    "amp_pcb": 1.0,
    "amp_center": (0.0, -3.0),
    # Type-C ESP32-S3 SuperMini, ASIN B0GS283V6F.  USB-C faces the rear, almost
    # flush with the lid's rear panel, which carries the aperture.  Putting the
    # port in a side wall instead collided with a lid boss: the front corner
    # bosses cannot move, because the radar and microphone columns own the
    # front face.  Since the boards now sit under the speaker, the board's
    # 22.52 mm dimension costs no depth in this orientation.
    "esp_width": 18.0,
    "esp_depth": 22.52,
    "esp_pcb": 1.0,
    "esp_center": (35.0, 1.3),
    # Board pockets.  Boards slide in from the open rear under retaining lips.
    # The lip standoff is what lets a lip pass over a soldered pad row: it
    # clears roughly 1.8 mm of solder and wire above the board face.
    "rail_height": 2.0,
    "pocket_wall": 1.5,
    "board_lip_standoff": 1.8,
    "board_lip_standoff_bare": 0.6,
    "board_lip_thickness": 1.0,
    "board_lip_overlap": 1.2,
    "board_lip_segment": 5.0,
    # Speaker hold-downs move inboard so they do not obstruct the two
    # microphones sliding into their lid pockets from the front.
    "speaker_lid_post_x": 15.0,
    # Lid fastening
    "lid_boss_diameter": 6.5,
    "lid_screw_pilot": 2.5,
    # Bosses deliberately overlap the side and rear walls rather than sitting
    # tangent to them.  A tangent cylinder produces a knife edge that leaves the
    # unioned shell non-manifold.
    #
    # The forward pair sits at y = 1.0 rather than -2.0 because at -2.0 it stood
    # 3.0 mm behind the microphone's outboard pin header, which capped how far
    # the disc could be drawn back and therefore how deep its seat could be.
    # They do not set the envelope: buried in the side walls, they are inboard
    # of the radar guide and mic seat, which are what fix the width.
    "lid_boss_points": ((-53.5, 1.0), (53.5, 1.0), (-53.5, 9.5), (53.5, 9.5)),
}


def board_top() -> float:
    """Top surface of a breakout lying on its floor rails."""
    return CONFIG["floor"] + CONFIG["rail_height"] - 0.15 + CONFIG["amp_pcb"]


def front_inner_y() -> float:
    return -CONFIG["outer_depth"] / 2 + CONFIG["wall"]


def lid_underside() -> float:
    return CONFIG["outer_height"] - 1.6


def radar_rear_y() -> float:
    """Rear face of the LD2410C, seated flat against the inner wall.

    The board used to stand 0.4 mm proud of the wall, which left it undatumed in
    Y once the window recess turned out to be wider than the board.  It now seats
    on the shoulder the narrowed window leaves, and its antenna projects forward
    into the pocket.  The component model and the channel's return lips both read
    this, because deriving it twice once put a lid tongue 0.1 mm inside the board.
    """
    return front_inner_y() + CONFIG["radar_depth"]


def mic_disc_z() -> float:
    """Centre Z of an INMP441 seated against the lid underside."""
    return lid_underside() - CONFIG["mic_axial_clearance"] - CONFIG["mic_thickness"] / 2


def clear_scene() -> None:
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for datablocks in (bpy.data.meshes, bpy.data.curves, bpy.data.materials):
        for block in list(datablocks):
            if block.users == 0:
                datablocks.remove(block)
    for col in list(bpy.data.collections):
        bpy.data.collections.remove(col)


def material(
    name: str, rgba: tuple[float, float, float, float], metallic=0.0, roughness=0.45
):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = rgba
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = rgba
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    return mat


def box(name: str, size, location, mat=None, bevel=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=location)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if bevel:
        mod = obj.modifiers.new("Edge softening", "BEVEL")
        mod.width = bevel
        mod.segments = 3
        mod.limit_method = "ANGLE"
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.modifier_apply(modifier=mod.name)
    if mat:
        obj.data.materials.append(mat)
    return obj


def prism_x(name: str, width, yz_points, mat=None):
    """Create a prism along X from a polygon described in the YZ plane.

    This is used for printable gussets.  A rotated cube cannot make a true
    triangular section without leaving a knife edge or needing a second boolean,
    and both failure modes have already produced non-manifold export geometry in
    this model.
    """
    half = width / 2
    vertices = [(-half, y, z) for y, z in yz_points] + [
        (half, y, z) for y, z in yz_points
    ]
    count = len(yz_points)
    faces = [
        tuple(range(count - 1, -1, -1)),
        tuple(range(count, 2 * count)),
    ]
    for i in range(count):
        next_i = (i + 1) % count
        faces.append((i, next_i, count + next_i, count + i))

    mesh = bpy.data.meshes.new(f"{name}_mesh")
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    if mat:
        obj.data.materials.append(mat)
    return obj


def prism_y(name: str, depth, xz_points, mat=None):
    """Create a prism along Y from a polygon described in the XZ plane."""
    half = depth / 2
    vertices = [(x, -half, z) for x, z in xz_points] + [
        (x, half, z) for x, z in xz_points
    ]
    count = len(xz_points)
    faces = [
        tuple(range(count - 1, -1, -1)),
        tuple(range(count, 2 * count)),
    ]
    for i in range(count):
        next_i = (i + 1) % count
        faces.append((i, next_i, count + next_i, count + i))

    mesh = bpy.data.meshes.new(f"{name}_mesh")
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    if mat:
        obj.data.materials.append(mat)
    return obj


def cylinder(
    name: str, radius, depth, location, rotation=(0, 0, 0), mat=None, vertices=48
):
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=vertices,
        radius=radius,
        depth=depth,
        location=location,
        rotation=rotation,
    )
    obj = bpy.context.object
    obj.name = name
    if mat:
        obj.data.materials.append(mat)
    return obj


def wall_disc(name: str, radius, thickness, location, mat=None, vertices=64):
    """Disc whose axis runs along Y, i.e. lying flat against the front wall."""
    return cylinder(
        name,
        radius,
        thickness,
        location,
        rotation=(math.pi / 2, 0, 0),
        mat=mat,
        vertices=vertices,
    )


def oval(name: str, size_x, size_z, thickness, location, mat=None):
    """Elliptical disc facing -Y, used for the speaker cone."""
    obj = wall_disc(name, 1.0, 1.0, location, mat=mat)
    # Local axes before the X rotation: x -> world X, y -> world Z, z -> world -Y.
    obj.dimensions = (size_x, size_z, thickness)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return obj


def apply_boolean(target, cutter, operation="DIFFERENCE", delete=True):
    bpy.context.view_layer.objects.active = target
    target.select_set(True)
    mod = target.modifiers.new(f"{operation}_{cutter.name}", "BOOLEAN")
    mod.operation = operation
    mod.solver = "EXACT"
    mod.object = cutter
    bpy.ops.object.modifier_apply(modifier=mod.name)
    target.select_set(False)
    if delete:
        bpy.data.objects.remove(cutter, do_unlink=True)


def chamfer_under(target, x, z_bottom, span=60.0):
    """Cut a 45 degree ramp under a feature that hangs off the front wall.

    The ramp is flush with the wall and falls away as Y increases, so the
    feature grows out of the wall at a printable angle instead of starting as
    an unsupported horizontal ledge.  Apply this to the feature alone, before
    it is unioned into the shell, or it will slice the wall as well.
    """
    offset = (span / 2) / math.sqrt(2)
    cutter = box(
        f"{target.name}_chamfer",
        (span, span, span),
        (x, front_inner_y() + offset, z_bottom - offset),
    )
    cutter.rotation_euler = (math.pi / 4, 0, 0)
    apply_boolean(target, cutter)


def cut_slot_y(target, name, center_x, center_z, length, height, depth=6.0):
    """Cut a horizontal capsule slot through a wall normal to Y."""
    radius = height / 2
    y = -CONFIG["outer_depth"] / 2
    middle = box(
        f"{name}_mid",
        (max(0.1, length - height), depth, height),
        (center_x, y, center_z),
    )
    left = cylinder(
        f"{name}_left",
        radius,
        depth,
        (center_x - (length - height) / 2, y, center_z),
        rotation=(math.pi / 2, 0, 0),
    )
    right = cylinder(
        f"{name}_right",
        radius,
        depth,
        (center_x + (length - height) / 2, y, center_z),
        rotation=(math.pi / 2, 0, 0),
    )
    for cutter in (middle, left, right):
        apply_boolean(target, cutter)


def radar_channel(print_mat):
    """Slide-down C section channel for the LD2410C, plus a bottom stop.

    The guides take a return lip behind the board, exactly as the speaker's
    channels do.  The board is rectangular and enters from above, so a lip
    costs nothing at assembly time and holds the antenna against its window
    over the board's full height.  Only a round part inserted along its own
    axis, like the microphone disc, has to rely on a lid-side stop instead.
    """
    c = CONFIG
    x, z = c["radar_center"]
    front = front_inner_y()
    guide_depth = 4.0
    rib = 1.4
    half = c["radar_width"] / 2 + c["fit"]
    stop_z = z - c["radar_height"] / 2 - 0.8
    span = c["radar_height"] + 2.0
    lip = c["radar_channel_lip"]

    parts = []
    for side in (-1, 1):
        parts.append(
            box(
                f"radar_guide_{side}",
                (rib, guide_depth, span),
                (x + side * (half + rib / 2), front + guide_depth / 2, z + 1.0),
                print_mat,
            )
        )
        parts.append(
            box(
                f"radar_channel_lip_{side}",
                (rib + c["radar_lip_overlap"], lip, span),
                (
                    x + side * (half + rib / 2 - c["radar_lip_overlap"] / 2),
                    radar_rear_y() + 0.3 + lip / 2,
                    z + 1.0,
                ),
                print_mat,
            )
        )
    parts.append(
        box(
            "radar_bottom_stop",
            (c["radar_width"] + 3.0, guide_depth, 1.6),
            (x, front + guide_depth / 2, stop_z),
            print_mat,
        )
    )
    for part in parts:
        chamfer_under(part, x, stop_z - 1.2)
    return parts


def lid_mic_pockets(print_mat):
    """Two front-loading C channels for the lid-mounted INMP441 discs.

    Both microphones lie against the lid underside with their acoustic ports
    aligned to holes in the top face.  Each disc slides toward the rear panel
    between two rails.  The panel is the positive Y stop, while triangular
    inward lips retain the disc in Z without creating a support-demanding shelf
    when the lid is printed top-face down.
    """
    c = CONFIG
    radius = c["mic_diameter"] / 2
    clearance_radius = radius + c["fit"]
    rail = c["mic_rail_width"]
    lip = c["mic_lip_thickness"]
    overlap = c["mic_lip_overlap"]
    rail_top = lid_underside()
    contact_z = rail_top - c["mic_axial_clearance"] - c["mic_thickness"]
    rail_bottom = contact_z - lip
    panel_inner = c["outer_depth"] / 2 - c["wall"]

    parts = []
    for index, (x, y) in enumerate(c["mic_centers"]):
        side_name = "L" if index == 0 else "R"
        opening_y = y - clearance_radius - 0.5
        rail_depth = panel_inner - opening_y
        rail_y = (panel_inner + opening_y) / 2

        for side in (-1, 1):
            side_name_x = "L" if side < 0 else "R"
            rail_x = x + side * (clearance_radius + rail / 2)
            parts.append(
                box(
                    f"mic_{side_name}_rail_{side_name_x}",
                    (rail, rail_depth, rail_top - rail_bottom),
                    (rail_x, rail_y, (rail_top + rail_bottom) / 2),
                    print_mat,
                )
            )

            # In print orientation the lid is flipped.  This triangle begins at
            # the rail and grows inward one layer at a time at less than 45°,
            # instead of asking the printer to bridge a horizontal return lip.
            inner_rail_x = x + side * clearance_radius
            inner_tip_x = x + side * (clearance_radius - overlap)
            xz = (
                (inner_rail_x, contact_z),
                (inner_rail_x, rail_bottom),
                (inner_tip_x, rail_bottom),
            )
            wedge = prism_y(
                f"mic_{side_name}_lip_{side_name_x}",
                rail_depth,
                xz,
                print_mat,
            )
            wedge.location.y = rail_y
            parts.append(wedge)

        # A short bump on the outer rail makes the otherwise open C channel a
        # snap-in pocket.  At its chosen Y the circular PCB is 6.54 mm from its
        # centre, while the detent leaves 6.85 mm on entry, so the part can reach
        # its seat without interference.  Pulling it forward shifts the wider
        # part of the disc into the 0.5 mm bump after about 1 mm of travel.  The
        # rail and PETG/PLA provide the small elastic deflection needed to insert
        # or deliberately remove it.
        detent_side = -1 if index == 0 else 1
        detent_depth = 0.8
        detent_inset = 0.5
        detent_x = x + detent_side * (clearance_radius - detent_inset / 2)
        parts.append(
            box(
                f"mic_{side_name}_detent",
                (detent_inset, detent_depth, rail_top - contact_z),
                (detent_x, y - 2.5, (rail_top + contact_z) / 2),
                print_mat,
            )
        )
    return parts


def board_cradle(name, center, board_width, board_depth, print_mat, lip_standoff=None):
    """Slide-in pocket for one breakout: rails, side walls and retaining lips.

    The board enters from the open rear and stops against the front wall of the
    pocket.  Lips on the two side walls stop it lifting; the lid's rear panel,
    or a rib moulded onto it, stops it sliding back out.  Lips are segmented so
    soldered wires have somewhere to leave the board.

    lip_standoff is per board because it is set by what the lip has to clear.
    Where the lip passes over a soldered pad row it must sit above the solder
    and wire; where the board edge under it is bare the lip can come down close
    and hold the board properly still.
    """
    c = CONFIG
    x, y = center
    floor, rail_h, wall_t = c["floor"], c["rail_height"], c["pocket_wall"]
    rail_z = floor + rail_h / 2 - 0.15
    inner = board_width / 2 + c["fit"]
    if lip_standoff is None:
        lip_standoff = c["board_lip_standoff"]
    lip_base = board_top() + lip_standoff
    wall_top = lip_base + c["board_lip_thickness"]

    # Support rails run beneath the board footprint.  Placing them outside it
    # would leave their outer face exactly tangent to the pocket walls.
    parts = []
    for side in (-1, 1):
        parts.append(
            box(
                f"{name}_rail_{'L' if side < 0 else 'R'}",
                (2.0, board_depth, rail_h),
                (x + side * (board_width / 2 - 1.5), y, rail_z),
                print_mat,
            )
        )
    parts.append(
        box(
            f"{name}_stop_front",
            (board_width + 2 * (c["fit"] + wall_t), wall_t, wall_top - floor),
            (
                x,
                y - board_depth / 2 - c["fit"] - wall_t / 2,
                floor + (wall_top - floor) / 2,
            ),
            print_mat,
        )
    )
    for side in (-1, 1):
        parts.append(
            box(
                f"{name}_pocket_{'L' if side < 0 else 'R'}",
                (wall_t, board_depth + 1.0, wall_top - floor),
                (x + side * (inner + wall_t / 2), y, floor + (wall_top - floor) / 2),
                print_mat,
            )
        )
        for i, dy in enumerate((-6.0, 6.0)):
            parts.append(
                box(
                    f"{name}_lip_{'L' if side < 0 else 'R'}{i}",
                    (
                        c["board_lip_overlap"] + wall_t,
                        c["board_lip_segment"],
                        c["board_lip_thickness"],
                    ),
                    (
                        x + side * (inner + (wall_t - c["board_lip_overlap"]) / 2),
                        y + dy,
                        lip_base + c["board_lip_thickness"] / 2,
                    ),
                    print_mat,
                )
            )
    return parts


def speaker_cradle(print_mat):
    """C section channels that trap the speaker flange, plus two floor seats."""
    c = CONFIG
    sx, sz = c["speaker_center"]
    front = front_inner_y()
    w, h = c["speaker_width"], c["speaker_height"]
    flange, rib, lip = c["speaker_flange"], c["speaker_rib"], c["speaker_channel_lip"]
    half = w / 2 + c["fit"]
    z0, z1 = sz - h / 2 - 1.5, sz + h / 2 + 1.0
    span = z1 - z0

    parts = []
    for side in (-1, 1):
        tag = "L" if side < 0 else "R"
        parts.append(
            box(
                f"speaker_rib_{tag}",
                (rib, 3.6, span),
                (sx + side * (half + rib / 2), front + 1.8, (z0 + z1) / 2),
                print_mat,
            )
        )
        # Return lip closes the channel behind the flange.
        parts.append(
            box(
                f"speaker_channel_lip_{tag}",
                (rib + 1.2, lip, span),
                (
                    sx + side * (half + rib / 2 - 0.6),
                    front + flange + 0.3 + lip / 2,
                    (z0 + z1) / 2,
                ),
                print_mat,
            )
        )

    # Seats carry the speaker's weight.  They stand on the floor in the gaps
    # between board pockets, so nothing is cantilevered off the wall.
    seat_top = sz - h / 2
    for side in (-1, 1):
        parts.append(
            box(
                f"speaker_seat_{'L' if side < 0 else 'R'}",
                (6.0, 3.3, seat_top - c["floor"] + 0.2),
                (
                    sx + side * c["speaker_seat_x"],
                    front + 1.65,
                    (c["floor"] - 0.2 + seat_top) / 2,
                ),
                print_mat,
            )
        )
    return parts


def create_body(print_mat):
    c = CONFIG
    width, depth, height = c["outer_width"], c["outer_depth"], c["outer_height"]
    wall, floor = c["wall"], c["floor"]

    body = box("BODY_PRINT", (width, depth, height), (0, 0, height / 2), print_mat)
    cavity = box(
        "body_cavity",
        (width - 2 * wall, depth - wall + 2, height - floor + 2),
        (0, (wall + 2) / 2, floor + (height - floor + 2) / 2),
    )
    apply_boolean(body, cavity)

    # The rear face belongs to the L shaped lid, so open the tub all the way
    # down through the floor's rear strip.  The lid's panel then forms a flush
    # back with no seam along the bottom edge.
    rear_opening = box(
        "rear_opening",
        (width - 2 * wall, 6.0, height + 6),
        (0, depth / 2 - wall + 3.0 - 0.3, height / 2),
    )
    apply_boolean(body, rear_opening)

    # Speaker grille.  The front face carries no fastener holes: the speaker is
    # trapped by channels rather than screwed through the wall.
    speaker_x, speaker_z = c["speaker_center"]
    for i, length in enumerate((42, 54, 60, 62, 60, 54, 42)):
        cut_slot_y(
            body, f"grille_{i}", speaker_x, speaker_z + (i - 3) * 4.0, length, 2.2
        )

    # Radar window: a pocket on the inside leaves an intact outer skin, sized so
    # the wall's inner face survives around it as a seat for the board.
    #
    # The cutter runs past the inner wall into open air.  Its own corner bevel
    # must not straddle the plane where it breaks through, or the hole gets cut by
    # a curved surface grazing that plane; that is what left 70 bad edges in the
    # lid's vents.
    radar_x, radar_z = c["radar_center"]
    window_front = -depth / 2 + c["radar_window_skin"]
    window_rear = radar_rear_y()
    antenna_z = radar_z + c["radar_antenna_offset_z"]
    window_bottom = (
        antenna_z - c["radar_antenna_size"][1] / 2 - c["radar_window_bottom_clearance"]
    )
    window_top = height + c["radar_window_top_overrun"]
    radar_recess = box(
        "radar_window_recess",
        (
            c["radar_window_width"],
            window_rear - window_front,
            window_top - window_bottom,
        ),
        (
            radar_x,
            (window_front + window_rear) / 2,
            (window_top + window_bottom) / 2,
        ),
        bevel=0.6,
    )
    apply_boolean(body, radar_recess)

    mounts = []
    mounts += radar_channel(print_mat)
    mounts += speaker_cradle(print_mat)
    # Both pockets stay open at the rear so boards can slide in; the lid closes
    # them.  The amplifier's pad rows run across the board, so the lips bear on
    # bare laminate and can sit low.  The ESP32's rows run along the pocket
    # walls, so its lips have to stand off over solder.
    mounts += board_cradle(
        "MAX98357",
        c["amp_center"],
        c["amp_width"],
        c["amp_depth"],
        print_mat,
        lip_standoff=c["board_lip_standoff_bare"],
    )
    mounts += board_cradle(
        "ESP32", c["esp_center"], c["esp_width"], c["esp_depth"], print_mat
    )

    # Lid bosses hug the side walls, which both stiffens them and keeps them
    # out of the front-wall component band.
    boss_r = c["lid_boss_diameter"] / 2
    boss_height = lid_underside() - floor + 0.1
    for i, (x, y) in enumerate(c["lid_boss_points"]):
        mounts.append(
            cylinder(
                f"lid_boss_{i}",
                boss_r,
                boss_height,
                (x, y, floor - 0.1 + boss_height / 2),
                mat=print_mat,
            )
        )

    for mount in mounts:
        apply_boolean(body, mount, operation="UNION")

    # Pilot holes come after the union so they survive it.
    for i, (x, y) in enumerate(c["lid_boss_points"]):
        hole = cylinder(
            f"lid_pilot_{i}",
            c["lid_screw_pilot"] / 2,
            20.0,
            (x, y, lid_underside() - 9.0),
        )
        apply_boolean(body, hole)

    body.name = "BODY_PRINT"
    return body


def create_lid(print_mat):
    c = CONFIG
    width, depth, height = c["outer_width"], c["outer_depth"], c["outer_height"]
    wall, lid, fit = c["wall"], c["lid"], c["fit"]

    plate = box("LID_PRINT", (width, depth, lid), (0, 0, height + lid / 2), print_mat)
    # The register lip runs back to meet the rear panel so the two are one
    # continuous section rather than being separated by a sliver of air.
    inset = box(
        "lid_inset",
        (width - 2 * (wall + fit), depth - 2 * wall - fit, 1.6),
        (0, fit / 2, height - 0.8),
        print_mat,
    )
    apply_boolean(plate, inset, operation="UNION")

    # Rear panel.  It drops between the side walls, which locates it in X, and
    # reaches the underside of the box so the back is flush.
    panel = box(
        "lid_rear_panel",
        (width - 2 * (wall + fit), wall, height),
        (0, depth / 2 - wall / 2, height / 2),
        print_mat,
    )
    apply_boolean(plate, panel, operation="UNION")
    lid_obj = plate
    lid_obj.name = "LID_PRINT"

    # USB-C aperture through the rear panel.  Sized for a cable overmold, not
    # just the plug shell.
    usb = box(
        "usb_c_opening",
        (14.0, wall + 6, 9.5),
        (c["esp_center"][0], depth / 2 - wall / 2, board_top() + 1.6),
        bevel=1.2,
    )
    apply_boolean(lid_obj, usb)

    # Ventilation through the rear panel, clear of the body's lid bosses.
    for i in range(7):
        vent = box(
            f"panel_vent_{i}",
            (2.2, wall + 4, 18.0),
            (-39.0 + i * 13.0, depth / 2 - wall / 2, 26.0),
            bevel=0.8,
        )
        apply_boolean(lid_obj, vent)

    # Two acoustic ports through the top face.  The microphones themselves slide
    # into support-free C channels on the underside, 55 mm apart.
    for index, (mic_x, mic_y) in enumerate(c["mic_centers"]):
        mic_hole = cylinder(
            f"mic_{'L' if index == 0 else 'R'}_port",
            1.6,
            lid + 6,
            (mic_x, mic_y, height + lid / 2),
        )
        apply_boolean(lid_obj, mic_hole)
    for pocket_part in lid_mic_pockets(print_mat):
        apply_boolean(lid_obj, pocket_part, operation="UNION")

    # Post that pins the radar into its channel.  Printed with the lid's outer
    # face on the bed it points upwards, so no supports.
    radar_x, radar_z = c["radar_center"]
    radar_top = radar_z + c["radar_height"] / 2
    posts = [
        box(
            "lid_post_radar",
            (6.0, 2.4, lid_underside() - radar_top),
            (radar_x, front_inner_y() + 1.6, (lid_underside() + radar_top) / 2),
            print_mat,
        )
    ]

    # The ESP32's rear edge is stopped by its own USB shell nesting in the
    # panel aperture, but the amplifier sits well forward of the panel, so it
    # gets a 45 degree gusset that reaches forward to its rear edge.  The former
    # rectangular rib became a horizontal ceiling when the lid was printed
    # top-face down and therefore required support.  The gusset grows out of the
    # rear panel one layer at a time and ends in a 1.5 mm contact face.
    amp_x, amp_y = c["amp_center"]
    amp_rear = amp_y + c["amp_depth"] / 2 + 0.3
    panel_inner = depth / 2 - wall
    amp_bottom = board_top() - c["amp_pcb"]
    tip_top = board_top() + 0.5
    run = panel_inner - amp_rear
    gusset = prism_x(
        "lid_triangle_amp_stop",
        8.0,
        (
            (panel_inner, amp_bottom),
            (panel_inner, tip_top + run),
            (amp_rear, tip_top),
            (amp_rear, amp_bottom),
        ),
        print_mat,
    )
    gusset.location.x = amp_x
    posts.append(gusset)

    # Two pads bear on the speaker flange's top edge.  The channels hold it in
    # every other direction, so these only have to stop it lifting out.
    speaker_x, speaker_z = c["speaker_center"]
    speaker_top = speaker_z + c["speaker_height"] / 2
    for side in (-1, 1):
        posts.append(
            box(
                f"lid_post_speaker_{'L' if side < 0 else 'R'}",
                (8.0, c["speaker_flange"], lid_underside() - speaker_top),
                (
                    speaker_x + side * c["speaker_lid_post_x"],
                    front_inner_y() + c["speaker_flange"] / 2,
                    (lid_underside() + speaker_top) / 2,
                ),
                print_mat,
            )
        )
    for post in posts:
        apply_boolean(lid_obj, post, operation="UNION")
    lid_obj.name = "LID_PRINT"

    # Screw clearance and counterbores over the body bosses.
    for i, (x, y) in enumerate(c["lid_boss_points"]):
        hole = cylinder(f"lid_hole_{i}", 1.7, lid + 6, (x, y, height + lid / 2))
        apply_boolean(lid_obj, hole)
        counterbore = cylinder(f"lid_cbore_{i}", 3.2, 1.4, (x, y, height + lid - 0.4))
        apply_boolean(lid_obj, counterbore)

    # Ventilation over the electronics, clear of the retention posts.
    #
    # The cutter is deliberately much deeper than the material it cuts.  At
    # lid + 4 it spanned z 44.0 to 50.4 while the lid's underside sits at 44.4,
    # so its own 0.6 mm corner bevel straddled the plane where it broke through.
    # The hole was then cut by a curved surface grazing that plane rather than by
    # a straight wall, and each of the ten vents left about seven edges shared by
    # more than two faces.  Any bevelled cutter has to clear the surface it exits
    # by more than its bevel radius.
    for row in range(2):
        for col in range(4):
            vent = box(
                f"lid_vent_{row}_{col}",
                (5.0, 1.5, lid + 8),
                (-12.0 + col * 8.0, 0.5 + row * 7.0, height + lid / 2),
                bevel=0.6,
            )
            apply_boolean(lid_obj, vent)

    # No whole-part bevel modifier.  A 0.6 mm three-segment angle-limited bevel
    # was measured, not assumed, to achieve nothing here: it took the lid from
    # 778 to 8266 faces, and welding at a tolerance of 1e-4 mm collapsed it
    # straight back to 777.  Clamping had reduced the width to nothing on nearly
    # every edge, because this mesh is the output of many booleans and is full of
    # very short edges, so all the modifier contributed was around 7500
    # degenerate slivers.  The body carries no such modifier, so the parts match.
    # Cosmetic rounding, if wanted, belongs on chosen outer edges.
    return lid_obj


def component_speaker(mats):
    c = CONFIG
    x, z = c["speaker_center"]
    front = front_inner_y()
    w, h, d = c["speaker_width"], c["speaker_height"], c["speaker_depth"]

    flange = box(
        "SPK_flange", (w, 2.2, h), (x, front + 1.1, z), mats["speaker"], bevel=0.6
    )
    for dx in (-c["speaker_hole_x"] / 2, c["speaker_hole_x"] / 2):
        for dz in (-c["speaker_hole_z"] / 2, c["speaker_hole_z"] / 2):
            hole = cylinder(
                "spk_hole",
                1.1,
                8,
                (x + dx, front + 1.1, z + dz),
                rotation=(math.pi / 2, 0, 0),
            )
            apply_boolean(flange, hole)
    flange.name = "SPK_flange"

    return [
        flange,
        box(
            "SPK_rear_cavity",
            (w - 8, d - 2.2, h - 6),
            (x, front + 2.2 + (d - 2.2) / 2, z),
            mats["speaker"],
            bevel=1.0,
        ),
        oval("SPK_cone", 52.0, 24.0, 2.6, (x, front + 1.5, z), mats["cone"]),
        oval("SPK_dustcap", 18.0, 12.0, 2.0, (x, front + 1.2, z), mats["cone"]),
        # Lead exits the rear of the speaker can.  There is only 1.9 mm above
        # the speaker, so nothing may sit on top of it.
        box(
            "SPK_JST_PH2_lead",
            (6.0, 4.0, 3.0),
            (x + 18.0, front + d - 2.2 + 2.0, z),
            mats["plastic"],
            bevel=0.4,
        ),
    ]


def component_ld2410c(mats):
    c = CONFIG
    x, z = c["radar_center"]
    w, h, t = c["radar_width"], c["radar_height"], c["radar_depth"]
    board_y = radar_rear_y() - t / 2
    parts = [
        box("LD2410C_pcb_16x22", (w, t, h), (x, board_y, z), mats["pcb"], bevel=0.3),
        box(
            "LD2410C_antenna",
            (c["radar_antenna_size"][0], 0.2, c["radar_antenna_size"][1]),
            (x, board_y - t / 2 - 0.1, z + c["radar_antenna_offset_z"]),
            mats["copper"],
        ),
        box(
            "LD2410C_shield",
            (11.5, 1.4, 8.5),
            (x, board_y + t / 2 + 0.7, z - 3.5),
            mats["metal"],
            bevel=0.3,
        ),
    ]
    for i in range(5):
        parts.append(
            box(
                f"LD2410C_pin_{i}",
                (0.64, 6.0, 0.64),
                (x - 2 * 2.54 + i * 2.54, board_y + 3.0, z - h / 2 + 1.6),
                mats["metal"],
            )
        )
    return parts


def component_inmp441(mats, side_name, center):
    c = CONFIG
    x, y = center
    r, t = c["mic_diameter"] / 2, c["mic_thickness"]
    z = mic_disc_z()
    prefix = f"INMP441_{side_name}"

    disc = cylinder(f"{prefix}_pcb_d14", r, t, (x, y, z), mat=mats["pcb"], vertices=64)
    port = cylinder(f"{prefix}_port", 0.6, t + 2, (x, y, z), vertices=32)
    apply_boolean(disc, port)
    disc.name = f"{prefix}_pcb_d14"

    board_bottom = z - t / 2
    parts = [
        disc,
        box(
            f"{prefix}_mems_can",
            (3.5, 2.6, 1.0),
            (x, y, board_bottom - 0.5),
            mats["metal"],
        ),
    ]
    for row, dx in enumerate((-5.0, 5.0)):
        for i in range(3):
            parts.append(
                box(
                    f"{prefix}_pin_{row}_{i}",
                    (0.64, 0.64, 6.0),
                    (x + dx, y - 2.54 + i * 2.54, board_bottom - 3.0),
                    mats["metal"],
                )
            )
    return parts


def component_max98357(mats):
    c = CONFIG
    x, y = c["amp_center"]
    pcb = c["amp_pcb"]
    base = board_top() - pcb
    top = board_top()
    parts = [
        box(
            "MAX98357_pcb_20x18",
            (c["amp_width"], c["amp_depth"], pcb),
            (x, y, base + pcb / 2),
            mats["pcb"],
            bevel=0.2,
        ),
        box("MAX98357_ic", (3.0, 3.0, 0.9), (x, y + 1.0, top + 0.45), mats["ic"]),
        box(
            "MAX98357_cap", (2.0, 1.25, 1.25), (x - 6.0, y + 4.0, top + 0.6), mats["ic"]
        ),
    ]
    for i in range(7):
        parts.append(
            box(
                f"MAX98357_pad_{i}",
                (1.6, 1.6, 0.1),
                (x - 3 * 2.54 + i * 2.54, y + c["amp_depth"] / 2 - 2.0, top + 0.05),
                mats["copper"],
            )
        )
    for i, dx in enumerate((-4.0, 4.0)):
        parts.append(
            box(
                f"MAX98357_spk_pad_{i}",
                (2.4, 2.4, 0.1),
                (x + dx, y - c["amp_depth"] / 2 + 2.2, top + 0.05),
                mats["copper"],
            )
        )
    return parts


def component_esp32_supermini(mats):
    c = CONFIG
    x, y = c["esp_center"]
    w, d, pcb = c["esp_width"], c["esp_depth"], c["esp_pcb"]
    base = board_top() - pcb
    top = board_top()
    parts = [
        box(
            "ESP32S3_SuperMini_pcb_18x22_52",
            (w, d, pcb),
            (x, y, base + pcb / 2),
            mats["pcb"],
            bevel=0.2,
        ),
        # USB-C overhangs the board edge by 1 mm and faces the rear panel.
        box(
            "ESP32S3_usb_c",
            (9.0, 7.4, 3.2),
            (x, y + d / 2 + 1.0 - 3.7, top + 1.6),
            mats["metal"],
            bevel=0.5,
        ),
        box(
            "ESP32S3_module_can",
            (12.0, 12.0, 1.1),
            (x, y - 1.0, top + 0.55),
            mats["metal"],
            bevel=0.2,
        ),
        box(
            "ESP32S3_pcb_antenna",
            (11.0, 4.4, 0.12),
            (x, y - d / 2 + 2.6, top + 0.06),
            mats["copper"],
        ),
        box(
            "ESP32S3_rgb_led",
            (1.6, 1.6, 0.7),
            (x + 6.0, y - 6.0, top + 0.35),
            mats["plastic"],
        ),
    ]
    for side, dx in enumerate((-w / 2 + 1.3, w / 2 - 1.3)):
        for i in range(9):
            parts.append(
                box(
                    f"ESP32S3_pad_{side}_{i}",
                    (1.8, 1.6, 0.1),
                    (x + dx, y - 4 * 2.54 + i * 2.54, top + 0.05),
                    mats["copper"],
                )
            )
    return parts


def create_components(mats):
    return (
        component_speaker(mats)
        + component_ld2410c(mats)
        + component_inmp441(mats, "L", CONFIG["mic_centers"][0])
        + component_inmp441(mats, "R", CONFIG["mic_centers"][1])
        + component_max98357(mats)
        + component_esp32_supermini(mats)
    )


def export_stl(obj, path, flip_for_bed=False):
    """Write one part as binary STL, oriented ready for the printer.

    STLs are exported in print orientation rather than assembled position.
    The lid is the reason: assembled, it sits above the body with its retention
    posts hanging downwards, so dropping that file into a slicer stands it on
    those posts.  Printed that way every post, tongue and rib becomes an
    unsupported overhang and the mating faces come out rough, which is a quiet
    and expensive mistake.  Assembled coordinates stay in the .blend, which is
    what the inspection and probe scripts read.
    """
    # Clean and triangulate a throwaway copy explicitly.  Blender's STL exporter
    # triangulates large concave boolean n-gons into coincident triangles even
    # when the source mesh is watertight, which leaves edges shared by more than
    # two faces.  The object then passes an in-Blender manifold check while the
    # exported file makes a slicer announce it has repaired the model.  Welding
    # the near-duplicate vertices booleans leave behind, and clipping ears rather
    # than optimising for shape, avoids producing those duplicates.
    export_obj = obj.copy()
    export_obj.data = obj.data.copy()
    bpy.context.collection.objects.link(export_obj)
    export_obj.name = f"{obj.name}_STL_EXPORT"
    bm = bmesh.new()
    bm.from_mesh(export_obj.data)
    incoming = len(bm.faces)
    bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=1e-4)
    bmesh.ops.dissolve_degenerate(bm, dist=1e-4, edges=list(bm.edges))
    welded = len(bm.faces)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bmesh.ops.triangulate(
        bm, faces=list(bm.faces), quad_method="BEAUTY", ngon_method="EAR_CLIP"
    )
    written = len(bm.faces)
    bm.to_mesh(export_obj.data)
    bm.free()
    export_obj.data.update()
    print(
        f"export {path.name}: {incoming} faces in, {welded} after cleanup, "
        f"{written} triangles out"
    )

    if flip_for_bed:
        export_obj.rotation_euler = (math.pi, 0, 0)
        bpy.context.view_layer.update()

    # Seat the part on z = 0 and centre it, so it lands on the bed rather than
    # wherever it happened to sit in the assembly.
    bpy.context.view_layer.update()
    corners = [export_obj.matrix_world @ Vector(c) for c in export_obj.bound_box]
    export_obj.location.x -= (max(c.x for c in corners) + min(c.x for c in corners)) / 2
    export_obj.location.y -= (max(c.y for c in corners) + min(c.y for c in corners)) / 2
    export_obj.location.z -= min(c.z for c in corners)
    bpy.context.view_layer.update()

    bpy.ops.object.select_all(action="DESELECT")
    export_obj.select_set(True)
    bpy.context.view_layer.objects.active = export_obj
    bpy.ops.wm.stl_export(
        filepath=str(path),
        export_selected_objects=True,
        ascii_format=False,
        apply_modifiers=True,
    )
    mesh = export_obj.data
    bpy.data.objects.remove(export_obj, do_unlink=True)
    bpy.data.meshes.remove(mesh)


def track_to(obj, point):
    direction = Vector(point) - obj.location
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def setup_staging():
    bpy.ops.object.camera_add(location=(130, -150, 225))
    camera = bpy.context.object
    camera.name = "Assembly Camera"
    bpy.context.scene.camera = camera
    track_to(camera, (0, 2, 30))
    camera.data.lens = 40
    staged = [camera]

    for name, location, energy, size in (
        ("Key light", (30, -90, 130), 1100, 85),
        ("Fill light", (-100, -20, 60), 650, 70),
        ("Rim light", (70, 90, 75), 850, 55),
    ):
        bpy.ops.object.light_add(type="AREA", location=location)
        light = bpy.context.object
        light.name = name
        light.data.energy = energy
        light.data.size = size
        track_to(light, (0, 0, 20))
        staged.append(light)

    ground_mat = material("Ground", (0.045, 0.05, 0.06, 1), roughness=0.75)
    staged.append(box("Ground", (280, 240, 2), (0, 0, -1.2), ground_mat, bevel=1.0))
    return staged


def configure_render():
    scene = bpy.context.scene
    # Workbench gives a legible technical preview at arbitrary CAD scale.
    # Eevee treated our millimetre-valued coordinates as a 116-metre object,
    # making physically based area lights impractically dim.
    scene.render.engine = "BLENDER_WORKBENCH"
    shading = scene.display.shading
    shading.light = "STUDIO"
    shading.color_type = "MATERIAL"
    shading.show_shadows = True
    shading.show_cavity = True
    shading.cavity_type = "WORLD"
    shading.curvature_ridge_factor = 1.5
    shading.curvature_valley_factor = 1.2
    shading.show_specular_highlight = True
    shading.background_type = "VIEWPORT"
    shading.background_color = (0.035, 0.045, 0.065)
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.film_transparent = False


def render_to(filename, resolution):
    scene = bpy.context.scene
    scene.render.resolution_x, scene.render.resolution_y = resolution
    scene.render.filepath = str(RENDERS / filename)
    bpy.ops.render.render(write_still=True)


def render_assembly(lid, components):
    # The microphones are carried by the lid, unlike every other component.
    # Move them with it in the exploded view or they appear to float unsupported
    # above the speaker and falsely suggest they belong to the body.
    lid_parts = [lid] + [obj for obj in components if obj.name.startswith("INMP441_")]
    for obj in lid_parts:
        obj.location.z += 34
        obj.location.y += 34
    render_to("assembly.png", (1500, 1050))
    for obj in lid_parts:
        obj.location.z -= 34
        obj.location.y -= 34


def render_orthographic_views(lid):
    scene = bpy.context.scene
    camera = scene.camera
    previous = (tuple(camera.location), tuple(camera.rotation_euler), camera.data.type)

    lid.hide_render = True
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = 128.0

    camera.location = (0.0, 0.0, 300.0)
    camera.rotation_euler = (0.0, 0.0, 0.0)
    render_to("plan.png", (1500, 520))

    # Rear elevation with the lid off: this is the service view, since the
    # boards sit on the floor underneath the speaker.
    camera.location = (0.0, 300.0, 24.0)
    camera.rotation_euler = (math.pi / 2, 0.0, math.pi)
    render_to("rear.png", (1500, 700))

    lid.hide_render = False
    camera.location = (0.0, -300.0, 24.0)
    camera.rotation_euler = (math.pi / 2, 0.0, 0.0)
    render_to("front.png", (1500, 700))

    camera.data.type = previous[2]
    camera.location = previous[0]
    camera.rotation_euler = previous[1]


def organise_collections(body, lid, components, staged):
    scene_col = bpy.context.scene.collection
    groups = {
        "01 Printed body": [body],
        "02 Printed lid": [lid],
        "03 Components": components,
        "04 Staging": staged,
    }
    for name, objects in groups.items():
        col = bpy.data.collections.new(name)
        scene_col.children.link(col)
        for obj in objects:
            for existing in list(obj.users_collection):
                existing.objects.unlink(obj)
            col.objects.link(obj)

    for child in bpy.context.view_layer.layer_collection.children:
        if child.name == "04 Staging":
            child.hide_viewport = True


def setup_viewport():
    """Make the saved .blend usable the moment it opens in the Blender GUI."""
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 0.001
    scene.unit_settings.length_unit = "MILLIMETERS"

    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type != "VIEW_3D":
                continue
            for space in area.spaces:
                if space.type != "VIEW_3D":
                    continue
                space.clip_start = 0.1
                space.clip_end = 20000.0
                space.shading.type = "SOLID"
                space.shading.color_type = "MATERIAL"
                space.shading.show_cavity = True
                space.overlay.show_relationship_lines = False
                region = space.region_3d
                region.view_perspective = "PERSP"
                region.view_location = (0.0, 0.0, 22.0)
                region.view_distance = 300.0


def mesh_report(obj):
    mesh = obj.data
    mesh.validate(verbose=False)
    mesh.update()
    bm = bmesh.new()
    bm.from_mesh(mesh)
    non_manifold_edges = sum(1 for edge in bm.edges if not edge.is_manifold)
    bm.free()
    return {
        "name": obj.name,
        "vertices": len(mesh.vertices),
        "faces": len(mesh.polygons),
        "bounds_mm": tuple(round(v, 2) for v in obj.dimensions),
        "non_manifold_edges": non_manifold_edges,
    }


def main():
    EXPORTS.mkdir(parents=True, exist_ok=True)
    RENDERS.mkdir(parents=True, exist_ok=True)
    clear_scene()

    mats = {
        "print": material(
            "Printed PETG", (0.18, 0.42, 0.68, 1), metallic=0.05, roughness=0.3
        ),
        "pcb": material("PCB", (0.025, 0.28, 0.12, 1), metallic=0.05, roughness=0.38),
        "speaker": material(
            "Speaker body", (0.055, 0.06, 0.065, 1), metallic=0.2, roughness=0.55
        ),
        "cone": material("Speaker cone", (0.12, 0.12, 0.13, 1), roughness=0.85),
        "metal": material(
            "Connector metal", (0.52, 0.56, 0.60, 1), metallic=0.9, roughness=0.25
        ),
        "copper": material(
            "Gold plating", (0.78, 0.62, 0.24, 1), metallic=0.85, roughness=0.3
        ),
        "ic": material("IC package", (0.09, 0.09, 0.1, 1), roughness=0.5),
        "plastic": material("Connector plastic", (0.85, 0.85, 0.82, 1), roughness=0.6),
    }

    body = create_body(mats["print"])
    lid = create_lid(mats["print"])
    components = create_components(mats)

    # The body prints in its assembled orientation, open side up.  The lid has
    # to be turned over so its flat exterior lies on the bed.
    export_stl(body, EXPORTS / "body.stl")
    export_stl(lid, EXPORTS / "lid.stl", flip_for_bed=True)

    staged = setup_staging()
    configure_render()
    render_assembly(lid, components)
    render_orthographic_views(lid)
    organise_collections(body, lid, components, staged)
    setup_viewport()

    blend_path = ROOT / "voice_presence_enclosure.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))

    c = CONFIG
    volume = c["outer_width"] * c["outer_depth"] * c["outer_height"]
    print("ENCLOSURE_BUILD_OK")
    print(mesh_report(body))
    print(mesh_report(lid))
    print(f"components={len(components)}")
    print(f"envelope_mm={c['outer_width']} x {c['outer_depth']} x {c['outer_height']}")
    print(f"envelope_volume_mm3={volume:.0f}")
    print(f"blend={blend_path}")
    for view in ("assembly.png", "plan.png", "rear.png", "front.png"):
        print(f"render={RENDERS / view}")


if __name__ == "__main__":
    main()
