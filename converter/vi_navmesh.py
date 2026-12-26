"""Writes a tile of GTA VI's navmesh (.znv, resource version 79). Its layout is in NOTES.md; rpf9_navmesh.py reads it."""
import collections
import math
import struct

import numpy as np

import rpf9_namehash

SIDE, GRID, WEST = 128, 512, -32768              # metres, tiles, metres; the same in both directions
POINTER = 0x50000000
ROOT_BYTES, NODE_BYTES, LEAF_BYTES, LIST_BYTES = 0x100, 0x60, 0x20, 0x30
VERSION, BUILD = 0x00010015, 0x09090516
HAS_POLYGONS, HAS_CLIMBS = 1, 2                  # flags of a tile; 8: water. We have no climbs
QUANTUM = 65535
# a list: where the root has it, its bytes an item, items a page (the engine divides by these), and the stock files' first word
VERTICES, INDICES, EDGES, POLYGONS = (0x70, 6, 2730, 0x141264AB8), (0x80, 2, 8192, 0x141264AA8), (0x88, 12, 1365, 0x141264AC8), (0x98, 44, 372, 0x141264AD8)
PAVEMENT, ROAD, STRIP, ROUTE = 0x10, 0x20, 0x88, 0x08       # byte +0x19 of a polygon, and ROUTE of byte +0x1B
PEOPLE_AT, PEOPLE_SHIFT, PEOPLE_MASK = 0x1A, 4, 7            # byte: how many people walk there (sub_143A736F0)
SMALL, SMALL_AREA = 1, 2.0                       # flag; square metres
NOBODY, NO_TILE = 0xFFFF, 0xFFFFFFFF
OPEN, JOINED, STRIP_OPEN, STRIP_JOINED = 0x12, 0x10, 0x18, 0x10      # an edge's last word; stock strips have leftovers above bit 4
SPACE_UNITS, SPACE_MOST, UNKNOWN_SPACE = 32, 255, 255       # to a metre; the second byte of a corner is not understood, 255 is common
SPACE_HEIGHT = 1.5                               # metres: obstacles on another floor do not count
LEAF_SIDE = 16                                   # metres
MOST_CORNERS = 15
CHUNK = 0x10000                                  # the game loads a file in parts that end at such a multiple, and not beside one another


def cell(value):
    return int((value - WEST) // SIDE)


def corner(n):
    return float(WEST + SIDE * n)


def grid_number(place):
    return place[1] * GRID + place[0]


def name_of(place):
    return "navmesh[%d][%d]" % place


def file_name(place):
    return name_of(place) + ".znv"


def name_number(place):
    return int.from_bytes(rpf9_namehash.name_hash(name_of(place)), "little")


def flat_area(corners):
    """Seen from above; below 0 if the polygon faces down"""
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(corners, corners[1:] + corners[:1])) / 2


def on_border(a, b, place):
    """Whether an edge lies on the border of its tile"""
    lines = [(axis, corner(n + far)) for axis, n in enumerate(place) for far in (0, 1)]
    return any(a[axis] == line and b[axis] == line for axis, line in lines)


def border_edges(tiles):
    """{edge on a border, as its two corners: the tiles that have it}: the game joins what lies on one another"""
    found = collections.defaultdict(set)
    for place, items in tiles.items():
        for corners, *_ in items:
            for a, b in zip(corners, corners[1:] + corners[:1]):
                if on_border(a, b, place):
                    found[frozenset((a, b))].add(place)
    return found


def split(corners):
    """A polygon in parts of no more corners than its record can count"""
    if len(corners) <= MOST_CORNERS:
        return [corners]
    middle = len(corners) // 2
    return split(corners[:middle + 1]) + split(corners[middle:] + corners[:1])


class Tile:
    def __init__(self, place, items, beside):
        self.place, self.low = place, (corner(place[0]), corner(place[1]))
        # the game looks for places for people from the first polygon to the last that has some
        ordered = sorted(items, key=lambda item: -item[2])
        self.polygons = [(part, kind) for corners, kind, _ in ordered for part in split(corners)]
        self.people = [people for corners, _, people in ordered for _ in split(corners)]
        self.numbers, self.corners = {}, []
        self.edges = []                          # per corner: (neighbour, last word)
        owner, shared = {}, set()
        for p, (corners, _) in enumerate(self.polygons):
            for edge in zip(corners, corners[1:] + corners[:1]):
                if edge in owner:
                    shared.add(edge)
                owner[edge] = p
        for a, b in shared:                      # two polygons lie on one another: neither gets a neighbour there
            owner.pop((a, b), None), owner.pop((b, a), None)
        strips, joined = [], {}
        for p, (corners, _) in enumerate(self.polygons):
            for a, b in zip(corners, corners[1:] + corners[:1]):
                if (b, a) not in owner and (a, b) in owner and beside.get(frozenset((a, b)), set()) - {place}:
                    joined[p, a, b] = len(self.polygons) + len(strips)
                    strips.append((a, b, p))
        for p, (corners, _) in enumerate(self.polygons):
            for a, b in zip(corners, corners[1:] + corners[:1]):
                other = owner.get((b, a), joined.get((p, a, b), NOBODY)) if (a, b) in owner else NOBODY
                self.edges.append((other, OPEN if other == NOBODY else JOINED))
        for a, b, p in strips:
            self.polygons.append(([b, a], STRIP))
            self.people.append(0)
            self.edges += [(NOBODY, STRIP_OPEN), (p, STRIP_JOINED)]

    def number(self, point):
        if point not in self.numbers:
            self.numbers[point] = len(self.corners)
            self.corners.append(point)
        return self.numbers[point]


def spaces(tile, points):
    """How far each corner is from the nearest edge without a neighbour, in the game's units"""
    walls, at = [], 0
    for corners, _ in tile.polygons:
        for a, b in zip(corners, corners[1:] + corners[:1]):
            if tile.edges[at][0] == NOBODY and tile.edges[at][1] == OPEN:
                walls.append((a, b))
            at += 1
    out = np.full(len(points), SPACE_MOST)
    if not walls:
        return out
    starts, ends = np.array([w[0] for w in walls]), np.array([w[1] for w in walls])
    way = (ends - starts)[:, :2]
    length = np.maximum((way ** 2).sum(1), 1e-9)
    for i, point in enumerate(points):
        from_start = point[:2] - starts[:, :2]
        share = np.clip((from_start * way).sum(1) / length, 0, 1)
        height = starts[:, 2] + share * (ends - starts)[:, 2]
        far = np.hypot(*(from_start - share[:, None] * way).T)
        far = far[np.abs(height - point[2]) < SPACE_HEIGHT]
        if len(far):
            out[i] = min(SPACE_MOST, int(far.min() * SPACE_UNITS))
    return out


def box_of(corners):
    """Whole metres: least and most x, y, z"""
    points = np.array(corners)
    low, high = np.floor(points.min(0)).astype(int), np.ceil(points.max(0)).astype(int)
    return [int(v) for pair in zip(low, high) for v in pair]


def polygon_record(own, number, first, corners, kind, people):
    box = box_of(corners)
    middle = np.mean(corners, axis=0)
    shares = [min(255, int(256 * (middle[a] - box[2 * a]) / max(1, box[2 * a + 1] - box[2 * a]))) for a in (0, 1)]
    small = SMALL if kind != STRIP and flat_area(corners) < SMALL_AREA else 0
    route = ROUTE if kind == PAVEMENT else 0
    record = struct.pack("<3I6h", own, first << 4 | len(corners), small, *box) + bytes([0, kind, people << PEOPLE_SHIFT, route, *shares, 0, 0])
    return record + struct.pack("<3I", 0, number // POLYGONS[2], 0)


class File:
    """Bytes with pointers from their own start"""

    def __init__(self):
        self.data = bytearray(ROOT_BYTES)

    def put(self, block):
        self.data += bytes(-len(self.data) % 16)
        room = CHUNK - len(self.data) % CHUNK
        if len(block) > CHUNK:
            raise ValueError("a block of %d bytes does not fit in a part of the file" % len(block))
        if len(block) > room:
            self.data += bytes(room)
        at = len(self.data)
        self.data += block
        return POINTER | at

    def write(self, at, form, *values):
        struct.pack_into(form, self.data, at & ~POINTER, *values)

    def put_list(self, kind, data):
        at, width, page, first_word = kind
        count = len(data) // width
        firsts = list(range(0, count, page))
        parts = [(self.put(data[n * width:(n + page) * width]), min(page, count - n)) for n in firsts]
        table = self.put(b"".join(struct.pack("<QQ", *part) for part in parts))
        starts = self.put(struct.pack("<%dI" % len(firsts), *firsts))
        self.write(at, "<Q", self.put(struct.pack("<QQQQQQ", first_word, count, table, starts, len(parts), 0)))


def put_tree(file, low, side, boxes, numbers, heights):
    """A square of the tile with four in it, or down at the smallest the polygons that reach into it; returns its pointer"""
    inside = [n for n in numbers if boxes[n][0] <= low[0] + side and boxes[n][1] >= low[0] and boxes[n][2] <= low[1] + side and boxes[n][3] >= low[1]]
    bottom, top = min((boxes[n][4] for n in inside), default=heights[0]), max((boxes[n][5] for n in inside), default=heights[1])
    data, children = 0, (0, 0, 0, 0)
    if side == LEAF_SIDE:
        listed = file.put(struct.pack("<%dH" % len(inside), *inside)) if inside else 0
        data = file.put(struct.pack("<QQQHHI", 0, listed, 0, len(inside), 0, 0))
    else:
        part = side // 2
        corners = (part, part), (part, 0), (0, 0), (0, part)
        children = [put_tree(file, (low[0] + x, low[1] + y), part, boxes, inside, heights) for x, y in corners]
    box = struct.pack("<8f", low[0], low[1], bottom, 0, low[0] + side, low[1] + side, top, 0)
    whole = struct.pack("<6h", low[0], low[0] + side, low[1], low[1] + side, math.floor(bottom), math.ceil(top))
    return file.put((box + whole + struct.pack("<5Q", data, *children)).ljust(NODE_BYTES, b"\0"))


def tile_file(place, items, beside):
    tile = Tile(place, items, beside)
    if len(tile.polygons) >= NOBODY:
        raise ValueError("%s has too many polygons" % name_of(place))
    indices = [tile.number(point) for corners, _ in tile.polygons for point in corners]
    points = np.array(tile.corners)
    if len(points) > QUANTUM:
        raise ValueError("%s has too many corners" % name_of(place))
    low = np.array([*tile.low, points[:, 2].min()])
    size = np.array([SIDE, SIDE, max(points[:, 2].max() - low[2], 1.0)])
    grid = np.rint((points - low) / size * QUANTUM).astype("<u2")
    space = spaces(tile, points)
    own = grid_number(place)
    edges = b"".join(struct.pack("<IHBBI", NO_TILE if other == NOBODY else own, other, space[i], UNKNOWN_SPACE, word)
                     for i, (other, word) in zip(indices, tile.edges))
    records, first = [], 0
    for number, (corners, kind) in enumerate(tile.polygons):
        records.append(polygon_record(own, number, first, corners, kind, tile.people[number]))
        first += len(corners)
    polygons = b"".join(records)

    file = File()
    file.put_list(VERTICES, grid.tobytes())
    file.put_list(INDICES, np.array(indices, "<u2").tobytes())
    file.put_list(EDGES, edges)
    file.put_list(POLYGONS, polygons)
    boxes = [box_of(corners) for corners, _ in tile.polygons]
    tree = put_tree(file, (int(low[0]), int(low[1])), SIDE, boxes, range(len(boxes)), (float(low[2]), float(low[2] + size[2])))
    file.write(tree, "<8f", *low, 0, *(low + size), 0)           # the root's box is what the corners are parts of
    file.write(0xA0, "<Q", tree)
    file.write(8, "<Q", file.put(struct.pack("<QQQQ", 0, 2, 0, 0)))
    file.write(0x10, "<II", HAS_POLYGONS, VERSION)
    file.write(0x20, "<16f", 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0)
    file.write(0x60, "<4f", *size, 0)
    file.write(0x90, "<I", len(indices))
    lists = 6 * len(points) + 2 * len(indices) + len(edges) + len(polygons)
    file.write(0xC0, "<4I", len(points), len(tile.polygons), own, lists)
    file.write(0xE8, "<I", BUILD)
    return bytes(file.data) + bytes(-len(file.data) % 16)
