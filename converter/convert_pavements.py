"""Makes GTA VI's pavement nodes for the city: the paths that people walk along, and how many of them. Without these nobody appears on foot.

usage: convert_pavements.py NAV NODES OUT TEMPLATES      NAV: the .wnv files; NODES: the .nod files; TEMPLATES: from templates.sh
Writes OUT/pavements/pavement_nodesN.zmt, one for each tile of 512 m that has some, numbered as the road nodes are. The game finds them by name.

The paths run along the middle of the pavements of Vice City NextGen's navmesh. At junctions of its roads they cross to the other side.
"""
import collections
import glob
import math
import os
import struct
import sys

import convert_navmesh as navmesh
from convert_roads import read_paths, tile_of
from psolib.pso_decode import Pso
from psolib.pso_write import _psin_parts, _rebuild_psin, fix_checksum

TEMPLATE = "pavements.zmt"                       # a stock tile that has all four kinds of block
ADDRESS_TYPE, NODE_TYPE, ROOT_TYPE, LINK_TYPE = 0x04DA4A78, 0x45210129, 0x79986C4A, 0x06191E31
BLOCK_OF = {ADDRESS_TYPE: 1, NODE_TYPE: 2, ROOT_TYPE: 3, LINK_TYPE: 4}      # the order in all stock tiles
BLOCK_BITS = 20                                  # of a reference: the block's number; then the place in it
NODE_BYTES, LINK_BYTES, ADDRESS_BYTES = 64, 24, 4
NO_HEADING = 302                                 # as most of the game's nodes have it
ON_PAVEMENT, OVER_ROAD, OVER_SIDE_STREET = 0x20, 0x4, 0x8      # of a link
STREET_LEVEL, PARK_LEVEL = 7, 4                  # people, 0 to 15: Leonida's streets have 4 to 8, its parks and yards 0 to 4
BESIDE_ROAD = 14.0                               # metres from a road's middle to the pavements that are its own
WIDTH_UNITS, NARROWEST, WIDEST, USED_WIDTH = 4, 2, 16, 0.75      # to a metre, to each side of the path; and how much of the pavement
SHORTEST, LONGEST, STRAIGHT = 1.5, 14.0, 0.35    # metres: links are joined to that; and how far a corner that goes may lie off the line
CROSSING_FROM, CROSSING_TO, REACH_FROM, REACH_TO = 6, 28, 2.5, 18.0      # metres along a road from its junction; and to each side of it
STEP, NEAR_PATH, LONGEST_CROSSING, SAME_HEIGHT = 0.5, 7.0, 34.0, 2.0      # metres
SQUARE = 16                                      # metres, of the squares that things are looked up by


class Paths:
    """Places, and links between them: {place's number: {other: (half width, flags)}}"""

    def __init__(self):
        self.places, self.links = [], collections.defaultdict(dict)

    def add(self, place):
        self.places.append(place)
        return len(self.places) - 1

    def link(self, a, b, width, flags):
        if a != b and b not in self.links[a]:
            self.links[a][b] = self.links[b][a] = width, flags

    def unlink(self, a, b):
        del self.links[a][b], self.links[b][a]

    def length(self, a, b):
        return math.dist(self.places[a], self.places[b])


def middle(points):
    return tuple(sum(p[k] for p in points) / len(points) for k in range(3))


def edges_of(corners):
    return [frozenset(pair) for pair in zip(corners, corners[1:] + corners[:1]) if pair[0] != pair[1]]


def pavement_pieces(folder):
    polygons = navmesh.join_old_borders(navmesh.read_city(folder))
    return [[tuple(navmesh.rounded(v) for v in c) for c in corners] for corners, (pavement, _) in polygons if pavement]


def paths_along(pieces):
    """A place in the middle of each edge that two pieces of pavement share, linked through the pieces"""
    sharing = collections.Counter(edge for corners in pieces for edge in set(edges_of(corners)))
    paths, at = Paths(), {}
    for corners in pieces:
        doors = [edge for edge in dict.fromkeys(edges_of(corners)) if sharing[edge] == 2]
        for edge in doors:
            if edge not in at:
                at[edge] = paths.add(middle(list(edge)))
        widths = {edge: math.dist(*edge) / 2 for edge in doors}
        if len(doors) == 2:
            paths.link(at[doors[0]], at[doors[1]], min(widths.values()), ON_PAVEMENT)
        elif doors:
            centre = paths.add(middle(corners))
            for edge in doors:
                paths.link(centre, at[edge], widths[edge], ON_PAVEMENT)
    return paths


def off_line(point, a, b):
    """How far a place lies from the straight line between two others"""
    way, there = [q - p for p, q in zip(a, b)], [q - p for p, q in zip(a, point)]
    length = sum(v * v for v in way)
    share = max(0.0, min(1.0, sum(v * w for v, w in zip(way, there)) / length)) if length else 0.0
    return math.dist(point, [p + share * v for p, v in zip(a, way)])


def join_short_links(paths):
    """Takes out places: those very near another, and those on a straight stretch"""
    for a in range(len(paths.places)):
        for b in list(paths.links[a]):
            if b not in paths.links[a] or paths.length(a, b) >= SHORTEST:
                continue
            for other, (width, flags) in list(paths.links[b].items()):
                paths.unlink(b, other)
                paths.link(a, other, width, flags)
    for b in range(len(paths.places)):
        if len(paths.links[b]) != 2:
            continue
        a, c = paths.links[b]
        if c in paths.links[a] or paths.length(a, c) > LONGEST or off_line(paths.places[b], paths.places[a], paths.places[c]) > STRAIGHT:
            continue
        width = min(paths.links[b][a][0], paths.links[b][c][0])
        paths.unlink(a, b), paths.unlink(b, c)
        paths.link(a, c, width, ON_PAVEMENT)


def cut_long_links(paths):
    """Puts places in long links, as the game has them"""
    for a in range(len(paths.places)):
        for b, (width, flags) in list(paths.links[a].items()):
            pieces = math.ceil(paths.length(a, b) / LONGEST)
            if b < a or pieces < 2:
                continue
            paths.unlink(a, b)
            start, end, before = paths.places[a], paths.places[b], a
            for i in range(1, pieces):
                new = paths.add(tuple(p + (q - p) * i / pieces for p, q in zip(start, end)))
                paths.link(before, new, width, flags)
                before = new
            paths.link(before, b, width, flags)


def by_square(things, places_of):
    found = collections.defaultdict(list)
    for thing in things:
        for square in {(int(p[0] // SQUARE), int(p[1] // SQUARE)) for p in places_of(thing)}:
            found[square].append(thing)
    return found


def squares_near(place):
    x, y = int(place[0] // SQUARE), int(place[1] // SQUARE)
    return [(x + i, y + j) for i in (-1, 0, 1) for j in (-1, 0, 1)]


def is_inside(place, corners):
    """Seen from above; the corners go round against the clock"""
    if abs(place[2] - middle(corners)[2]) > SAME_HEIGHT:
        return False
    return all((b[0] - a[0]) * (place[1] - a[1]) - (b[1] - a[1]) * (place[0] - a[0]) >= 0 for a, b in zip(corners, corners[1:] + corners[:1]))


def pavement_beside(start, way, pieces):
    """The first place on a pavement from the middle of a road to one side, or None"""
    for step in range(int(REACH_FROM / STEP), int(REACH_TO / STEP) + 1):
        place = start[0] + way[0] * step * STEP, start[1] + way[1] * step * STEP, start[2]
        if any(is_inside(place, corners) for square in squares_near(place) for corners in pieces.get(square, ())):
            return place
    return None


def nearest_path(place, paths, near):
    candidates = [(math.dist(place, paths.places[n]), n) for square in squares_near(place) for n in near.get(square, ()) if paths.links[n]]
    distance, n = min(candidates, default=(math.inf, None))
    return n if distance < NEAR_PATH else None


def add_crossings(paths, roads, pieces):
    """At each arm of each junction, the nearest place to it where there is a pavement on both sides"""
    pieces_near = by_square(pieces, lambda corners: corners + [middle(corners)])
    near = by_square(range(len(paths.places)), lambda n: [paths.places[n]])
    added = collections.Counter()
    for node in roads.values():
        if len(node.links) < 3:
            continue
        for other in node.links:
            end = roads[other].position
            length = math.dist(node.position[:2], end[:2])
            if not length:
                continue
            along = (end[0] - node.position[0]) / length, (end[1] - node.position[1]) / length
            flags = OVER_SIDE_STREET if node.side or roads[other].side else OVER_ROAD
            pair = crossing(node.position, end, along, length, paths, pieces_near, near)
            if pair and pair[1] not in paths.links[pair[0]]:
                paths.link(*pair, WIDEST / WIDTH_UNITS / 2, flags)
                added[flags] += 1
    return added


def crossing(start, end, along, length, paths, pieces, near):
    for far in range(CROSSING_FROM, min(CROSSING_TO, int(length)) + 1):
        share = far / length
        place = [p + (q - p) * share for p, q in zip(start, end)]
        left = pavement_beside(place, (-along[1], along[0]), pieces)
        right = left and pavement_beside(place, (along[1], -along[0]), pieces)
        if not right:
            continue
        a, b = nearest_path(left, paths, near), nearest_path(right, paths, near)
        if a is not None and b is not None and a != b and paths.length(a, b) < LONGEST_CROSSING:
            return a, b
    return None


def road_places(roads):
    """Places along the roads that people live by"""
    out = []
    for node in roads.values():
        for other in node.links:
            end = roads[other]
            if node.side or end.side:
                continue
            steps = max(1, int(math.dist(node.position, end.position) // 4))
            out += [tuple(p + (q - p) * i / steps for p, q in zip(node.position, end.position)) for i in range(steps)]
    return out


def level_at(place, near_roads):
    beside = any(math.dist(place, p) < BESIDE_ROAD for square in squares_near(place) for p in near_roads.get(square, ()))
    return STREET_LEVEL if beside else PARK_LEVEL


def reference(kind, at):
    return BLOCK_OF[kind] | at << BLOCK_BITS


def tile_content(nodes, links):
    """The blocks of a file. nodes: [(address, place, [addresses of links])]; links: [(from, to, width, flags, level)]"""
    addresses, node_data = bytearray(), bytearray()
    for address, place, listed in nodes:
        node_data += struct.pack("<HHIQHHI8x4fI4xII", *address, 0, reference(ADDRESS_TYPE, len(addresses)), len(listed), len(listed), 0, *place, 0.0, NO_HEADING, 0, 0)
        addresses += b"".join(struct.pack("<HH", *link) for link in listed)
    link_data = b"".join(struct.pack("<4HBB2xIIB3x", *start, *end, width, width, flags, 0, level) for start, end, width, flags, level in links)
    root = struct.pack("<QHHIQHHI", reference(NODE_TYPE, 0), len(nodes), len(nodes), 0, reference(LINK_TYPE, 0) if links else 0, len(links), len(links), 0)
    return {ADDRESS_TYPE: bytes(addresses), NODE_TYPE: bytes(node_data), ROOT_TYPE: root, LINK_TYPE: link_data}


def tiles(paths, roads):
    """{tile: blocks}. The nodes of a tile are in the order of their y, as the game looks them up; a link is in the tile that it starts in"""
    near_roads = by_square(road_places(roads), lambda place: [place])
    used = [n for n in range(len(paths.places)) if paths.links[n]]
    of_tile = collections.defaultdict(list)
    for n in sorted(used, key=lambda n: (paths.places[n][1], paths.places[n][0])):
        of_tile[tile_of(paths.places[n])].append(n)
    address = {n: (tile, i) for tile, members in of_tile.items() for i, n in enumerate(members)}
    links, listed = collections.defaultdict(list), collections.defaultdict(list)
    for a in used:
        for b, (width, flags) in paths.links[a].items():
            if b < a:                            # it is there from the other end
                continue
            tile = address[a][0]
            for n in (a, b):
                listed[n].append((tile, len(links[tile])))
            level = level_at(middle([paths.places[a], paths.places[b]]), near_roads)
            units = max(NARROWEST, min(WIDEST, int(width * USED_WIDTH * WIDTH_UNITS)))
            links[tile].append((address[a], address[b], units, flags, level))
    return {tile: tile_content([(address[n], paths.places[n], listed[n]) for n in members], links[tile]) for tile, members in of_tile.items()}


def file_of(template, blocks):
    at, size, table, _ = _psin_parts(template)
    order = [kind for kind, _ in table]
    if order != sorted(BLOCK_OF, key=BLOCK_OF.get):
        raise ValueError("the template has other blocks: %s" % ["%08x" % kind for kind in order])
    if not blocks[LINK_TYPE]:
        order.remove(LINK_TYPE)                  # the two stock tiles with places but no links leave it out
    return fix_checksum(_rebuild_psin(template, at, size, [(kind, len(blocks[kind])) for kind in order], [blocks[kind] for kind in order]))


def main(nav, nodes, out, templates):
    pieces, roads = pavement_pieces(nav), read_paths(nodes)
    paths = paths_along(pieces)
    join_short_links(paths)
    cut_long_links(paths)
    crossings = add_crossings(paths, roads, pieces)
    with open(os.path.join(templates, TEMPLATE), "rb") as f:
        template = f.read()
    folder = os.path.join(out, "pavements")
    os.makedirs(folder, exist_ok=True)
    for old in glob.glob(os.path.join(glob.escape(folder), "*.zmt")):
        os.remove(old)
    found = tiles(paths, roads)
    for tile, blocks in found.items():
        with open(os.path.join(folder, "pavement_nodes%d.zmt" % tile), "wb") as f:
            f.write(file_of(template, blocks))
    count = sum(len(blocks[NODE_TYPE]) for blocks in found.values()) // NODE_BYTES
    print("%d places in %d tiles, %d links; %d crossings of roads, %d of side streets" % (
        count, len(found), sum(len(blocks[LINK_TYPE]) for blocks in found.values()) // LINK_BYTES, crossings[OVER_ROAD], crossings[OVER_SIDE_STREET]))


if __name__ == "__main__":
    if len(sys.argv) != 5:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
