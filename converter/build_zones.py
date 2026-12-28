"""Makes the zone that fills the city's streets, its police district, and what leads the game to them: a manifest names a layer, and the layer
names files of shapes.

usage: build_zones.py OUT NAME TEMPLATES SCRIPTS KEY NATIVES
       writes layermanifest.zmt, streets.zmt (the layer), zones.zmt, walkers.zmt, police.zmt, respawns.zmt and homes.zmt (the shapes) in OUT/zones/NAME;
       TEMPLATES: from templates.sh; the last three as for build_story.py: where he can save is in the original's scripts

A place in no zone gets no traffic and no pedestrians. The zone is a stock one, over the game's own South Beach, stretched over the city:
its schedule says who walks and drives at which hour, and its other parts how many. The game finds each file by the hash of its folder
and name, such as 'NAME/streets'.

Who walks is up to a second kind of zone: its part 0x260DF5AD names sets of people for grids of squares of 32 m, and a square in no such zone
makes nobody walk on its pavements (sub_1400BCDF0). Ours is the one over the streets of the game's South Beach. Its set, 0xE659E371, is in the
game's own file `levels/americas/ai/desiredpedinfohumans_SB`, which is always loaded.

Where the player comes back after a death or an arrest is up to a third kind: its part 0x0D8B3FD0 lists spots of 224 bytes (0x6A820979), with the
purposes that each serves as bits, the scene in which the player wakes up, and a camera. Ours are the pavements before the city's hospitals and police
stations. They serve purpose 0, which the first of the game's providers asks for and no spot of the game's has; `game/respawn.scr` names the zone to it.
`homes` is the same for loading a save: the beds and doors where he can save, for `game/loading.scr`.

A place in no police district belongs to a force without cars or officers, so nobody comes (sub_141706860 has it as the default). Ours is the
district of the game's Vice Beach, whose force has the most kinds of them. The names of places that its radio calls out are left out: they are Leonida's.
 The manifest has the layer loaded at the start, and the layer has its shapes stay loaded everywhere.
"""
import math
import os
import struct
import sys

import build_map_pack as build
from psolib.pso_decode import Pso
from psolib.pso_write import _psin_parts, _rebuild_psin, fix_checksum
import iv_script
import save_places
from rpf9_rename import joaat

ZONES_FILE, WALKERS_FILE, DISTRICTS_FILE, SPOTS_FILE, LAYER_FILE, MANIFEST_FILE = 'zones.zmt', 'walkers.zmt', 'districts.zmt', 'spots.zmt', 'layer.zmt', 'manifest.zmt'
SOUTH_BEACH, SOUTH_BEACHS_WALKERS, VICE_BEACH, SPOTS_ZONE = 0x1800D0E1, 0x6DE3B1FA, 0x19D1F577, 0xEAEF5E94                     # the stock zones' names
ZONE_PARTS, POLICE_TYPE, STATIONS, PLACE_KINDS, PLACES_TYPE, PLACES = 0x183B01C0, 0x9F84D0AE, 0xE99B1F4F, 0xD21FE4F4, 0x5DFC4EA0, 0xCE559722
POLICE_STATION = 815.0, 40.0, 5.0                                    # the one of Washington Beach, in GTA IV's metres
SPOTS_TYPE, SPOTS, SPOT_TYPE, PURPOSES, PLACE, HEADING, PARTNERS, CAMERA = 0x0D8B3FD0, 0xC87176C1, 0x6A820979, 0x4, 0x30, 0x40, 0x60, 0xB0     # of a spot: offsets
CAMERA_PLACE, CAMERA_ANGLES, SPOT_SIZE = 0x10, 0x20, 224
CONDITION, SCENE, STANDING = 0x10, 0x80, 'RSP_STAND'                 # the scene: one of common/data/respawn.meta
COMES_BACK = 1 << 0 | 1 << 8 | 1 << 13                               # purpose 0, and two marks that the stock spots on streets have
RESPAWN_PLACES = (                                                   # the middle of the pavement piece nearest to each, on the ground; degrees, to the road
    ('hospital Downtown', -375.4, 16896.6, 4.3, -4), ('hospital Little Havana', -474.7, 15285.2, 4.6, 13), ('hospital North Beach', 904.3, 16482.4, 4.7, 5),
    ('police Downtown', -243.3, 16818.5, 4.6, 88), ('police Little Havana', -466.5, 15069.1, 4.5, -6), ('police North Beach', 909.2, 16229.5, 5.0, 78),
    ('police Ocean Beach', 853.4, 15230.4, 3.4, -98))
HOTEL_BED = 'hotel', 661.254, 14468.192, 13.4, -175                  # as make_hotel_bed in game/hotel_room.scr, on the floor
SHAPES_TYPE, ZONE_TYPE, OUTLINE_TYPE, PART_TYPE = 0xD52B2D2F, 0xB55501C9, 0xFC24FA58, 0x71AB3A01
NAME, ZONES, NUMBER, OUTLINE, POINTS, PARTS, BOTTOM, TOP = 0xACEC22BE, 0x2FEEA5D2, 0xE30A73B2, 0xAB0B13D9, 0x6120CADE, 0x34C0A703, 0x01B43D17, 0xF187B0D3
SHAPES_LAYER = 0x19579573                                            # in a file of shapes: the layer's name
MANIFEST_TYPE, ENTRY_TYPE = 0xB00FFAFC, 0xEC610DF1
LAYER_TYPE, LAYER_FILES = 0x5852702F, 0x8177042F
FILE_TYPE, FILE_NAME, LOADED, ALWAYS = 0x78BA5FA7, 0x827AD7FC, 0x87D5FF24, 0      # an entry of a layer; loaded: 0 always, 1 near its box
FOLDER, AT_START, PATH, FULL_NAME = 0x66239F17, 0xB012DEBA, 0x6204D173, 0xAEBE582A
PATH_FORM, PATH_SIZE = 'platform:/levels/americas/gameshapes/%s.pso.meta', 256
LAYER, SHAPES, WALKERS, POLICE, RESPAWNS, HOMES = 'streets', 'zones', 'walkers', 'police', 'respawns', 'homes'
HALF_SIDE, LOW, HIGH = 3000.0, -20.0, 1000.0                         # metres, about the city's middle; the heights are the stock zones' own
CORNERS = (-1, 1), (-1, -1), (1, -1), (1, 1)                         # the way round that the stock outlines go
BLOCK_BITS = 20                                                      # of a reference: the block's number; then the place in it


class Editor:
    """Changes values of a PSO file in place"""

    def __init__(self, path):
        with open(path, 'rb') as f:
            self.data = bytearray(f.read())
        self.pso = Pso(bytes(self.data))

    def number(self, kind):
        return next(i for i, b in enumerate(self.pso.blocks, 1) if b['type'] == kind)

    def start(self, kind):
        return self.pso.blocks[self.number(kind) - 1]['pos']

    def field(self, record, kind, name):
        members = (struct.unpack_from('<II', m) for m in self.pso.structs[kind]['members'])
        return record + next(at for field, at in members if field == name)

    def put(self, record, kind, name, form, *values):
        struct.pack_into('<' + form, self.data, self.field(record, kind, name), *values)

    def get(self, record, kind, name, form):
        return struct.unpack_from('<' + form, self.data, self.field(record, kind, name))

    def follow(self, reference):
        return self.pso.blocks[(reference & (1 << BLOCK_BITS) - 1) - 1]['pos'] + (reference >> BLOCK_BITS)

    def kind(self, reference):
        return self.pso.blocks[(reference & (1 << BLOCK_BITS) - 1) - 1]['type']

    def make_room(self, number, size):
        """The block with this number gets this many bytes at least. References name a block by its number, so all still hold."""
        begin, length, table, blocks = _psin_parts(self.data)
        contents = [bytes(self.data[b['pos']:b['pos'] + b['size']]) for b in blocks]
        contents[number - 1] = contents[number - 1].ljust(size, b'\0')
        table[number - 1][1] = len(contents[number - 1])
        self.data = bytearray(_rebuild_psin(bytes(self.data), begin, length, table, contents))
        self.pso = Pso(bytes(self.data))

    def finished(self):
        return fix_checksum(bytes(self.data))


def stretched_zone(e, stock_name, name, file):
    """The start of a stock zone's record, which is now the only one in its file, over the whole city, and called after our file"""
    root, size = e.start(SHAPES_TYPE), e.pso.structs[ZONE_TYPE]['size']
    count, _, zones = e.get(root, SHAPES_TYPE, ZONES, 'IIQ')
    index = next(i for i in range(count) if e.get(e.follow(zones) + i * size, ZONE_TYPE, NAME, 'I')[0] == stock_name)
    zones += index * size << BLOCK_BITS
    zone = e.follow(zones)
    outline = e.follow(*e.get(zone, ZONE_TYPE, OUTLINE, 'Q'))
    points, room, _ = e.get(outline, OUTLINE_TYPE, POINTS, 'QHH')
    part = e.follow(e.get(outline, OUTLINE_TYPE, PARTS, 'IIQ')[2])
    part_points, part_room, _ = e.get(part, PART_TYPE, POINTS, 'QHH')
    if min(room, part_room) < len(CORNERS):
        raise ValueError('the stock zone has no room for four corners')
    corners = [v for x, y in CORNERS for v in (build.SEA_SPOT[0] + x * HALF_SIDE, build.SEA_SPOT[1] + y * HALF_SIDE, 0.0, 0.0)]
    for reference in (points, part_points):
        struct.pack_into('<%df' % len(corners), e.data, e.follow(reference), *corners)
    e.put(outline, OUTLINE_TYPE, POINTS, 'QHH', points, len(CORNERS), len(CORNERS)), e.put(part, PART_TYPE, POINTS, 'QHH', part_points, len(CORNERS), len(CORNERS))
    e.put(outline, OUTLINE_TYPE, PARTS, 'II', 1, 1), e.put(outline, OUTLINE_TYPE, BOTTOM, 'f', LOW), e.put(outline, OUTLINE_TYPE, TOP, 'f', HIGH)
    e.put(zone, ZONE_TYPE, NAME, 'I', joaat('%s/%s' % (name, file) if file != SHAPES else name)), e.put(zone, ZONE_TYPE, NUMBER, 'I', joaat('%s/%s' % (name, file)))
    e.put(root, SHAPES_TYPE, NAME, 'I', joaat(file)), e.put(root, SHAPES_TYPE, SHAPES_LAYER, 'I', joaat(LAYER)), e.put(root, SHAPES_TYPE, ZONES, 'IIQ', 1, 1, zones)
    return zone


def street_zone(path, name):
    e = Editor(path)
    stretched_zone(e, SOUTH_BEACH, name, SHAPES)
    return e.finished()


def walkers_zone(path, name):
    e = Editor(path)
    stretched_zone(e, SOUTH_BEACHS_WALKERS, name, WALKERS)
    return e.finished()


def spots_zone(path, name, file, places):
    """All places in one zone: the game takes the one nearest to where the player went down, or to where the save goes on"""
    e = Editor(path)
    more_spots(e, len(places))
    zone = stretched_zone(e, SPOTS_ZONE, name, file)
    count, _, parts = e.get(zone, ZONE_TYPE, ZONE_PARTS, 'IIQ')
    pointer = next(p for p in struct.unpack_from('<%dQ' % count, e.data, e.follow(parts)) if e.kind(p) == SPOTS_TYPE)
    struct.pack_into('<Q', e.data, e.follow(parts), pointer), e.put(zone, ZONE_TYPE, ZONE_PARTS, 'II', 1, 1)
    records = e.start(SPOT_TYPE)
    for i, place in enumerate(places):
        put_spot(e, records + i * SPOT_SIZE, name, *place)
    e.put(e.follow(pointer), SPOTS_TYPE, SPOTS, 'QHH', e.number(SPOT_TYPE), len(places), len(places))
    return e.finished()


def more_spots(e, count):
    """The stock file has nine: what is missing begins as its first one, each with a camera of its own"""
    spots, first = e.number(SPOT_TYPE), e.start(SPOT_TYPE)
    spots_there = e.pso.blocks[spots - 1]['size'] // SPOT_SIZE
    if count <= spots_there:
        return
    camera_of_first = struct.unpack_from('<Q', e.data, first + CAMERA)[0]
    cameras = camera_of_first & (1 << BLOCK_BITS) - 1
    camera_size, cameras_size = e.pso.structs[e.kind(camera_of_first)]['size'], e.pso.blocks[cameras - 1]['size']
    pattern, camera = bytes(e.data[first:first + SPOT_SIZE]), bytes(e.data[e.follow(camera_of_first):][:camera_size])
    e.make_room(spots, count * SPOT_SIZE)
    e.make_room(cameras, cameras_size + (count - spots_there) * camera_size)
    for i in range(spots_there, count):
        own_camera = cameras | cameras_size + (i - spots_there) * camera_size << BLOCK_BITS
        spot = e.start(SPOT_TYPE) + i * SPOT_SIZE
        e.data[spot:spot + SPOT_SIZE], e.data[e.follow(own_camera):e.follow(own_camera) + camera_size] = pattern, camera
        struct.pack_into('<Q', e.data, spot + CAMERA, own_camera)


def homes(scripts, key, natives):
    """[(label, x, y, z, degrees)]: the hotel's bed and all other places where he can save"""
    with open(key, 'rb') as f:
        places = save_places.read(scripts, f.read(32), iv_script.native_names(natives))
    return [HOTEL_BED, *(('home %d' % i, *(a + b for a, b in zip(place.stands, build.SEA_SPOT)), place.heading) for i, place in enumerate(places))]


def put_spot(e, spot, name, label, x, y, z, degrees):
    """The camera keeps its place and angle to the player, who stands there without a partner"""
    old_x, old_y, old_z = struct.unpack_from('<3f', e.data, spot + PLACE)
    old_heading, heading = struct.unpack_from('<f', e.data, spot + HEADING)[0], math.radians(degrees)
    turn = heading - old_heading
    camera = e.follow(struct.unpack_from('<Q', e.data, spot + CAMERA)[0])
    camera_x, camera_y, camera_z = (new - old for new, old in zip(struct.unpack_from('<3f', e.data, camera + CAMERA_PLACE), (old_x, old_y, old_z)))
    pitch, roll, yaw = struct.unpack_from('<3f', e.data, camera + CAMERA_ANGLES)
    struct.pack_into('<3f', e.data, camera + CAMERA_PLACE, x + camera_x * math.cos(turn) - camera_y * math.sin(turn),
                     y + camera_x * math.sin(turn) + camera_y * math.cos(turn), z + camera_z)
    struct.pack_into('<3f', e.data, camera + CAMERA_ANGLES, pitch, roll, math.remainder(yaw + turn, math.tau))
    struct.pack_into('<II', e.data, spot, joaat('%s/%s' % (name, label)), COMES_BACK)
    struct.pack_into('<3f', e.data, spot + PLACE, x, y, z), struct.pack_into('<f', e.data, spot + HEADING, heading)
    struct.pack_into('<QHH', e.data, spot + PARTNERS, 0, 0, 0)
    struct.pack_into('<I', e.data, spot + SCENE, joaat(STANDING)), struct.pack_into('<Q', e.data, spot + CONDITION, 0)


def police_district(path, name):
    e = Editor(path)
    zone = stretched_zone(e, VICE_BEACH, name, POLICE)
    count, _, parts = e.get(zone, ZONE_TYPE, ZONE_PARTS, 'IIQ')
    pointers = struct.unpack_from('<%dQ' % count, e.data, e.follow(parts))
    pointer = next(p for p in pointers if e.kind(p) == POLICE_TYPE)
    struct.pack_into('<Q', e.data, e.follow(parts), pointer), e.put(zone, ZONE_TYPE, ZONE_PARTS, 'II', 1, 1)
    police = e.follow(pointer)
    station = [p + s for p, s in zip(POLICE_STATION, build.SEA_SPOT)]
    stations, _, _ = e.get(police, POLICE_TYPE, STATIONS, 'QHH')
    struct.pack_into('<3f', e.data, e.follow(stations), *station), e.put(police, POLICE_TYPE, STATIONS, 'QHH', stations, 1, 1)
    kinds, _, places = e.get(police, POLICE_TYPE, PLACE_KINDS, 'IIQ')
    for i in range(kinds):
        e.put(e.follow(places) + i * e.pso.structs[PLACES_TYPE]['size'], PLACES_TYPE, PLACES, 'IIQ', 0, 0, 0)
    return e.finished()


def put_path(e, entry, kind, full):
    e.put(entry, kind, PATH, '%ds' % PATH_SIZE, (PATH_FORM % full).encode()), e.put(entry, kind, FULL_NAME, 'I', joaat(full))


def layer(path, name):
    e = Editor(path)
    files = SHAPES, WALKERS, POLICE, RESPAWNS, HOMES
    entries, count, _ = e.get(e.start(LAYER_TYPE), LAYER_TYPE, LAYER_FILES, 'QHH')
    if count < len(files):
        raise ValueError('the stock layer has fewer files than ours')
    size = e.pso.structs[FILE_TYPE]['size']
    places = [e.follow(entries) + i * size for i in range(count)]
    always = next(place for place in places if e.get(place, FILE_TYPE, LOADED, 'B')[0] == ALWAYS)
    pattern = bytes(e.data[always:always + size])
    for entry, file in zip(places, files):
        e.data[entry:entry + size] = pattern
        put_path(e, entry, FILE_TYPE, '%s/%s' % (name, file)), e.put(entry, FILE_TYPE, FILE_NAME, 'I', joaat(file))
    e.put(e.start(LAYER_TYPE), LAYER_TYPE, LAYER_FILES, 'QHH', entries, len(files), len(files))
    return e.finished()


def manifest(path, name):
    e = Editor(path)
    root, entry = e.start(MANIFEST_TYPE), e.start(ENTRY_TYPE)
    e.put(root, MANIFEST_TYPE, NAME, 'I', joaat(name))
    e.put(entry, ENTRY_TYPE, FOLDER, 'I', joaat(name)), e.put(entry, ENTRY_TYPE, NAME, 'I', joaat(LAYER)), e.put(entry, ENTRY_TYPE, AT_START, 'B', 1)
    put_path(e, entry, ENTRY_TYPE, '%s/%s' % (name, LAYER))
    return e.finished()


def main(out, name, templates, scripts, key, natives):
    folder, stock = os.path.join(out, 'zones', name), lambda file: os.path.join(templates, file)
    os.makedirs(folder, exist_ok=True)
    made = {file: make(stock(template), name) for file, make, template in ((SHAPES, street_zone, ZONES_FILE), (WALKERS, walkers_zone, WALKERS_FILE), (POLICE, police_district, DISTRICTS_FILE), (LAYER, layer, LAYER_FILE), ('layermanifest', manifest, MANIFEST_FILE))}
    made[RESPAWNS] = spots_zone(stock(SPOTS_FILE), name, RESPAWNS, RESPAWN_PLACES)
    made[HOMES] = spots_zone(stock(SPOTS_FILE), name, HOMES, homes(scripts, key, natives))
    for file, content in made.items():
        with open(os.path.join(folder, file + '.zmt'), 'wb') as f:
            f.write(content)


if __name__ == '__main__':
    if len(sys.argv) != 7:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
