"""Turns Vice City NextGen's navmesh into GTA VI's: where people can walk, and where the pavements and roads are.

usage: convert_navmesh.py NAV NODES OUT NAME      NAV: a folder with the .wnv files of navmeshes.img; NODES: one with the .nod files of paths.img
Writes OUT/navmesh/navmesh[X][Y].znv, and OUT/navmesh.json for the loader mod, which gives the game each tile's place in its grid.

GTA IV cuts its mesh in squares of 100 m, GTA VI in squares of 128 m, so every polygon is cut anew. Polygons of one tile name their neighbours.
Tiles do not: each has strips without width on its border, and the game joins those that lie on one another.
"""
import collections
import glob
import json
import math
import os
import sys

import numpy as np

import build_map_pack as build
import iv_navmesh
import vi_navmesh as vi
from convert_roads import read_paths

IV_SIDE = 100.0                                  # metres
PAVEMENT = 1 << 2                                # of a polygon's first word: Ocean Drive's kerbs, the promenade
RANGE_FIRST, COUNT_SHIFT, COUNT_MASK = 0x7FFF, 21, 15
PEOPLE_SHIFT, PEOPLE_MASK = 29, 7                # of its second word: how many people walk there, 0 to 7; GTA VI has the same scale
GRAIN = 256.0                                    # places to a metre that corners are rounded to
SAME_PLACE, SAME_HEIGHT = 0.05, 0.6              # metres: corners on both sides of an old border that are one
SMALLEST = 0.004                                 # square metres; smaller pieces are left out
LANE_WIDTH, ROAD_MARGIN, ROAD_HEIGHT = 4.0, 1.0, 2.0     # metres
SQUARE = 16                                      # metres: no road is wider than two of them
ROAD_STEP = 2.0                                  # metres between the points of a road that polygons are held against


def read_city(folder):
    """[(corners (n, 3) in this game's place, (on a pavement, how many people))] of all tiles"""
    polygons = []
    for path in sorted(glob.glob(os.path.join(folder, "*.wnv"))):
        if not iv_navmesh.name_place(path):      # the deck of a boat
            continue
        tile = iv_navmesh.read(path)
        corners = tile.vertices + np.array(build.SEA_SPOT)
        words = tile.polygons[:, :8].copy().view("<u4").reshape(-1, 2)
        for flags, place in words.tolist():
            first, count = place & RANGE_FIRST, flags >> COUNT_SHIFT & COUNT_MASK
            polygons.append((corners[tile.indices[first:first + count]], (bool(flags & PAVEMENT), place >> PEOPLE_SHIFT & PEOPLE_MASK)))
    return polygons


def rounded(value):
    return round(value * GRAIN) / GRAIN


def border_of(a, b):
    """(axis, place) of the line between two of GTA IV's tiles that an edge lies on, or None"""
    for axis in (0, 1):
        line = round(a[axis] / IV_SIDE) * IV_SIDE
        if abs(a[axis] - line) < SAME_PLACE and abs(b[axis] - line) < SAME_PLACE:
            return axis, line
    return None


def join_old_borders(polygons):
    """Gives polygons on both sides of an old border the same corners there, so that they stay neighbours"""
    on_line = collections.defaultdict(list)
    for corners, _ in polygons:
        for k in range(len(corners)):
            line = border_of(corners[k], corners[(k + 1) % len(corners)])
            if line:
                on_line[line] += [tuple(corners[k]), tuple(corners[(k + 1) % len(corners)])]
    places = {line: one_of_each(points, 1 - line[0], line) for line, points in on_line.items()}
    out = []
    for corners, use in polygons:
        made = []
        for k in range(len(corners)):
            a, b = corners[k], corners[(k + 1) % len(corners)]
            line = border_of(a, b)
            made += between(a, b, 1 - line[0], places[line]) if line else [tuple(a)]
        out.append((moved_to(made, places), use))
    return out


def one_of_each(points, along, line):
    """The different corners on a border, in order: those at one place and height become one"""
    kept = []
    for point in sorted(points, key=lambda p: (p[along], p[2])):
        near = [k for k in kept[-8:] if abs(k[along] - point[along]) < SAME_PLACE and abs(k[2] - point[2]) < SAME_HEIGHT]
        if not near:
            place = [0.0, 0.0, point[2]]
            place[line[0]], place[along] = line[1], point[along]
            kept.append(tuple(place))
    return kept


def between(a, b, along, places):
    """The first corner of an edge, and the corners of the other side that lie on it"""
    length = b[along] - a[along]
    found = []
    for place in places:
        share = (place[along] - a[along]) / length if length else 0.0
        inside = abs(place[along] - a[along]) >= SAME_PLACE and abs(place[along] - b[along]) >= SAME_PLACE and 0 < share < 1
        if inside and abs(a[2] + share * (b[2] - a[2]) - place[2]) < SAME_HEIGHT:
            found.append((share, place))
    return [tuple(a)] + [place for _, place in sorted(found)]


def moved_to(corners, places):
    """Corners on an old border moved to the one that stands for them"""
    out = []
    for corner in corners:
        for axis in (0, 1):
            line = axis, round(corner[axis] / IV_SIDE) * IV_SIDE
            if abs(corner[axis] - line[1]) >= SAME_PLACE or line not in places:
                continue
            near = [p for p in places[line] if abs(p[1 - axis] - corner[1 - axis]) < SAME_PLACE and abs(p[2] - corner[2]) < SAME_HEIGHT]
            corner = near[0] if near else corner
        out.append(corner)
    return out


def cut_point(a, b, axis, line):
    """Where an edge crosses a line; the same from both of its polygons"""
    a, b = min(a, b), max(a, b)
    share = (line - a[axis]) / (b[axis] - a[axis])
    point = [p + (q - p) * share for p, q in zip(a, b)]
    point = [rounded(v) for v in point]
    point[axis] = line
    return tuple(point)


def half(corners, axis, line, side):
    """The part of a polygon on one side of a line; side: 1 above it, -1 below"""
    out = []
    for k, a in enumerate(corners):
        b = corners[(k + 1) % len(corners)]
        da, db = side * (a[axis] - line), side * (b[axis] - line)
        if da >= 0:
            out.append(a)
        if da * db < 0:
            out.append(cut_point(a, b, axis, line))
    return out


def cut(corners):
    """{tile: the part of a polygon in it}"""
    low, high = [min(c[a] for c in corners) for a in (0, 1)], [max(c[a] for c in corners) for a in (0, 1)]
    found = {}
    for x in range(vi.cell(low[0]), vi.cell(high[0]) + 1):
        for y in range(vi.cell(low[1]), vi.cell(high[1]) + 1):
            part = corners
            for axis, n in ((0, x), (1, y)):
                part = half(half(part, axis, vi.corner(n), 1), axis, vi.corner(n + 1), -1) if part else part
            part = [c for k, c in enumerate(part) if c != part[k - 1]]
            if len(part) >= 3 and vi.flat_area(part) >= SMALLEST:
                found[x, y] = part
    return found


def road_points(folder):
    """{square: [(x, y, z, half the road's width)]}"""
    nodes = read_paths(folder)
    points = collections.defaultdict(list)
    for node in nodes.values():
        for other, (there, back) in node.links.items():
            if node.side or nodes[other].side:           # beach tracks and alleys: people walk there
                continue
            end = nodes[other].position
            steps = max(1, math.ceil(math.dist(node.position, end) / ROAD_STEP))
            for i in range(steps + 1):
                x, y, z = (p + (q - p) * i / steps for p, q in zip(node.position, end))
                points[int(x // SQUARE), int(y // SQUARE)].append((x, y, z, (there + back) * LANE_WIDTH / 2 + ROAD_MARGIN))
    return points


def on_road(centre, points):
    x, y, z = centre
    square = int(x // SQUARE), int(y // SQUARE)
    near = (p for i in (-1, 0, 1) for j in (-1, 0, 1) for p in points.get((square[0] + i, square[1] + j), ()))
    return any(math.hypot(p[0] - x, p[1] - y) < p[3] and abs(p[2] - z) < ROAD_HEIGHT for p in near)


def convert(folder, nodes, out, name):
    polygons = join_old_borders(read_city(folder))
    roads = road_points(nodes)
    tiles = collections.defaultdict(list)
    for corners, (pavement, people) in polygons:
        corners = [tuple(rounded(v) for v in c) for c in corners]
        for place, part in cut(corners).items():
            kind = vi.PAVEMENT if pavement else vi.ROAD if on_road(np.mean(part, axis=0), roads) else 0
            tiles[place].append((part, kind, people))
    beside = vi.border_edges(tiles)
    os.makedirs(os.path.join(out, "navmesh"), exist_ok=True)
    for old in glob.glob(os.path.join(glob.escape(out), "navmesh", "*.znv")):
        os.remove(old)
    listed = []
    for place, items in sorted(tiles.items()):
        with open(os.path.join(out, "navmesh", vi.file_name(place)), "wb") as f:
            f.write(vi.tile_file(place, items, beside))
        listed.append({"name": "%016x" % vi.name_number(place), "place": vi.grid_number(place)})
    with open(os.path.join(out, "navmesh.json"), "w") as f:
        json.dump({"pack": name, "tiles": listed}, f, indent=1)
    count = collections.Counter(kind for items in tiles.values() for _, kind, _ in items)
    print("%d polygons in %d tiles: %d on pavements, %d on roads" % (sum(count.values()), len(tiles), count[vi.PAVEMENT], count[vi.ROAD]))
    print("how many people walk there: %s polygons" % sorted(collections.Counter(people for items in tiles.values() for _, _, people in items).items()))


if __name__ == "__main__":
    if len(sys.argv) != 5:
        raise SystemExit(__doc__)
    convert(*sys.argv[1:])
