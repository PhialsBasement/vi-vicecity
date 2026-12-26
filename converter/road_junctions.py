"""The junctions of the roads: which kind each is, and the record that the game has of a full one.

A record has the heights of the junction's surface in cells of 3 m, for cars far away, which have no collision to stand on.
Read from the game's own: at 66 junctions the heights give the node's own height to 1 cm.
"""
import collections
import math
import struct

JUNCTION_TYPE, JUNCTIONS, HEIGHT_TYPE, HEIGHTS = 0x97996DFF, 0xD5B0DF93, 0x11, 0x6C82E61D
KEY, FULL, FORK, MERGE = 0x100, 0x10, 0x4, 0x2                                # flags of a node
UNMANAGED = 1 << 31                                                           # a full junction that the game never brings to life (sub_1435F29D0): cars there only avoid each other
GIVE_WAY = 1 << 29                                                            # of a node next to a junction: cars from there let the others go first (sub_1435F0570)
LONGEST_RING = 100.0                                                          # metres around
RECORD = '<HHhHiihHBB2x'                                                      # tile, node, highest, 0, west, south, lowest, first height, cells across, cells up
CELL, BORDER, PLACE_STEPS, HEIGHT_STEPS, MOST_HEIGHT = 3.0, 1.5, 32, 16, 255    # metres, metres, to a metre, to a metre

Grid = collections.namedtuple('Grid', 'west south across up')                 # west, south: of the first height, in metres


def is_fork(node):
    return len(node.links) == 3 and sum(there > 0 for there, _ in node.links.values()) == 2 and sum(back > 0 for _, back in node.links.values()) == 1


def is_merge(node):
    return len(node.links) == 3 and sum(there > 0 for there, _ in node.links.values()) == 1 and sum(back > 0 for _, back in node.links.values()) == 2


def is_full(node):
    return len(node.links) > 2 and not is_fork(node) and not is_merge(node)


def grids(nodes):
    """{junction: Grid} that reaches over the nodes next to it"""
    made = {}
    for a in sorted(nodes):
        if not is_full(nodes[a]):
            continue
        around = [nodes[b].position for b in (a, *nodes[a].links)]
        low = [math.floor((min(p[i] for p in around) - BORDER) * PLACE_STEPS) / PLACE_STEPS for i in (0, 1)]
        cells = [math.ceil((max(p[i] for p in around) + BORDER - low[i]) / CELL) + 1 for i in (0, 1)]
        made[a] = Grid(*low, *cells)
    return made


def points(grid):
    """The places of a grid's heights: from west to east, and so on to the north"""
    return [(grid.west + CELL * i, grid.south + CELL * j) for j in range(grid.up) for i in range(grid.across)]


def heading(nodes, a, b):
    (ax, ay, _), (bx, by, _) = nodes[a].position, nodes[b].position
    return math.atan2(by - ay, bx - ax)


def turn_between(before, after):
    """In radians, to the left"""
    return (after - before + math.pi) % (2 * math.pi) - math.pi


def leftmost_one_way(nodes, a, b):
    """(turn, node) that a car from a to b gets to if it stays on one-way roads and turns left as sharply as it can, or None"""
    ways = [c for c, (there, back) in nodes[b].links.items() if there and not back and c != a]
    return max(((turn_between(heading(nodes, a, b), heading(nodes, b, c)), c) for c in ways), default=None)


def ring_from(nodes, start, after):
    """The nodes of the small one-way ring, driven to the left, that begins with a link; None if it does not come back"""
    path, turned, length = [start, after], 0, math.dist(nodes[start].position, nodes[after].position)
    while length < LONGEST_RING:
        way = leftmost_one_way(nodes, *path[-2:])
        if way is None:
            return None
        turn, here = way
        turned, length = turned + turn, length + math.dist(nodes[path[-1]].position, nodes[here].position)
        if here == start:
            turned += turn_between(heading(nodes, path[-1], start), heading(nodes, start, after))
            return path if turned > math.pi else None                       # once around to the left, not to the right
        if here in path:
            return None
        path.append(here)
    return None


def roundabouts(nodes, signalled):
    """({junction in a roundabout}, {node that leads into one}). Without right of way cars fill such a ring until none can leave it."""
    inside, entries = set(), set()
    for start in sorted(a for a, n in nodes.items() if len(n.links) > 2 and a not in signalled):
        for after, (there, back) in sorted(nodes[start].links.items()):
            ring = ring_from(nodes, start, after) if there and not back else None
            members = [a for a in ring or () if len(nodes[a].links) > 2]
            if len(members) < 2 or signalled.intersection(members):
                continue
            inside.update(members)
            entries.update(b for a in members for b, (_, into) in nodes[a].links.items() if into and b not in ring)
    return inside, entries


def flags_of(node, is_key, is_managed, gives_way):
    if gives_way:
        return KEY | GIVE_WAY
    if not is_key:
        return 0
    if is_fork(node) or is_merge(node):
        return KEY | (FORK if is_fork(node) else MERGE)
    if not is_full(node):
        return KEY
    return KEY | FULL if is_managed else KEY | FULL | UNMANAGED


def record(address, grid, heights, first):
    """(record, its heights as the file has them); first: how many heights the file has already"""
    lowest, highest = math.floor(min(heights) * HEIGHT_STEPS), math.ceil(max(heights) * HEIGHT_STEPS)
    highest = max(highest, lowest + 1)
    stored = bytes(round((h * HEIGHT_STEPS - lowest) / (highest - lowest) * MOST_HEIGHT) for h in heights)
    return struct.pack(RECORD, *address, highest, 0, round(grid.west * PLACE_STEPS), round(grid.south * PLACE_STEPS), lowest, first, grid.across, grid.up), stored
