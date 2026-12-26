"""Tests the pavement nodes as the game will find them. usage: test_pavements.py NAV OUT      OUT: from convert_pavements

What is asked of our tiles was found to be true of all 393 of the game's own.
"""
import collections
import glob
import math
import os
import re
import struct
import sys

import convert_pavements as pavements
from convert_roads import tile_of
from psolib.pso_decode import Pso
from psolib.pso_write import fix_checksum

START = 655.0, 14328.0, 4.2                          # where the story starts, on Ocean Drive
NEAR_START = 12.0                                    # metres
LONGEST_LINK = 40.0                                  # metres; of the game's 111,471 links 1 in 100 is over 34
MOST_NODES = 3022                                    # in the game's fullest tile
OFF_PAVEMENT = 0.05                                  # part of the places that may lie beside a pavement: long links cut corners
HANGS_TOGETHER = 0.75                                # part of all paths that must be one network


def read_tiles(out):
    """({address: (place, addresses of links)}, {address: (from, to, half width, flags, level)}, {tile: file})"""
    nodes, links, files = {}, {}, {}
    for path in glob.glob(os.path.join(glob.escape(out), "pavements", "*.zmt")):
        tile = int(re.search(r"(\d+)\.zmt$", path)[1])
        with open(path, "rb") as f:
            data = files[tile] = f.read()
        pso = Pso(data)
        start = lambda reference: pso.blocks[(reference & (1 << pavements.BLOCK_BITS) - 1) - 1]["pos"] + (reference >> pavements.BLOCK_BITS)
        root = next(b["pos"] for b in pso.blocks if b["type"] == pavements.ROOT_TYPE)
        first_node, node_count, first_link, link_count = struct.unpack_from("<QH6xQH", data, root)
        for i in range(node_count):
            at = start(first_node) + pavements.NODE_BYTES * i
            address, listed, count = struct.unpack_from("<HH", data, at), *struct.unpack_from("<QH", data, at + 8)
            place = struct.unpack_from("<3f", data, at + 32)
            nodes[tile, i] = address, place, [struct.unpack_from("<HH", data, start(listed) + pavements.ADDRESS_BYTES * k) for k in range(count)]
        for i in range(link_count):
            a, i1, b, i2, width, _, flags, _, level = struct.unpack_from("<4HBB2xIIB", data, start(first_link) + pavements.LINK_BYTES * i)
            links[tile, i] = (a, i1), (b, i2), width, flags, level
    return nodes, links, files


def every_place_is_in_its_tile_and_in_order(nodes, links):
    for (tile, i), (address, place, _) in nodes.items():
        after = nodes.get((tile, i + 1))
        if address != (tile, i) or tile_of(place) != tile or (after and after[1][1] < place[1]):
            return False
    return True


def every_link_is_named_by_both_of_its_ends_and_no_other(nodes, links):
    named = collections.defaultdict(set)
    for address, (_, _, listed) in nodes.items():
        for link in listed:
            named[link].add(address)
    return named.keys() == links.keys() and all(named[a] == {link[0], link[1]} and link[0][0] == a[0] for a, link in links.items())


def links_are_as_long_and_wide_as_the_games(nodes, links):
    longest = max(math.dist(nodes[a][1], nodes[b][1]) for a, b, *_ in links.values())
    print("  the longest link is %.1f m" % longest)
    return longest < LONGEST_LINK and all(pavements.NARROWEST <= link[2] <= pavements.WIDEST and 0 < link[4] <= 15 for link in links.values())


def no_tile_is_fuller_than_the_games(nodes, links):
    return max(collections.Counter(tile for tile, _ in nodes).values()) <= MOST_NODES


def there_are_people_at_the_start(nodes, links):
    near = min((math.dist(place, START), address) for address, (_, place, _) in nodes.items())
    level = max(link[4] for link in links.values() if near[1] in link[:2])
    print("  the nearest path is %.1f m from the start, with level %d" % (near[0], level))
    return near[0] < NEAR_START and level == pavements.STREET_LEVEL


def the_paths_hang_together(nodes, links):
    neighbours = collections.defaultdict(list)
    for a, b, *_ in links.values():
        neighbours[a].append(b), neighbours[b].append(a)
    largest, seen = 0, set()
    for start in nodes:
        if start in seen:
            continue
        waiting, size = [start], 0
        seen.add(start)
        while waiting:
            size += 1
            new = [n for n in neighbours[waiting.pop()] if n not in seen]
            seen.update(new)
            waiting += new
        largest = max(largest, size)
    print("  %d of %d places are in one network" % (largest, len(nodes)))
    return largest > HANGS_TOGETHER * len(nodes)


def places_lie_on_pavements(nodes, links, pieces):
    near = pavements.by_square(pieces, lambda corners: corners + [pavements.middle(corners)])
    beside = 0
    for _, place, _ in nodes.values():
        around = [corners for square in pavements.squares_near(place) for corners in near.get(square, ())]
        beside += not any(on_or_near(place, corners) for corners in around)
    print("  %d of %d places lie beside a pavement" % (beside, len(nodes)))
    return beside < OFF_PAVEMENT * len(nodes)


def on_or_near(place, corners):
    edge = min(pavements.off_line(place, a, b) for a, b in zip(corners, corners[1:] + corners[:1]))
    return edge < 0.5 or pavements.is_inside(place, corners)


def files_have_the_checksum_that_the_game_wants(files):
    return all(fix_checksum(data) == data for data in files.values())


def main(nav, out):
    nodes, links, files = read_tiles(out)
    results = [(check, check(nodes, links)) for check in (
        every_place_is_in_its_tile_and_in_order, every_link_is_named_by_both_of_its_ends_and_no_other, links_are_as_long_and_wide_as_the_games,
        no_tile_is_fuller_than_the_games, there_are_people_at_the_start, the_paths_hang_together)]
    results.append((places_lie_on_pavements, places_lie_on_pavements(nodes, links, pavements.pavement_pieces(nav))))
    results.append((files_have_the_checksum_that_the_game_wants, files_have_the_checksum_that_the_game_wants(files)))
    for check, good in results:
        print("PASS" if good else "FAIL", check.__name__.replace("_", " "))
    raise SystemExit(0 if all(good for _, good in results) else 1)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
