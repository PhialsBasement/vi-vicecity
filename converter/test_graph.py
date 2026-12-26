"""Tests the city's part of the graph of junctions. usage: test_graph.py OUT      OUT: from convert_roads and plan_graph"""
import collections
import json
import math
import os
import struct
import sys

import plan_graph
import road_junctions as junctions

ROOM = 65000 - 63808                                 # nodes: 65000 is the game's "none", 63808 are its own
RECORD, POSITION, FLAGS, ADDRESS = 52, '<3f', 12, 20
SIDE_WAY = 0x1000                                    # flag of a node
TO, LENGTH, BACK, THERE, RANK, EXITS = range(6)
SAME_LENGTH = 0.15                                   # of the straight line, that a way may be shorter: links have whole metres


def check(what, good):
    print('PASS' if good else 'FAIL', what)
    return good


def reached(nodes, start, forward):
    onward = collections.defaultdict(list)
    for i, node in enumerate(nodes):
        for link in node['links']:
            if link[THERE]:
                onward[i if forward else link[TO]].append(link[TO] if forward else i)
    seen, waiting = {start}, [start]
    while waiting:
        new = [b for b in onward[waiting.pop()] if b not in seen]
        seen.update(new)
        waiting += new
    return seen


def main(out):
    with open(os.path.join(out, 'graph.json')) as f:
        nodes = json.load(f)['nodes']
    tiles, _ = plan_graph.read_roads(os.path.join(out, 'roads'))
    records = [bytes.fromhex(node['record']) for node in nodes]
    places = [struct.unpack_from(POSITION, record) for record in records]
    flags = [struct.unpack_from('<Q', record, FLAGS)[0] for record in records]
    links = [(i, link) for i, node in enumerate(nodes) for link in node['links']]
    busiest = max(range(len(nodes)), key=lambda i: len(nodes[i]['links']))
    both = reached(nodes, busiest, True) & reached(nodes, busiest, False)
    streets = {i for i, f in enumerate(flags) if not f & SIDE_WAY}
    returns = all(any(back[TO] == i and back[THERE] == link[BACK] for back in nodes[link[TO]]['links']) for i, link in links)
    good = [
        check('%d nodes: every key node of the tiles; the game has room for %d' % (len(nodes), ROOM),
              len(nodes) == sum(node.get(plan_graph.roads.FLAGS, 'Q')[0] & junctions.KEY > 0 for node in tiles.values()) <= ROOM),
        check('all have the flag and their own address once', all(f & junctions.KEY for f in flags) and all(len(r) == RECORD for r in records) and len({r[ADDRESS:ADDRESS + 4] for r in records}) == len(nodes)),
        check('every link leads to a node of the city, which has one back with the same lanes', returns),
        check('no way is shorter than the straight line', all(link[LENGTH] >= math.dist(places[i], places[link[TO]]) * (1 - SAME_LENGTH) - 1 for i, link in links)),
        check('no car is sent back the way it came at a junction', all(len(nodes[link[TO]]['links']) < 3 or not any(link[EXITS] >> k & 1 and back[TO] == i for k, back in enumerate(nodes[link[TO]]['links'])) for i, link in links)),
        check('the links of a node are ranked', all(sorted(link[RANK] for link in node['links']) == list(range(len(node['links']))) for node in nodes)),
        check('from each of the %d nodes on streets one can drive to all the others: only tracks, alleys and lots are apart' % len(streets), streets <= both),
    ]
    raise SystemExit(0 if all(good) else 1)


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
