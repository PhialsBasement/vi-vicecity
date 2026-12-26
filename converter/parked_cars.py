"""Where Vice City parks cars, as a part of the script: game/parked_spots.scr, which is not published. It names a car of GTA VI's for each.

usage: parked_cars.py WPL_FOLDER VEHICLE_METADATA OUT.scr      WPL_FOLDER: the streamed .wpl files, from unpack.sh
       VEHICLE_METADATA: vehicle_metadata.rpf of GTA VI's packs.rpf through `vicerpf convert`

A streamed .wpl lists the spots after its placements, 56 bytes each: position, 0.63 m over the ground; the way the car faces, x and y; 0; the hash of
the car; four colours, -1 for any; flags. In the city's all but 7 may have any colour.
A car of GTA VI's gets its body, paint and parts from a preset. Without one all of a model are the same, so each spot has one of its presets.
Each preset is of a kind of the car (its spec): a stanierg2 can be a plain car, a police car or a taxi.
"""
import collections
import glob
import math
import os
import struct
import sys
import xml.etree.ElementTree as ElementTree

import build_map_pack as build
from rpf9_namehash import name_hash
from rpf9_rename import joaat

HERE = os.path.dirname(os.path.abspath(__file__))
WPL_HEADER, WPL_VERSION, PLACEMENT, SPOT = 17, 3, 48, 56             # numbers; the version; bytes
PLACEMENTS_FIELD, LISTS_BETWEEN, SPOTS_FIELD = 1, (2, 3), 4          # of the header: how many of each
OVER_GROUND = 0.63                                                   # metres
BOATS = {'coastguard', 'dinghy', 'squalo', 'calder', 'hemming', 'marquis'}
BIKES = {'aphid', 'carbonrs', 'double', 'nightblade2', 'sanchez', 'zombieb'}
WITHOUT_DOORS = BOATS | BIKES | {'airtug', 'bfinjection4', 'caddy2', 'forklift'}
PRESET, PART_LISTS = '_0x51019114', '_0x0BA5300B'
SPECIAL_NAME, LIVERY, IS_USED, KIND = '_0x73B59518', '_0x618C23A5', '_0x2036C1A3', '_0x7204A391'
KINDS = 'BASE', 'POLICE', 'TAXI'
NONE, ORDINARY = '0x00000000', ['final']
CHERRY_POPPER = 0x03149F19                                           # VEHICLEPRESET_BOXVILLE_UNIQUE_GRASSRIVERS_CHERRYPOPPER_PRESET1
IN_A_FUNCTION = 60                                                   # spots

Spot = collections.namedtuple('Spot', 'position heading slot')
StandIn = collections.namedtuple('StandIn', 'name model height look')


def read_stand_ins(path):
    """{hash of the slot: StandIn}"""
    with open(path) as f:
        rows = [line.rstrip('\n').split('\t') for line in f if not line.startswith('#')]
    return {joaat(slot): StandIn(name, model, float(height), look) for slot, name, model, height, look in rows}


def read_spots(path):
    with open(path, 'rb') as f:
        data = f.read()
    header = struct.unpack_from('<%dI' % WPL_HEADER, data)
    if header[0] != WPL_VERSION or any(header[i] for i in LISTS_BETWEEN):
        raise ValueError('%s has other lists before its spots' % path)
    first, count = 4 * WPL_HEADER + PLACEMENT * header[PLACEMENTS_FIELD], header[SPOTS_FIELD]
    if first + SPOT * count > len(data):
        raise ValueError('%s is too short for %d spots' % (path, count))
    spots = []
    for i in range(count):
        x, y, z, along_x, along_y, _, slot = struct.unpack_from('<6fI', data, first + SPOT * i)
        position = tuple(v + s for v, s in zip((x, y, z), build.SEA_SPOT))
        spots.append(Spot(position, math.atan2(-along_x, along_y), slot))
    return spots


def kinds_of(items, model):
    """{hash of a kind of the car: which of KINDS}"""
    names = {joaat('vehiclespec_%s_%s_spec%s' % (model, kind.lower(), end)): kind for kind in KINDS for end in ('', '_item')}
    named = ((item.findtext('name'), int(item.findtext(SPECIAL_NAME) or NONE, 16)) for item in items)
    return {key: names[name] for key, name in named if key and name in names}


def presets_of(folder, model):
    """{which of KINDS: [hash]} of the looks that any car of the kind may have"""
    path = glob.glob(os.path.join(folder, '**', name_hash(model + '/vehicleinfo')[::-1].hex() + '.zmt.xml'), recursive=True)
    if len(path) != 1:
        raise ValueError('%d files of the car %s' % (len(path), model))
    items = list(ElementTree.parse(path[0]).getroot().iter('Item'))
    kinds, found = kinds_of(items, model), collections.defaultdict(list)
    for preset in items:
        if preset.get('type') != PRESET or preset.findtext(SPECIAL_NAME) != NONE or preset.findtext(LIVERY) != NONE or preset.findtext(IS_USED) != 'true':
            continue
        if [e.text for e in preset.find(PART_LISTS)] == ORDINARY:
            found[kinds.get(preset.findtext(KIND))].append(int(preset.findtext('name'), 16))
    return found


def looks_of(stand_in, presets):
    """The presets that spots of this one take in turn; 0 for the game's own choice"""
    if stand_in.look == 'CHERRY_POPPER':
        return [CHERRY_POPPER]
    if stand_in.look not in KINDS:
        raise ValueError('%s: no look %s' % (stand_in.name, stand_in.look))
    if stand_in.look != 'BASE' and not presets[stand_in.look]:
        raise ValueError('%s: %s has no look as %s' % (stand_in.name, stand_in.model, stand_in.look))
    return presets[stand_in.look] or [0]


def lines_of(spots, stand_ins, presets):
    """A line of the script for each spot"""
    turn = collections.Counter()
    for spot in spots:
        stand_in = stand_ins[spot.slot]
        looks = looks_of(stand_in, presets[stand_in.model])
        look, is_boat = looks[turn[stand_in.name] % len(looks)], stand_in.model in BOATS
        turn[stand_in.name] += 1
        x, y, z = spot.position
        z += 0 if is_boat else stand_in.height - OVER_GROUND
        yield '    add_spot(self, %.2f, %.2f, %.2f, %.3f, 0x%s, 0x%08x, %d, %d);' % (x, y, z, spot.heading, name_hash(stand_in.model)[::-1].hex(), look, is_boat, stand_in.model not in WITHOUT_DOORS)


def main(wpl_folder, metadata, out):
    stand_ins = read_stand_ins(os.path.join(HERE, 'parked_cars.tsv'))
    spots = [spot for path in sorted(glob.glob(os.path.join(wpl_folder, '*.wpl'))) for spot in read_spots(path)]
    missing = {hex(s.slot) for s in spots} - {hex(h) for h in stand_ins}
    if missing or not spots:
        sys.exit('%d spots; no car for %s' % (len(spots), sorted(missing)))
    spots.sort(key=lambda s: (s.position[1] // 100, s.position[0]))             # near ones follow each other
    presets = {model: presets_of(metadata, model) for model in {stand_ins[s.slot].model for s in spots}}
    lines = list(lines_of(spots, stand_ins, presets))
    parts = [lines[i:i + IN_A_FUNCTION] for i in range(0, len(lines), IN_A_FUNCTION)]
    with open(out, 'w') as f:
        f.write('// Written by converter/parked_cars.py from the places of the original game: not to be published.\nconst int SPOT_COUNT = %d;\n\n' % len(lines))
        for i, part in enumerate(parts):
            f.write('func void add_spots_%d(Parking self) {\n%s\n}\n\n' % (i, '\n'.join(part)))
        f.write('func void add_all_spots(Parking self) {\n%s\n}\n' % '\n'.join('    add_spots_%d(self);' % i for i in range(len(parts))))
    print('%d spots of %d cars' % (len(lines), len(presets)))
    for car in sorted(set(stand_ins.values())):
        looks = looks_of(car, presets[car.model])
        print('  %-28s %-18s %-14s %s' % (car.name, car.model, car.look, "the game's choice" if looks == [0] else '%d looks' % len(looks)))


if __name__ == '__main__':
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*sys.argv[1:])
