"""Tests the plan of the traffic lights against the roads as the game will find them. usage: test_junctions.py OUT CITY.tsv PACK      OUT: from convert_roads and plan_junctions"""
import collections
import glob
import json
import math
import os
import sys

import plan_junctions
import rpf9_fs
import test_roads

MOST_LANES_IN = 16                                   # the game has room for these in a junction (sub_14032D300)
MANAGED, MANAGED_MASK = 0x110, 0x80000110            # flags of a node: a junction that the game brings to life
GIVE_WAY = 1 << 29                                   # flag of a node: cars from there let others go first at the junction ahead
ROUNDABOUT = 381.0, 14163.0                          # near the Apache for 100%: the only one without traffic lights
ROUNDABOUT_REACH, ITS_JUNCTIONS, ITS_ENTRIES = 25.0, 4, 3      # metres from its middle; the four corners of its island; from the west, north and east
SAME_ROAD = math.radians(30)                         # two ways in that face each other closer than this are one road
LINK_COUNT, LINK_TO, LANES_THERE = '0x12f96053', '0x888306fe', '0xd85153a7'
check = test_roads.check


def roads_of(out):
    """({(tile, number): node}, {(from, to): lanes}) from the files"""
    with open(rpf9_fs.PSO_NAMES) as f:
        names = json.load(f)
    nodes, lanes = {}, {}
    for path in glob.glob(os.path.join(out, 'roads', 'nodes*.zmt')):
        with open(path, 'rb') as f:
            data = f.read()
        tile = rpf9_fs.decode_json(data, names, len(data))
        for node in tile[test_roads.NODES]:
            here = test_roads.address(node[test_roads.ADDRESS])
            nodes[here] = node
            first = node['0x83b2f509']
            for link in tile[test_roads.LINKS][first:first + node[LINK_COUNT]]:
                lanes[here, test_roads.address(link[LINK_TO])] = link[LANES_THERE]
    return nodes, lanes


def lanes_are_real(junction, lanes):
    here, count = tuple(junction['node']), collections.Counter(tuple(lane['node']) for lane in junction['lanes'])
    into = {a: number for (a, b), number in lanes.items() if b == here and number}
    exits = [(tuple(exit['node']), exit['lane']) for lane in junction['lanes'] for exit in lane['exits']]
    return count == into and all(to_lane < lanes[here, b] for b, to_lane in exits)


def only_one_road_is_green(junction, nodes):
    x, y, _ = nodes[tuple(junction['node'])]['0xc928991']
    directions = {}
    for lane in junction['lanes']:
        a, b, _ = nodes[tuple(lane['node'])]['0xc928991']
        directions[tuple(lane['node'])] = math.atan2(y - b, x - a), lane['green']
    ways = list(directions.values())
    return all(abs(math.sin(d - e)) < math.sin(2 * SAME_ROAD) for i, (d, green) in enumerate(ways) for e, other in ways[:i] if green & other)


def main(out, city_path, name):
    with open(os.path.join(out, 'junctions.json')) as f:
        junctions = json.load(f)['junctions']
    nodes, lanes = roads_of(out)
    signals = plan_junctions.read_signals(out, city_path, name)
    named = collections.Counter(tuple(head) for junction in junctions for phase in junction['phases'] for head in phase['signals'])
    flags = {a: node['0x4b621302'] for a, node in nodes.items()}
    planned, managed = {tuple(j['node']) for j in junctions}, {a for a, flag in flags.items() if flag & MANAGED_MASK == MANAGED}
    around = {a for a, node in nodes.items() if math.dist(node['0xc928991'][:2], ROUNDABOUT) < ROUNDABOUT_REACH}
    entries = {a for a, flag in flags.items() if flag & GIVE_WAY}
    degree = collections.Counter(a for a, _ in lanes)
    corners = {b for a, b in lanes if a in entries and lanes[a, b]}
    crossed = sum(not only_one_road_is_green(junction, nodes) for junction in junctions)
    good = [
        check('the game brings all %d junctions with traffic lights to life, and else only those of the roundabout' % len(junctions), planned < managed and managed - planned <= around),
        check('all %d roads into the roundabout give way, and no others' % ITS_ENTRIES, len(entries) == ITS_ENTRIES and entries <= around),
        check('cars in the roundabout do not give way', len(around & {a for a in nodes if degree[a] > 2}) == ITS_JUNCTIONS and corners <= around - entries),
        check('every lane that leads in is there, and leads to lanes that exist', all(lanes_are_real(j, lanes) for j in junctions)),
        check('every lane has green in one phase', all(bin(lane['green']).count('1') == 1 for j in junctions for lane in j['lanes'])),
        check('two crossing roads never have green together', not crossed),
        check('each head of all %d traffic lights is named once' % len(signals), named == {(s.id, head): 1 for s in signals for head in range(len(s.headings))}),
        check('all junctions change together', len({tuple(p['seconds'] for p in j['phases']) for j in junctions}) == 1),
        check('no junction has more than %d lanes' % MOST_LANES_IN, max(len(j['lanes']) for j in junctions) <= MOST_LANES_IN),
    ]
    raise SystemExit(0 if all(good) else 1)


if __name__ == '__main__':
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
