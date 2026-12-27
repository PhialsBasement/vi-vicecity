"""Turns GTA IV's car paths into GTA VI's road nodes, one parsed metadata file for each tile of 512 m that has some.

usage: convert_roads.py NODES OUT                writes OUT/road_points.txt; convert_collision then finds the floor under each point
       convert_roads.py NODES OUT TEMPLATES CITY.tsv      writes OUT/roads
       NODES: a folder with nodes0.nod and on, from paths.img; TEMPLATES: from templates.sh; CITY.tsv: from iv_city, for where the traffic lights are

The game looks each tile up as nodesN (sub_14165D0B0), so ours need no patch. Every node says between which two key nodes its road runs, and how
far along it is: the key nodes are the junctions, the nodes next to them, the dead ends, and two of each ring. Lanes run on the right.

The game makes traffic only at the spots that a tile lists: one for a link, a little way along it, on its right half if it goes both ways.
It looks nodes up by their y and spots by their node, so both are in that order. Roads are cut in short links, as the game's are.

The game counts the cars on every road by its number in one list of all of Leonida's roads, and crashes on a number that is not in it. Each of ours
has the number of a road there with as many lanes and about the same length, whose own cars are never near when the player is in the city.
"""
import bisect
import collections
import glob
import math
import os
import re
import struct
import sys

import numpy as np

import build_map_pack as build
import map_signals
import road_junctions as junctions

TILE, GRID_WEST, GRID_SOUTH, GRID_ACROSS = 512, -15360, -20480, 60          # metres, metres, metres, tiles
IV_NODE, IV_LINK, IV_HEAD = 32, 8, 16                                       # bytes
IV_BOAT = 1 << 25                                                           # of a node's flags: 669 of them, all on water
IV_SIDE = 1 << 26                                                           # beach tracks, alleys, parking places: nobody drives there without a reason
IV_HEIGHT = 64                                                              # of a node's z: this many to a metre
IV_LANES = 7                                                                # bits 0 to 2 of a link: lanes there; 3 to 5: lanes back
NODE_TYPE, LINK_TYPE, NODES, LINKS = 0xA2A107F9, 0x7177E247, 0x2FEEA5D2, 0xD6353998
SPOT_TYPE, SPOTS, UNUSED_LIST = 0xBA3E78E9, 0x21FA92C9, 0xA1541E1F           # unused: what the stock tile has, not known what for
POSITION, FLAGS, ADDRESS, KEY_FROM, KEY_TO, SPEED = 0x0C928991, 0x4B621302, 0x65F1B6A3, 0x3374D50E, 0x2522B86A, 0x3B407343
EMPTY_TILE, CITY_TILE = 'roads_small.zmt', 'roads_city.zmt'                 # a small stock tile that ours start as, and one with much traffic
FIRST_LINK, LINK_COUNT, ALONG = 0x83B2F509, 0x12F96053, 0xF10ED01E
FROM, TO, WIDTH, LANES_BACK, LANES_THERE, LENGTH, FAR_ROAD = 0xA0227AD4, 0x888306FE, 0x028EA656, 0x5E323133, 0xD85153A7, 0x75B2CEA8, 0x312AAFD8
PLACE, DIRECTION, HEADING, STRETCH, SQUARE, ROAD = 0x7BC24743, 0xA0567985, 0x2C8AD8E7, 0x72C340E8, 0x956FA92C, 0x3B5436F4      # of a spot
LANES, DENSITY, SPOT_KIND = 0x33C5D3BD, 0x757A4B04, 0xBDA79497
NODE_DENSITY, STREET_NAME, CAMBER, FLAT = 0x3D3377EC, 0xD2CFA3BC, 0x3DC99871, 0      # camber: 1 to 14 leans as in a left bend, 15 to 28 as in a right one
STREET, SIDE = 0, 0x1000                                                    # flags of a node; none of the 121,000 of the game's with SIDE has traffic
BOTH_WAYS, ONE_WAY, WRONG_WAY, TO_SIDE = 1024, 0, 64, 64                    # flags of a link; to side: as those have that start or end on a side way
ROADS_FILE, ROAD_TYPE, ROAD_LENGTH, ROAD_LANES = 'roads_all.zmt', 0x527CE554, 0x1F84DA7C, 0x04AE95EC      # the list; metres; the mean of its links
LANE_WIDTH = 4.0                                                            # metres
MILE_AN_HOUR = 0.44704                                                      # metres a second
STREET_SPEED, WIDE_SPEED, SIDE_SPEED = 30, 40, 15                           # miles an hour; wide: of two lanes a way
STREET_DENSITY, WIDE_DENSITY = 9, 11                                        # of 0 to 15; the game's South Beach has 4 to 9, its city centre 8 to 12
LONGEST_LINK = 12.0                                                         # metres; most of the game's are 5 to 10
SIGNAL_REACH = 25.0                                                         # metres from a traffic light to the junctions that it is for
MOUTH = 10.0                                                                # metres from a junction to the next node, as at half of the game's: cars turn from there
SPOT_ALONG = 0.3                                                            # of the link's length: so are all 60,994 of the game's
MOST_IN_SQUARE = 100                                                        # spots; the game has room for 136 and does not check, its own have up to 103
SQUARE_SIDE, SQUARES_BEFORE = 128, 266                                      # metres; and how many squares there are west and south of 0, 0

Node = collections.namedtuple('Node', 'position links side')                # links: {the other node: (lanes there, lanes back)}; side: whether it is a side way


def read_paths(folder):
    """{(area, number): Node} of the roads, where they stand in this game"""
    raw, links, side = {}, {}, {}
    for path in sorted(glob.glob(os.path.join(folder, 'nodes*.nod'))):
        with open(path, 'rb') as f:
            data = f.read()
        area = int(re.search(r'(\d+)\.nod$', path)[1])
        count, cars, _, link_count = struct.unpack_from('<4I', data)
        if len(data) != IV_HEAD + IV_NODE * count + IV_LINK * link_count:
            raise ValueError('%s is not of the size that it says' % path)
        for i in range(cars):
            at = IV_HEAD + IV_NODE * i
            x, y, z = struct.unpack_from('<3h', data, at + 20)
            first, flags = struct.unpack_from('<H', data, at + 18)[0], struct.unpack_from('<I', data, at + 28)[0]
            if flags & IV_BOAT:
                continue
            raw[area, i] = tuple(v + s for v, s in zip((x / 8, y / 8, z / IV_HEIGHT), build.SEA_SPOT))
            side[area, i] = bool(flags & IV_SIDE)
            starts = IV_HEAD + IV_NODE * count
            links[area, i] = [struct.unpack_from('<HHBB', data, starts + IV_LINK * k) for k in range(first, first + (flags >> 16 & 15))]
    nodes = {a: Node(raw[a], {(l[0], l[1]): (l[3] & IV_LANES, l[3] >> 3 & IV_LANES) for l in links[a] if (l[0], l[1]) in raw}, side[a]) for a in raw}
    return {a: node for a, node in nodes.items() if node.links}


def cuts(length, from_junction, to_junction):
    """Where to cut a link, in parts of its length: first near a junction, where a turn begins, then the rest evenly"""
    start = MOUTH if from_junction and length > 2 * MOUTH else 0
    end = length - MOUTH if to_junction and length > start + 2 * MOUTH else length
    pieces = max(1, math.ceil((end - start) / LONGEST_LINK))
    places = [start + (end - start) * i / pieces for i in range(pieces + 1)]
    return [place / length for place in places if 0 < place < length]


def with_short_links(nodes):
    """The roads with nodes put in where two are far apart"""
    made = {a: Node(n.position, dict(n.links), n.side) for a, n in nodes.items()}
    for a, node in nodes.items():
        for b, (there, back) in node.links.items():
            shares = cuts(distance(nodes, a, b), len(node.links) > 2, len(nodes[b].links) > 2)
            if not shares or b < a:                                         # the other way of the same link does both
                continue
            pieces = len(shares) + 1
            line = [a, *((*a, *b, i) for i in range(1, pieces)), b]
            for i, new in enumerate(line[1:-1], 1):
                position = tuple(p + (q - p) * shares[i - 1] for p, q in zip(node.position, nodes[b].position))
                made[new] = Node(position, {line[i - 1]: (back, there), line[i + 1]: (there, back)}, node.side or nodes[b].side)
            del made[a].links[b], made[b].links[a]
            made[a].links[line[1]], made[b].links[line[-2]] = (there, back), (back, there)
    return made


def read_floors(nodes, path):
    """({node: height or None}, {junction: heights or None of its grid}) from convert_collision, for the points of write_points"""
    with open(path) as f:
        found = [None if line == '-\n' else float(line) for line in f]
    order, grids = sorted(nodes), junctions.grids(nodes)
    if len(found) != len(order) + sum(g.across * g.up for g in grids.values()):
        raise ValueError('%s is not for these roads' % path)
    surfaces, at = {}, len(order)
    for a, grid in grids.items():
        surfaces[a], at = found[at:at + grid.across * grid.up], at + grid.across * grid.up
    return dict(zip(order, found)), surfaces


def networks(neighbours):
    """[{node}] that hang together"""
    found, seen = [], set()
    for start in neighbours:
        if start in seen:
            continue
        network, waiting = {start}, [start]
        while waiting:
            new = [b for b in neighbours[waiting.pop()] if b not in network]
            network.update(new)
            waiting += new
        seen |= network
        found.append(network)
    return found


def without_traps(nodes):
    """Streets that lead nowhere but back, or are apart from all others, become side ways: cars that drive about would end there and stand"""
    side = {a: n.side for a, n in nodes.items()}

    def is_trap(a):
        streets = {b: lanes for b, lanes in nodes[a].links.items() if not side[b]}
        return len(streets) < 2 or not any(there for there, _ in streets.values())
    waiting = [a for a in nodes if not side[a]]
    while waiting:
        a = waiting.pop()
        if side[a] or not is_trap(a):
            continue
        side[a] = True
        waiting += nodes[a].links
    main_streets = max(networks({a: [b for b in n.links if not side[b]] for a, n in nodes.items() if not side[a]}), key=len)
    return {a: n._replace(side=a not in main_streets) for a, n in nodes.items()}


def with_signals(nodes, city_path):
    """The junctions with a traffic light near them"""
    with open(city_path) as f:
        rows = [line.split('\t') for line in f]
    signals = [tuple(float(v) + s for v, s in zip(row[5:7], build.SEA_SPOT)) for row in rows if row[2] in map_signals.SIGNALS]
    return {a for a, n in nodes.items() if junctions.is_full(n) and any(math.dist(n.position[:2], signal) < SIGNAL_REACH for signal in signals)}


def on_floor(nodes, floors):
    """The roads on the floors that convert_collision found, without GTA IV's own nodes that have none. A cut in a gap of the floor stays in line."""
    for a in nodes:
        if floors[a] is None and len(a) > 2 and None not in (floors[a[:2]], floors[a[2:4]]):
            floors[a] = nodes[a].position[2]
    kept = {a: Node((*n.position[:2], floors[a]), {b: lanes for b, lanes in n.links.items() if floors[b] is not None}, n.side) for a, n in nodes.items() if floors[a] is not None}
    return {a: n for a, n in kept.items() if n.links}


def tile_of(position):
    return (math.floor(position[1]) - GRID_SOUTH) // TILE * GRID_ACROSS + (math.floor(position[0]) - GRID_WEST) // TILE


def distance(nodes, a, b):
    return math.dist(nodes[a].position, nodes[b].position)


def way(nodes, keys, key, after):
    """The road from a key node by its neighbour `after` to the next key node, as its links: [(node, node)]"""
    links, before, here = [(key, after)], key, after
    while here not in keys:
        before, here = here, next(a for a in nodes[here].links if a != before)
        links.append((before, here))
    return links


def ends_of_roads(nodes):
    """Junctions, dead ends, and two nodes of each ring without either"""
    ends = {a for a, n in nodes.items() if len(n.links) != 2}
    seen = set(ends)
    for start in sorted(ends):
        for after in nodes[start].links:
            seen.update(b for _, b in way(nodes, ends, start, after))
    for node in sorted(nodes):
        if node in seen:
            continue
        seen.update(b for _, b in way(nodes, {node}, node, min(nodes[node].links)))
        ends |= {node, min(nodes[node].links)}
    return ends


def roads(nodes, ends):
    """({node: (key node, key node, metres from the first)} of those between key nodes, {key node: the one that its first link leads to})

    The key nodes are the ends of the roads and also every node next to a junction."""
    keys = ends | {b for a in ends if len(nodes[a].links) > 2 for b in nodes[a].links}
    between, other = {}, {}
    for key in sorted(keys):
        for after in sorted(nodes[key].links):
            links = way(nodes, keys, key, after)
            last, along = links[-1][1], 0
            other.setdefault(key, last)
            for a, b in links[:-1]:
                along += distance(nodes, a, b)
                between.setdefault(b, (key, last, along))
    return between, other


def stock_roads(path):
    """{lanes: [(length, number)]} of the game's list"""
    template = build.Template(path, ROAD_TYPE)
    block, size, by_lanes = template.writer().resource.blocks[template.record_block - 1], len(template.record), collections.defaultdict(list)
    for number in range(block['size'] // size):
        length, lanes = (struct.unpack_from('<f', template.content, block['pos'] + number * size + template.offsets[field])[0] for field in (ROAD_LENGTH, ROAD_LANES))
        by_lanes[round(lanes)].append((length, number))
    return {lanes: sorted(roads) for lanes, roads in by_lanes.items()}


def road_numbers(nodes, ends, stock):
    """{link: the number of a road of the game's that is like the one it is on}; none is given twice"""
    numbers = {}
    for links in (way(nodes, ends, end, after) for end in sorted(ends) for after in sorted(nodes[end].links)):
        lanes = [nodes[a].links[b][0] for a, b in links]
        if not any(lanes):                                                  # against the traffic: it has the road of the right way
            continue
        roads = stock[max(1, round(sum(lanes) / len(lanes)))]
        nearest = min(bisect.bisect(roads, (sum(distance(nodes, a, b) for a, b in links),)), len(roads) - 1)
        _, number = roads.pop(nearest)
        numbers.update({link: number for link in links})
    return {(a, b): numbers.get((a, b), numbers.get((b, a))) for a in nodes for b in nodes[a].links}


def usual_records(city):
    """{kind: (bytes, offsets)}: a node of a street, one of a side way, a link and a spot with what most of a stock city's have, for what ours do not set"""
    writer = city.writer()
    records = {}
    for kind, flags in ((NODE_TYPE, STREET), (NODE_TYPE, SIDE), (LINK_TYPE, None), (SPOT_TYPE, None)):
        block, shape = writer.resource.blocks[writer.block_of(kind) - 1], writer.resource.structs[kind]
        all_bytes = np.frombuffer(city.content, np.uint8, block['size'], block['pos']).reshape(-1, shape['size'])
        offsets = build.field_offsets(shape)
        if kind == NODE_TYPE:
            has_flags = (all_bytes[:, offsets[FLAGS]:offsets[FLAGS] + 8] == np.frombuffer(struct.pack('<q', flags), np.uint8)).all(axis=1)
            all_bytes = all_bytes[has_flags & ((all_bytes[:, offsets[NODE_DENSITY]] > 0) == (flags == STREET))]
        records[(kind, flags) if kind == NODE_TYPE else kind] = bytes(np.bincount(column, minlength=256).argmax() for column in all_bytes.T), offsets
    return records


def is_wide(node):
    return max((max(lanes) for lanes in node.links.values()), default=1) > 1


def speed_of(node):
    return (SIDE_SPEED if node.side else WIDE_SPEED if is_wide(node) else STREET_SPEED) * MILE_AN_HOUR


def density_of(node):
    return 0 if node.side else WIDE_DENSITY if is_wide(node) else STREET_DENSITY


def link_flags(from_node, to_node, there, back):
    flags = BOTH_WAYS if there and back else ONE_WAY if there else WRONG_WAY
    return flags | TO_SIDE if from_node.side or to_node.side else flags


def spot(record, nodes, a, b, address, road):
    """(square, spot) where the game may put a car that drives from a to b, or None"""
    node, (there, back) = nodes[a], nodes[a].links[b]
    length = distance(nodes, a, b)
    if not there or node.side or nodes[b].side or len(node.links) != 2 or len(nodes[b].links) == 1 or not length:      # none starts on a junction, or touches a side way or a dead end
        return None
    if address[a][0] != address[b][0]:                                      # the game reads both nodes, and crashes if one's tile is not loaded
        return None
    direction = [(q - p) / length for p, q in zip(node.position, nodes[b].position)]
    flat = math.hypot(*direction[:2])
    if not flat:
        return None
    right = LANE_WIDTH / 2 / flat if back else 0
    x, y, z = (p + d * SPOT_ALONG * length for p, d in zip(node.position, direction))
    x, y = x + direction[1] * right, y - direction[0] * right
    if tile_of((x, y)) != address[a][0]:
        return None
    record.put(FROM, '2H', *address[a]), record.put(TO, '2H', *address[b]), record.put(PLACE, '3f', x, y, z), record.put(DIRECTION, '3f', *direction)
    record.put(HEADING, 'f', math.atan2(-direction[0], direction[1])), record.put(STRETCH, 'f', length)
    square_x, square_y = (int(v / SQUARE_SIDE + SQUARES_BEFORE) for v in (x, y))
    square = square_x << 17 | square_y << 1 | 1
    record.put(SQUARE, 'I', square), record.put(ROAD, 'H', road)
    record.put(LANES, 'B', there), record.put(DENSITY, 'B', density_of(node))
    return square, bytes(record.bytes)


def put_block(writer, kind, data):
    """A reference to the data, which takes the place of the stock tile's block"""
    writer.clear(writer.block_of(kind))
    return writer.add(writer.block_of(kind), data)


def put_heights(writer, data):
    """The list of all junctions' heights; it has its counts in 32 bits, unlike the others"""
    root = writer.resource.root_block()
    at = root['pos'] + build.field_offsets(writer.resource.structs[root['type']])[junctions.HEIGHTS]
    reference = put_block(writer, junctions.HEIGHT_TYPE, data) if data else 0
    struct.pack_into('<QII', writer.content, at, reference, len(data), len(data))


def thinned(spots):
    """[(square, spot)] without some of those in squares that have too many, evenly"""
    count, seen, kept = collections.Counter(square for square, _ in spots), collections.Counter(), []
    for square, made in spots:
        i, seen[square] = seen[square], seen[square] + 1
        most = min(count[square], MOST_IN_SQUARE)
        if i * most // count[square] < (i + 1) * most // count[square]:
            kept.append(made)
    return kept


def in_tiles(nodes):
    """({tile's number: its nodes in order}, {node: (tile, number in it)})"""
    tiles = collections.defaultdict(list)
    for a in sorted(nodes, key=lambda a: (nodes[a].position[1], a)):
        tiles[tile_of(nodes[a].position)].append(a)
    return tiles, {a: (tile, i) for tile, members in tiles.items() for i, a in enumerate(members)}


def tile_files(nodes, grids, surfaces, signalled, template, city, stock):
    """{tile's number: content}"""
    tiles, address = in_tiles(nodes)
    ends = ends_of_roads(nodes)
    between, other = roads(nodes, ends)
    numbers = road_numbers(nodes, ends, stock)
    records = usual_records(city)
    in_roundabout, entries = junctions.roundabouts(nodes, signalled)
    managed, files = signalled | in_roundabout, {}
    for tile, members in tiles.items():
        node_bytes, link_bytes, link_count, spots = b'', b'', 0, []
        junction_bytes, height_bytes = b'', b''
        for a in members:
            node = nodes[a]
            key_from, key_to, along = between.get(a) or (a, other[a], 0)
            r = build.Record(*records[NODE_TYPE, SIDE if node.side else STREET])
            flags = (SIDE if node.side else STREET) | junctions.flags_of(node, a in other, a in managed, a in entries)
            if a in grids and junctions.is_full(node):
                heights = [node.position[2] if h is None else h for h in surfaces[a]]
                record, stored = junctions.record(address[a], grids[a], heights, len(height_bytes))
                junction_bytes, height_bytes = junction_bytes + record, height_bytes + stored
            r.put(POSITION, '3f', *node.position), r.put(FLAGS, 'Q', flags), r.put(ADDRESS, '2H', *address[a])
            r.put(KEY_FROM, '2H', *address[key_from]), r.put(KEY_TO, '2H', *address[key_to]), r.put(ALONG, 'H', min(round(along), 0xFFFF))
            r.put(SPEED, 'e', speed_of(node)), r.put(NODE_DENSITY, 'B', density_of(node)), r.put(STREET_NAME, 'I', 0)
            r.put(FIRST_LINK, 'H', link_count), r.put(LINK_COUNT, 'B', len(node.links))
            node_bytes += bytes(r.bytes)
            for b, (there, back) in sorted(node.links.items()):
                r = build.Record(*records[LINK_TYPE])
                r.put(FROM, '2H', *address[a]), r.put(TO, '2H', *address[b]), r.put(WIDTH, 'f', LANE_WIDTH)
                r.put(FLAGS, 'I', link_flags(node, nodes[b], there, back))
                r.put(LANES_THERE, 'B', there), r.put(LANES_BACK, 'B', back), r.put(LENGTH, 'B', min(round(distance(nodes, a, b)), 0xFF)), r.put(FAR_ROAD, 'H', numbers[a, b])
                r.put(CAMBER, 'B', FLAT)
                made = spot(build.Record(*records[SPOT_TYPE]), nodes, a, b, address, numbers[a, b])
                if made:
                    spots.append(made)
                link_bytes += bytes(r.bytes)
                link_count += 1
        spots = thinned(spots)
        writer = template.writer()
        lists = {field: (0, 0) for field in (UNUSED_LIST, SPOTS, junctions.JUNCTIONS)}
        for field, kind, data, count in ((NODES, NODE_TYPE, node_bytes, len(members)), (LINKS, LINK_TYPE, link_bytes, link_count), (SPOTS, SPOT_TYPE, b''.join(spots), len(spots)),
                                         (junctions.JUNCTIONS, junctions.JUNCTION_TYPE, junction_bytes, len(junction_bytes) // struct.calcsize(junctions.RECORD))):
            if data:                                                        # an empty block would start past the file's end
                lists[field] = put_block(writer, kind, data), count
        put_heights(writer, height_bytes)
        files[tile] = build.with_pieces(writer.finish({'0x%X' % field: value for field, value in lists.items()}))
    return files


def write_points(folder, out):
    nodes = with_short_links(read_paths(folder))
    with open(os.path.join(out, 'road_points.txt'), 'w') as f:
        f.writelines('%.3f %.3f %.3f\n' % nodes[a].position for a in sorted(nodes))
        for a, grid in junctions.grids(nodes).items():
            f.writelines('%.3f %.3f %.3f\n' % (x, y, nodes[a].position[2]) for x, y in junctions.points(grid))
    print('%d points of roads, %d of them on side ways' % (len(nodes), sum(n.side for n in nodes.values())))


def city_roads(folder, out):
    """({node: Node} of the roads as the game gets them, the grids of the junctions, their heights)"""
    whole = with_short_links(read_paths(folder))
    floors, surfaces = read_floors(whole, os.path.join(out, 'road_floors.txt'))
    return without_traps(on_floor(whole, floors)), junctions.grids(whole), surfaces


def main(folder, out, templates, city_path):
    nodes, grids, surfaces = city_roads(folder, out)
    files = tile_files(nodes, grids, surfaces, with_signals(nodes, city_path), *(build.Template(os.path.join(templates, name), NODE_TYPE) for name in (EMPTY_TILE, CITY_TILE)), stock_roads(os.path.join(templates, ROADS_FILE)))
    os.makedirs(os.path.join(out, 'roads'), exist_ok=True)
    for old in glob.glob(os.path.join(out, 'roads', '*.zmt')):
        os.remove(old)
    for tile, content in files.items():
        with open(os.path.join(out, 'roads', 'nodes%d.zmt' % tile), 'wb') as f:
            f.write(content)
    length = sum(distance(nodes, a, b) for a, n in nodes.items() for b in n.links) / 2000
    print('%d nodes in %d tiles, %d to %d; %.0f km of road' % (len(nodes), len(files), min(files), max(files), length))


if __name__ == '__main__':
    if len(sys.argv) not in (3, 5):
        raise SystemExit(__doc__)
    (write_points if len(sys.argv) == 3 else main)(*sys.argv[1:])
