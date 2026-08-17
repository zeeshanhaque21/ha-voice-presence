"""Locate the over-used edges in an exported STL instead of guessing at them.

Run:
    python3 diagnose_stl.py exports/lid.stl

Two cleanup attempts moved the over-used edge count without clearing it, which
means the theory behind them was wrong rather than incomplete.  This reports
where the bad edges actually are, so the feature responsible can be identified
from its coordinates.
"""

import struct
import sys
from collections import defaultdict
from pathlib import Path


def read_binary_stl(path):
    data = path.read_bytes()
    count = struct.unpack_from("<I", data, 80)[0]
    triangles = []
    offset = 84
    for _ in range(count):
        values = struct.unpack_from("<12f", data, offset)
        triangles.append((values[3:6], values[6:9], values[9:12]))
        offset += 50
    return triangles


def cluster(points, radius=3.0):
    """Group points so a list of 70 edges becomes a handful of named regions."""
    groups = []
    for point in points:
        for group in groups:
            cx = sum(p[0] for p in group) / len(group)
            cy = sum(p[1] for p in group) / len(group)
            cz = sum(p[2] for p in group) / len(group)
            if (
                abs(point[0] - cx) <= radius
                and abs(point[1] - cy) <= radius
                and abs(point[2] - cz) <= radius
            ):
                group.append(point)
                break
        else:
            groups.append([point])
    return sorted(groups, key=len, reverse=True)


path = Path(sys.argv[1] if len(sys.argv) > 1 else "exports/lid.stl")
triangles = read_binary_stl(path)

directed = defaultdict(int)
for a, b, c in triangles:
    if len(set((a, b, c))) < 3:
        continue
    for start, end in ((a, b), (b, c), (c, a)):
        directed[(start, end)] += 1

bad = [edge for edge, times in directed.items() if times > 1]
print(f"{path.name}: {len(triangles)} triangles, {len(bad)} over-used edges\n")

midpoints = [
    tuple(round((s[i] + e[i]) / 2, 2) for i in range(3)) for s, e in bad
]
for group in cluster(midpoints):
    xs = [p[0] for p in group]
    ys = [p[1] for p in group]
    zs = [p[2] for p in group]
    print(
        f"{len(group):3} edges near "
        f"x {min(xs):7.2f}..{max(xs):7.2f}  "
        f"y {min(ys):7.2f}..{max(ys):7.2f}  "
        f"z {min(zs):7.2f}..{max(zs):7.2f}"
    )
