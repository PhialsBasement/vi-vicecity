"""Tests the navmesh as the game will read it. usage: test_navmesh.py NAV OUT      NAV: the .wnv files; OUT: from convert_navmesh

The files are read with rpf9_navmesh.py, which was checked on all 27,644 of the game's own.
"""
import collections
import glob
import json
import os
import re
import struct
import sys

import numpy as np

import build_map_pack as build
import convert_navmesh as convert
import rpf9_navmesh
import vi_navmesh as vi

LOST_AREA = 0.002                                            # part of the city's walkable area that cutting may lose
START = 655.0 + build.SEA_SPOT[0], -872.0 + build.SEA_SPOT[1], 4.17      # Ocean Drive, where the story starts: the ground there
EXACT_HEIGHT = 0.02                                          # metres
NEAR_START, STEP = 15.0, 0.6                                 # metres: to a pavement; and the height of a kerb
LAST_STOCK_NORTH = 13184                                     # metres: the game's own tiles end there
WALKABLE_TOGETHER = 0.80                                     # of all pavement: what must hang together, over the borders of tiles too
GAME_LARGEST = 71803                                         # polygons in the game's largest tile
KIND_AT, STRIP_BIT = 0x19, 0x08
FLAGS_AT, CLIMBS_AT = 0x10, 0xA8                             # of a tile


def read_all(out):
    tiles = {}
    for path in glob.glob(os.path.join(glob.escape(out), "navmesh", "*.znv")):
        place = tuple(int(n) for n in re.search(r"\[(\d+)\]\[(\d+)\]", path).groups())
        with open(path, "rb") as f:
            data = f.read()
        tiles[place] = rpf9_navmesh.read_navmesh(data, len(data)), data
    return tiles


def corners_of(mesh, p):
    first, count = mesh.polygons[p]
    return mesh.vertices[mesh.indices[first:first + count]]


def is_strip(mesh):
    return mesh.polygons_raw[:, KIND_AT] & STRIP_BIT != 0


def strips_by_place(tiles):
    """[[(tile, polygon)]] of strips that lie on one another. Places across are exact to half a step of the converter's; heights less, in high tiles"""
    found = collections.defaultdict(list)
    for place, (mesh, _) in tiles.items():
        for p in np.nonzero(is_strip(mesh))[0]:
            ends = sorted((*np.rint(c[:2] * convert.GRAIN).astype(int), c[2]) for c in corners_of(mesh, p))
            groups = found[tuple(e[:2] for e in ends)]
            heights = [e[2] for e in ends]
            group = next((g for g in groups if np.abs(np.subtract(g[0], heights)).max() < EXACT_HEIGHT), None)
            if group is None:
                group = (heights, [])
                groups.append(group)
            group[1].append((place, int(p)))
    return [members for groups in found.values() for _, members in groups]


def area(corners):
    return vi.flat_area([tuple(c) for c in corners])


def every_tile_is_in_a_free_square_of_the_grid(tiles):
    return all(0 <= x < vi.GRID and vi.corner(y) >= LAST_STOCK_NORTH and y < vi.GRID for x, y in tiles)


def every_tile_says_its_own_place_and_size(tiles):
    for place, (mesh, data) in tiles.items():
        number, size = struct.unpack_from("<2I", data, 0xC8)
        lists = 6 * len(mesh.vertices) + 2 * len(mesh.indices) + 12 * len(mesh.edges_raw) + 44 * len(mesh.polygons)
        if number != vi.grid_number(place) or size != lists:
            return False
    return True


def every_polygon_and_every_joined_edge_names_its_own_tile(tiles):
    """The game finds the tile of a polygon by this number, and crashes on one that is not there"""
    for place, (mesh, _) in tiles.items():
        in_polygons = mesh.polygons_raw[:, :4].copy().view("<u4").ravel()
        in_edges = mesh.edges_raw[:, :4].copy().view("<u4").ravel()[mesh.neighbours != rpf9_navmesh.NO_NEIGHBOUR]
        if (in_polygons != vi.grid_number(place)).any() or (in_edges != vi.grid_number(place)).any():
            return False
    return True


def no_tile_says_that_it_has_climbs(tiles):
    """There are none, so the game must not look for the list"""
    return all(not struct.unpack_from("<I", data, FLAGS_AT)[0] & vi.HAS_CLIMBS and data[CLIMBS_AT:CLIMBS_AT + 24] == bytes(24) for _, data in tiles.values())


def pieces_of(data):
    """(start, bytes) of everything that a tile's pointers lead to"""
    pointer = lambda at: struct.unpack_from("<Q", data, at)[0] & ~vi.POINTER
    for at, width, _, _ in (vi.VERTICES, vi.INDICES, vi.EDGES, vi.POLYGONS):
        head = pointer(at)
        pages, firsts, count = pointer(head + 16), pointer(head + 24), struct.unpack_from("<I", data, head + 32)[0]
        yield from ((head, vi.LIST_BYTES), (pages, 16 * count), (firsts, 4 * count))
        yield from ((pointer(pages + 16 * n), width * struct.unpack_from("<I", data, pages + 16 * n + 8)[0]) for n in range(count))
    nodes = [pointer(0xA0)]
    while nodes:
        node = nodes.pop()
        yield node, vi.NODE_BYTES
        leaf, *children = (pointer(node + 0x2C + 8 * k) for k in range(5))
        nodes += [child for child in children if child]
        if leaf:
            yield leaf, vi.LEAF_BYTES
            yield pointer(leaf + 8), 2 * struct.unpack_from("<H", data, leaf + 0x18)[0]


def no_piece_lies_in_two_parts_of_the_file(tiles):
    """The game loads the parts apart from one another: what lies in two is broken, and it crashes near that tile"""
    return all(start // vi.CHUNK == (start + size - 1) // vi.CHUNK for _, data in tiles.values() for start, size in pieces_of(data) if size)


def no_polygon_leaves_its_tile_or_faces_down(tiles):
    for place, (mesh, _) in tiles.items():
        low = np.array([vi.corner(n) for n in place])
        if (mesh.vertices[:, :2] < low - 0.01).any() or (mesh.vertices[:, :2] > low + vi.SIDE + 0.01).any():
            return False
        for p in np.nonzero(~is_strip(mesh))[0]:
            c = corners_of(mesh, p)
            if sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(c, np.roll(c, -1, 0))) <= 0:
                return False
    return True


def neighbours_name_each_other_and_share_the_edge(tiles):
    for mesh, _ in tiles.values():
        named = collections.defaultdict(set)
        ends = {}
        for p, (first, count) in enumerate(mesh.polygons):
            for k in range(count):
                other = int(mesh.neighbours[first + k])
                ends[p, k] = {int(mesh.indices[first + k]), int(mesh.indices[first + (k + 1) % count])}
                if other != rpf9_navmesh.NO_NEIGHBOUR:
                    named[p].add((other, frozenset(ends[p, k])))
        if any((p, edge) not in named[other] for p, found in named.items() for other, edge in found):
            return False
    return True


def the_tree_finds_every_polygon_where_it_is(tiles):
    """Down the tree as the game goes (sub_1454FE7B0), at the middle of every seventh polygon"""
    for mesh, data in tiles.values():
        root = struct.unpack_from("<Q", data, 0xA0)[0] & ~vi.POINTER
        for p in range(0, len(mesh.polygons), 7):
            if p not in leaf_at(data, root, corners_of(mesh, p).mean(0)):
                return False
    return True


def leaf_at(data, node, point):
    leaf, *children = struct.unpack_from("<5Q", data, node + 0x2C)
    if leaf:
        listed, _, count = struct.unpack_from("<QQH", data, (leaf & ~vi.POINTER) + 8)
        return struct.unpack_from("<%dH" % count, data, listed & ~vi.POINTER) if count else ()
    for child in children:
        child &= ~vi.POINTER
        x0, x1, y0, y1, z0, z1 = struct.unpack_from("<6h", data, child + 0x20)
        if x0 <= point[0] <= x1 and y0 <= point[1] <= y1 and z0 - 0.1 <= point[2] <= z1 + 0.1:
            return leaf_at(data, child, point)
    return ()


def the_walkable_area_is_the_citys(tiles, folder):
    before = sum(area(c) for c, _ in convert.read_city(folder))
    after = sum(area(corners_of(mesh, p)) for mesh, _ in tiles.values() for p in np.nonzero(~is_strip(mesh))[0])
    print("  walkable: %.0f square metres before, %.0f after" % (before, after))
    return abs(after - before) < LOST_AREA * before


def strips_lie_on_those_of_the_next_tile(tiles):
    places = strips_by_place(tiles)
    alone = sum(1 for members in places if len({place for place, _ in members}) < 2)
    print("  %d places where one can walk from tile to tile, %d strips without another" % (len(places) - alone, alone))
    return alone == 0


def pavements_hang_together(tiles):
    """How much of all pavement can be reached from the largest piece, over all polygons and borders"""
    leader = {}

    def top(a):
        while leader.setdefault(a, a) != a:
            leader[a] = leader[leader[a]]
            a = leader[a]
        return a

    for place, (mesh, _) in tiles.items():
        for p, (first, count) in enumerate(mesh.polygons):
            for other in mesh.neighbours[first:first + count]:
                if other != rpf9_navmesh.NO_NEIGHBOUR:
                    leader[top((place, p))] = top((place, int(other)))
    for members in strips_by_place(tiles):
        for member in members[1:]:
            leader[top(member)] = top(members[0])
    size, everything = collections.Counter(), 0.0
    for place, (mesh, _) in tiles.items():
        for p in np.nonzero(mesh.polygons_raw[:, KIND_AT] & vi.PAVEMENT)[0]:
            a = area(corners_of(mesh, p))
            size[top((place, int(p)))] += a
            everything += a
    largest = size.most_common(1)[0][1]
    print("  %.0f of %.0f square metres of pavement hang together" % (largest, everything))
    return largest > WALKABLE_TOGETHER * everything


def there_is_a_pavement_at_the_start(tiles):
    x, y, z = START
    near = []
    for mesh, _ in tiles.values():
        for p in np.nonzero(mesh.polygons_raw[:, KIND_AT] & vi.PAVEMENT)[0]:
            c = corners_of(mesh, p)
            far = np.hypot(c[:, 0] - x, c[:, 1] - y).min()
            near.append((far, c[:, 2].mean() - z))
    far, height = min(near)
    print("  the nearest pavement is %.1f m from the start, %.2f m above the road" % (far, height))
    return far < NEAR_START and abs(height) < STEP


def people_appear_on_pavements_and_the_game_finds_all_such_places(tiles):
    """It searches from the first polygon to the last with people (sub_143A6A350), so those must come first"""
    places, on_pavement = 0, 0
    for mesh, _ in tiles.values():
        people = mesh.polygons_raw[:, vi.PEOPLE_AT] >> vi.PEOPLE_SHIFT & vi.PEOPLE_MASK
        found = np.nonzero(people)[0]
        if len(found) and found.max() != len(found) - 1:
            return False
        places += len(found)
        on_pavement += (mesh.polygons_raw[found, KIND_AT] & vi.PAVEMENT != 0).sum()
    print("  %d polygons where people appear, %d of them on pavements" % (places, on_pavement))
    return places > 0 and on_pavement > places / 2


def no_tile_is_larger_than_the_games_largest(tiles):
    return max(len(mesh.polygons) for mesh, _ in tiles.values()) < GAME_LARGEST


def the_loader_mod_has_every_tile(tiles, out):
    with open(os.path.join(out, "navmesh.json")) as f:
        listed = {(t["name"], t["place"]) for t in json.load(f)["tiles"]}
    return listed == {("%016x" % vi.name_number(place), vi.grid_number(place)) for place in tiles}


def main(folder, out):
    tiles = read_all(out)
    checks = [(check, (tiles,)) for check in (
        every_tile_is_in_a_free_square_of_the_grid, every_tile_says_its_own_place_and_size,
        every_polygon_and_every_joined_edge_names_its_own_tile, no_tile_says_that_it_has_climbs, no_piece_lies_in_two_parts_of_the_file,
        no_polygon_leaves_its_tile_or_faces_down,
        neighbours_name_each_other_and_share_the_edge, the_tree_finds_every_polygon_where_it_is, strips_lie_on_those_of_the_next_tile,
        pavements_hang_together, people_appear_on_pavements_and_the_game_finds_all_such_places, there_is_a_pavement_at_the_start, no_tile_is_larger_than_the_games_largest)]
    checks += [(the_walkable_area_is_the_citys, (tiles, folder)), (the_loader_mod_has_every_tile, (tiles, out))]
    failed = 0
    for check, given in checks:
        good = check(*given)
        failed += not good
        print("PASS" if good else "FAIL", check.__name__.replace("_", " "), flush=True)
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
