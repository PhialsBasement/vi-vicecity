"""Plans the city's part of the game's graph of all junctions, for the loader mod. The police, and every other driver with a goal, find their way in it.

usage: plan_graph.py OUT PACK      reads OUT/roads, from convert_roads; writes OUT/graph.json, for the loader mod's folder

The graph has every node with the flag KEY, as its tile has it but without the flag, and for each of its links one to the next such node: as long as
all links between them, else like the first of them. A link also says which of the far node's links a car may go on by. All this was compared with
the game's own 63,806 nodes and 145,510 links; only the exits have more left out there, by hand.
"""
import glob
import json
import os
import re
import struct
import sys

import build_map_pack as build
import convert_roads as roads
import road_junctions as junctions
from pres_decode import ParsedResource

ALL_EXITS = 0xFFFF                                   # a bit for each link of the far node


class Tile:
    """The raw nodes and links of a file of road nodes"""

    def __init__(self, path):
        with open(path, 'rb') as f:
            self.content = f.read()
        self.resource = ParsedResource(self.content, system_size=len(self.content))
        self.nodes, self.links = self.records(roads.NODES, roads.NODE_TYPE), self.records(roads.LINKS, roads.LINK_TYPE)

    def records(self, field, kind):
        root = self.resource.root_block()
        at = root['pos'] + build.field_offsets(self.resource.structs[root['type']])[field]
        reference, count = struct.unpack_from('<QH', self.content, at)
        start = self.resource.blocks[(reference & 0xFFFFF) - 1]['pos'] + (reference >> 20)
        size, offsets = self.resource.structs[kind]['size'], build.field_offsets(self.resource.structs[kind])
        return [build.Record(self.content[start + i * size:start + (i + 1) * size], offsets) for i in range(count)]


def read_roads(folder):
    """({address: node}, {address: its links}) of all tiles"""
    nodes, links = {}, {}
    for path in glob.glob(os.path.join(folder, 'nodes*.zmt')):
        number, tile = int(re.search(r'(\d+)\.zmt$', path)[1]), Tile(path)
        for i, node in enumerate(tile.nodes):
            first, count = node.get(roads.FIRST_LINK, 'H')[0], node.get(roads.LINK_COUNT, 'B')[0]
            nodes[number, i], links[number, i] = node, tile.links[first:first + count]
    return nodes, links


def target(link):
    return link.get(roads.TO, '2H')


def way_to_key(links, keys, start, link):
    """(the next key node, metres to it) by one of a key node's links"""
    before, here, length = start, target(link), link.get(roads.LENGTH, 'B')[0]
    while here not in keys:
        onward = next(l for l in links[here] if target(l) != before)
        before, here, length = here, target(onward), length + onward.get(roads.LENGTH, 'B')[0]
    return here, length


def exits_at(ways, lanes, start, end, is_way):
    """The mask of the links by which a car from one key node may leave the next. On a road that only goes on, all are set"""
    if len(ways[end]) < 3:
        return ALL_EXITS
    closed = [i for i, (after, there) in enumerate(zip(ways[end], lanes[end])) if not is_way or after == start or not there]
    return ALL_EXITS & ~sum(1 << i for i in closed)


def plan(nodes, links):
    """[{'record': the node, 'links': [[index of the next node, metres, lanes back, lanes there, rank, exits, flags, road]]}]"""
    keys = sorted(a for a, node in nodes.items() if node.get(roads.FLAGS, 'Q')[0] & junctions.KEY)
    index = {a: i for i, a in enumerate(keys)}
    found = {a: [way_to_key(links, index, a, link) for link in links[a]] for a in keys}
    ways, lanes = {a: [to for to, _ in found[a]] for a in keys}, {a: [link.get(roads.LANES_THERE, 'B')[0] for link in links[a]] for a in keys}
    made = []
    for a in keys:
        ranked = sorted(links[a], key=target, reverse=True)
        made.append({'record': bytes(nodes[a].bytes).hex(), 'links': [
            [index[to], length, link.get(roads.LANES_BACK, 'B')[0], there, ranked.index(link), exits_at(ways, lanes, a, to, there > 0), link.get(roads.FLAGS, 'I')[0], link.get(roads.FAR_ROAD, 'H')[0]]
            for link, (to, length), there in zip(links[a], found[a], lanes[a])]})
    return made


def main(out, name):
    graph = plan(*read_roads(os.path.join(out, 'roads')))
    with open(os.path.join(out, 'graph.json'), 'w') as f:
        json.dump({'pack': name, 'nodes': graph}, f)
    print('%d junctions and other key nodes, %d links between them' % (len(graph), sum(len(node['links']) for node in graph)))


if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
