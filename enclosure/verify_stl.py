"""Check exported binary STLs for printability by parsing the files directly.

Run:
    python3 verify_stl.py

Why not do this in Blender: importing an STL welds vertices by proximity, and
welding can fuse two surfaces that merely pass close to each other, inventing
non-manifold edges that are not in the file.  Blender reported the lid as
watertight as an object and not watertight after a round trip through disk, so
neither reading could be trusted on its own.

STL has no shared-vertex concept, but a mesh written from one solid emits the
same float32 bits for a shared corner every time, so exact comparison pairs
edges without any tolerance.  A closed surface has every edge used exactly
twice, once in each direction.
"""

import struct
import sys
from collections import defaultdict
from pathlib import Path

EXPORTS = Path(__file__).resolve().parent / "exports"
BED_MM = (220.0, 220.0, 250.0)
PETG_G_PER_CM3 = 1.27
PACKING_FRACTION = 0.55


def read_binary_stl(path):
    data = path.read_bytes()
    if len(data) < 84:
        raise ValueError(f"{path.name} is too short to be a binary STL")
    count = struct.unpack_from("<I", data, 80)[0]
    expected = 84 + count * 50
    if len(data) != expected:
        raise ValueError(
            f"{path.name} claims {count} triangles, needing {expected} bytes, but is {len(data)}"
        )
    triangles = []
    offset = 84
    for _ in range(count):
        values = struct.unpack_from("<12f", data, offset)
        triangles.append((values[3:6], values[6:9], values[9:12]))
        offset += 50
    return triangles


def triangle_area(a, b, c):
    ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
    cx, cy, cz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
    return 0.5 * (cx * cx + cy * cy + cz * cz) ** 0.5


def analyse(path):
    triangles = read_binary_stl(path)

    # A triangle with two identical corners has no meaningful edges at all and
    # is dropped before pairing.  One that is merely thin, or flat because its
    # corners are collinear, still carries three real edges and has to stay in,
    # or the pairing check reports holes that do not exist.
    collapsed = [t for t in triangles if len(set(t)) < 3]
    usable = [t for t in triangles if len(set(t)) == 3]
    slivers = [t for t in usable if triangle_area(*t) < 1e-9]

    directed = defaultdict(int)
    for a, b, c in usable:
        for start, end in ((a, b), (b, c), (c, a)):
            directed[(start, end)] += 1

    unpaired = []
    for (start, end), times in directed.items():
        if directed.get((end, start), 0) != times:
            unpaired.append((start, end))

    duplicated = [edge for edge, times in directed.items() if times > 1]

    # Signed volume as the sum of tetrahedra from the origin.
    volume = 0.0
    for a, b, c in usable:
        cx = b[1] * c[2] - b[2] * c[1]
        cy = b[2] * c[0] - b[0] * c[2]
        cz = b[0] * c[1] - b[1] * c[0]
        volume += (a[0] * cx + a[1] * cy + a[2] * cz) / 6.0
    volume = abs(volume)

    xs = [v[0] for t in usable for v in t]
    ys = [v[1] for t in usable for v in t]
    zs = [v[2] for t in usable for v in t]
    dims = (max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs))

    problems = []
    if unpaired:
        problems.append(f"not watertight: {len(unpaired)} unpaired edges")
    if duplicated:
        problems.append(f"{len(duplicated)} edges reused by more than two faces")
    if abs(min(zs)) > 0.001:
        problems.append(f"not seated on the bed: min z = {min(zs):.3f} mm")
    for value, limit, axis in zip(dims, BED_MM, "xyz"):
        if value > limit:
            problems.append(
                f"{axis} extent {value:.1f} mm exceeds the {limit:.0f} mm bed"
            )

    print(f"\n{path.name}")
    print(f"  triangles          {len(triangles)}")
    print(
        f"  footprint on bed   {dims[0]:.1f} x {dims[1]:.1f} mm, {dims[2]:.1f} mm tall"
    )
    print(f"  solid volume       {volume / 1000.0:.1f} cm3")
    print(
        f"  PETG estimate      "
        f"{volume / 1000.0 * PETG_G_PER_CM3 * PACKING_FRACTION:.0f} g "
        f"at four perimeters and 20% gyroid"
    )
    if collapsed:
        print(
            f"  note               {len(collapsed)} collapsed triangles, ignored by slicers"
        )
    if slivers:
        print(f"  note               {len(slivers)} flat or sliver triangles, harmless")
    for problem in problems:
        print(f"  FAIL {problem}")
    if not problems:
        print(
            "  watertight, every edge paired exactly twice, seated on z = 0, fits the bed"
        )
    return problems


print("STL_VERIFY_START")
failures = []
for name in ("body.stl", "lid.stl"):
    path = EXPORTS / name
    if not path.exists():
        print(f"\n{name}\n  FAIL missing; run build_enclosure.py first")
        failures.append(name)
        continue
    if analyse(path):
        failures.append(name)

print(f"\nparts_with_problems={len(failures)}")
print("STL_VERIFY_END")
sys.exit(1 if failures else 0)
