"""Tests the road nodes as the game will find them. usage: test_roads.py OUT TEMPLATES      OUT: from convert_roads; TEMPLATES: from templates.sh"""
import collections
import glob
import json
import math
import os
import re
import struct
import sys

import build_map_pack as build
import road_junctions as junctions
import rpf9_fs
from pres_decode import ParsedResource
from convert_roads import ROADS_FILE, SIDE, stock_roads, tile_of

NODES, LINKS, ADDRESS = '0x2feea5d2', '0xd6353998', '0x65f1b6a3'
START = 655.0 + build.SEA_SPOT[0], -872.0 + build.SEA_SPOT[1]          # Ocean Drive, where the story starts
NEAR = 10.0                                                          # metres


SPOTS = '0x21fa92c9'
SAME_SURFACE = 0.25                                                  # metres: at 9 of 10 of the game's junctions the record is within 0.03; ours slope more
ROOM_IN_SQUARE = 136                                                 # spots: the game writes past the end if there are more (sub_144E53170)
BLOCK_SIDES, ROOM_FOR_BLOCKS = (32, 32, 16), 32                       # metres; the blocks with spots in one square, which it does not check either
BLOCKS_FROM = 34048, 34048, 1700                                      # metres west and south of 0, 0, and below it
SAME_HEIGHT, MOST_GAPS = 0.01, 60                                     # metres; and nodes that stand in a gap of the floor
MOST_BETWEEN_SPOTS = 60.0                                            # metres, from the start to the nearest


def address(value):
    return value['0x9e70e58e'], value['0x3dbcf2f4']


def records_of(data):
    """[(node's address, height that the record has at a place)] of the junctions in a tile"""
    resource = ParsedResource(data, system_size=len(data))
    root = resource.root_block()
    at = {field: root['pos'] + offset for field, offset in build.field_offsets(resource.structs[root['type']]).items()}
    reference, count, _ = struct.unpack_from('<QHH', data, at[junctions.JUNCTIONS])
    heights_reference, heights_count, _ = struct.unpack_from('<QII', data, at[junctions.HEIGHTS])

    def follow(value):
        return resource.blocks[(value & 0xFFFFF) - 1]['pos'] + (value >> 20)
    records, used = [], 0
    for i in range(count):
        tile, node, high, _, west, south, low, first, across, up = struct.unpack_from(junctions.RECORD, data, follow(reference) + i * struct.calcsize(junctions.RECORD))
        used += across * up
        cells = data[follow(heights_reference) + first:][:across * up]

        def height(x, y, cells=cells, across=across, high=high, low=low, west=west, south=south):
            u, v = (x - west / junctions.PLACE_STEPS) / junctions.CELL, (y - south / junctions.PLACE_STEPS) / junctions.CELL
            k, j, u, v = int(u), int(v), u % 1, v % 1
            rows = [cells[(j + n) * across + k] * (1 - u) + cells[(j + n) * across + k + 1] * u for n in (0, 1)]
            return (low + (high - low) * (rows[0] * (1 - v) + rows[1] * v) / junctions.MOST_HEIGHT) / junctions.HEIGHT_STEPS
        records.append(((tile, node), height))
    if used != heights_count:
        raise ValueError('the records and the heights of a tile do not match')
    return records


def check(what, good):
    print('PASS' if good else 'FAIL', what)
    return good


def main(out, templates):
    with open(rpf9_fs.PSO_NAMES) as f:
        names = json.load(f)
    nodes, links, spots, road_of, flags_of, records, cambers = {}, {}, [], {}, {}, {}, set()
    in_place = in_order = by_y = by_node = in_file = True
    for path in glob.glob(os.path.join(out, 'roads', 'nodes*.zmt')):
        number = int(re.search(r'(\d+)\.zmt$', path)[1])
        with open(path, 'rb') as f:
            data = f.read()
        in_file &= all(0 < block['size'] <= len(data) - block['pos'] for block in ParsedResource(data, system_size=len(data)).blocks)
        tile = rpf9_fs.decode_json(data, names, len(data))
        heights = [node['0xc928991'][1] for node in tile[NODES]]
        by_y &= heights == sorted(heights)
        numbers = [s['0xa0227ad4']['0x3dbcf2f4'] for s in tile[SPOTS]]
        by_node &= numbers == sorted(numbers) and all(tile_of(s['0x7bc24743']) == number for s in tile[SPOTS])
        spots += tile[SPOTS]
        records.update(records_of(data))
        cambers |= {link['0x3dc99871'] for link in tile[LINKS]}
        for i, node in enumerate(tile[NODES]):
            in_place &= address(node[ADDRESS]) == (number, i) and tile_of(node['0xc928991']) == number
            nodes[number, i] = node
            first = node['0x83b2f509']
            for link in tile[LINKS][first:first + node['0x12f96053']]:
                in_order &= address(link['0xa0227ad4']) == (number, i)
                flags_of[(number, i), address(link['0x888306fe'])] = link['0x4b621302']
                road_of[(number, i), address(link['0x888306fe'])] = link['0x312aafd8']
                links[(number, i), address(link['0x888306fe'])] = link['0xd85153a7'], link['0x5e323133']
    keys = [(address(n['0x3374d50e']), address(n['0x2522b86a'])) for n in nodes.values()]
    nearest = min(math.dist(START, n['0xc928991'][:2]) for n in nodes.values())
    fullest = max(collections.Counter(s['0x956fa92c'] for s in spots).values())
    blocks = {(s['0x956fa92c'], *(math.floor((v + before) / side) for v, before, side in zip(s['0x7bc24743'], BLOCKS_FROM, BLOCK_SIDES))) for s in spots}
    most_blocks = max(collections.Counter(square for square, *_ in blocks).values())
    nearest_spot = min(math.dist(START, s['0x7bc24743'][:2]) for s in spots)
    side = {a for a, n in nodes.items() if n['0x4b621302'] & SIDE}
    floors = {}
    with open(os.path.join(out, 'road_points.txt')) as points, open(os.path.join(out, 'road_floors.txt')) as found:
        for point, floor in zip(points, found, strict=True):
            x, y, _ = map(float, point.split())
            if floor != '-\n':
                floors.setdefault((round(x), round(y)), []).append(float(floor))
    heights = [min((abs(floor - n['0xc928991'][2]) for floor in floors.get(tuple(round(v) for v in n['0xc928991'][:2]), ())), default=None) for n in nodes.values()]
    streets = collections.defaultdict(set)
    for a, b in links:
        if not {a, b} & side:
            streets[a].add(b)
    known = {number for roads in stock_roads(os.path.join(templates, ROADS_FILE)).values() for _, number in roads}
    ends = collections.defaultdict(set)
    for (a, b), road in road_of.items():
        if links[a, b][0]:
            ends[road].add((address(nodes[a]['0x3374d50e']), address(nodes[a]['0x2522b86a'])) if address(nodes[a]['0x3374d50e']) != a else None)
    keys_themselves = {a for a, n in nodes.items() if address(n['0x3374d50e']) == a}
    full = {a for a, n in nodes.items() if n['0x4b621302'] & junctions.FULL}
    managed = {a for a in full if not nodes[a]['0x4b621302'] & junctions.UNMANAGED}
    off = [abs(height(*nodes[a]['0xc928991'][:2]) - nodes[a]['0xc928991'][2]) for a, height in records.items()]
    results = [
        check('every key node has the flag of one, and no other node: %d' % len(keys_themselves), keys_themselves == {a for a, n in nodes.items() if n['0x4b621302'] & junctions.KEY}),
        check('%d junctions have a record, and those are the ones with its flag' % len(records), set(records) == full),
        check('a record has the height of its junction: %.2f m off in the middle, %.2f at most' % (sorted(off)[len(off) // 2], max(off)), max(off) < SAME_SURFACE),
        check('the game brings %d of them to life, for lights or right of way, and leaves the rest' % len(managed), 0 < len(managed) < len(full)),
        check('no road leans', cambers == {0}),
        check('from every street a street leads on', all(len(streets[a]) > 1 for a in nodes if a not in side)),
        check('every link has the number of a road that is in the game\'s list: %d of its %d are used' % (len(set(road_of.values())), len(known)), set(road_of.values()) <= known),
        check('no two roads of ours share a number', all(len(pairs - {None}) <= 1 for pairs in ends.values())),
        check('every spot has the number of its link', all(s['0x3b5436f4'] == road_of[address(s['0xa0227ad4']), address(s['0x888306fe'])] for s in spots)),
        check('every block of every file is in it, and none is empty: the game stops itself at one that is not (0x144DA6315)', in_file),
        check('in every tile the nodes are in the order of their y, by which the game finds them', by_y),
        check('%d spots for traffic: each in its tile, in the order of their nodes' % len(spots), by_node),
        check('no square of 128 m has more spots than the game has room for: %d at most' % fullest, fullest <= ROOM_IN_SQUARE),
        check('nor more blocks of 32 by 32 by 16 m with spots: %d at most' % most_blocks, most_blocks <= ROOM_FOR_BLOCKS),
        check('both nodes of every spot are in its own tile', all(s['0xa0227ad4']['0x9e70e58e'] == s['0x888306fe']['0x9e70e58e'] for s in spots)),
        check('every spot is on a link, with as many lanes', all(links.get((address(s['0xa0227ad4']), address(s['0x888306fe'])), (0, 0))[0] == s['0x33c5d3bd'] > 0 for s in spots)),
        check('a spot is near the start: %.0f m away' % nearest_spot, nearest_spot < MOST_BETWEEN_SPOTS),
        check('%d nodes are on side ways, and no spot is' % len(side), side and not any(address(s[end]) in side for s in spots for end in ('0xa0227ad4', '0x888306fe'))),
        check('links to side ways have the flag that keeps cars without a reason out', all((flags_of[a, b] & 0x40 > 0) == (a in side or b in side) for a, b in links if links[a, b][0])),
        check('every node of a street is on a floor: %.2f m off at most, but for %d in gaps' % (max(off for off in heights if off is not None), heights.count(None)), heights.count(None) < MOST_GAPS and all(off is None or off < SAME_HEIGHT for off in heights)),
        check('%d nodes: each is in the tile that its place gives, under its own address' % len(nodes), in_place),
        check('%d links: each node has its own' % len(links), in_order),
        check('every link leads to a node, and back with its lanes the other way round', all(b in nodes and links.get((b, a)) == lanes[::-1] for (a, b), lanes in links.items())),
        check('every link has a lane', all(max(lanes) > 0 for lanes in links.values())),
        check('every road runs between two key nodes, never the same one', all(a in nodes and b in nodes and a != b and address(nodes[a]['0x3374d50e']) == a and address(nodes[b]['0x3374d50e']) == b for a, b in keys)),
        check('junctions and the nodes next to them are key nodes', all(address(nodes[c]['0x3374d50e']) == c for (a, b) in links if nodes[a]['0x12f96053'] > 2 for c in (a, b))),
        check('no spot starts or ends at a dead end', all(nodes[address(s[end])]['0x12f96053'] > 1 for s in spots for end in ('0xa0227ad4', '0x888306fe'))),
        check('a road passes the start: the nearest node is %.1f m away' % nearest, nearest < NEAR)]
    return 0 if all(results) else 1


if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    raise SystemExit(main(*sys.argv[1:]))
