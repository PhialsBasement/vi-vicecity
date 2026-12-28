"""Tests the zones that fill the streets and the pavements, and the police district. usage: test_zones.py OUT NAME SCRIPTS KEY NATIVES      OUT: from build_zones, the rest as for it"""
import math
import os
import sys

import build_map_pack as build
import build_zones as zones
from convert_roads import tile_of
from psolib.pso_decode import Pso
from rpf9_rename import joaat

SHAPES = '0xd52b2d2f'
KINDS = ['0xb00ffafc', '0x5852702f', *['0xd52b2d2f'] * 5]       # manifest, layer, shapes: the game's loaders compare them (sub_1410A30F0, 1410A30B0, 1410A2F60)
POLICE_PART, FORCE, VICE_BEACHS_FORCE, NOBODY = '0x9f84d0ae', '0x930c9792', '0x3f0dc507', '0x11ca4541'      # nobody: the force of a place in no district
WALKERS_PART, WALKERS_GRID, SOUTH_BEACHS_PEOPLE = '0x260df5ad', '0x1adcbf33', '0xe659e371'      # the grid whose squares make people (sub_1400BCDF0)
SPOTS_PART, FIRST_PROVIDERS_PURPOSE, STANDING = '0xd8b3fd0', 1, 0xEBB664D3      # purpose 0 as a bit; joaat RSP_STAND, a scene of common/data/respawn.meta
CAMERA_REACH = 6.0             # metres from the player; the stock ones are 2 to 5 away
FARTHEST_ROAD = 2600.0         # metres from the city's middle, to the west, east, south or north


def read(out, name, file):
    with open(os.path.join(out, 'zones', name, file + '.zmt'), 'rb') as f:
        root = Pso(f.read()).root()
    unused = root.get('_roots')             # stock records that ours no longer names
    return next(r for r in unused if r['_type'] == SHAPES) if unused else root


def check(what, good):
    print('PASS' if good else 'FAIL', what)
    return good


def purposes(spot):
    value = spot['0x543f3abe']
    return int(value, 16) if isinstance(value, str) else value


def camera(spot):
    return spot['0xb2a81841']['0xf6852ab6'][:3]


def spots_are_right(whose, shapes, places, corners):
    """The checks of a file of places where the player appears"""
    zone = shapes['0x2feea5d2'][0]
    part = zone['0x183b01c0'][0]
    spots = part['0xc87176c1']
    stands = [s['0xb6ebc70']['0xf6852ab6'][:3] for s in spots]
    return [
        check('%s: one zone, over the same place' % whose, len(shapes['0x2feea5d2']) == 1 and zone['0xab0b13d9']['0x6120cade'] == corners),
        check('its %d places are those of the original, on the ground' % len(spots), [[round(v, 1) for v in s] for s in stands] == [[round(v, 1) for v in p[1:4]] for p in places]),
        check('the first provider takes each, and the player stands there', part['_type'] == SPOTS_PART and all(purposes(s) & FIRST_PROVIDERS_PURPOSE and int(s['0x13eac0a8'], 16) == STANDING for s in spots)),
        check('each has a camera of its own, that looks from close by', len({tuple(camera(s)) for s in spots}) == len(spots) and all(math.dist(camera(s), at) < CAMERA_REACH for s, at in zip(spots, stands)))]


def main(out, name, scripts, key, natives):
    shapes, walkers, police, respawns, homes, layer, manifest = (read(out, name, file) for file in ('zones', 'walkers', 'police', 'respawns', 'homes', 'streets', 'layermanifest'))
    people = walkers['0x2feea5d2'][0]
    entry, zone, district = manifest['0xef888d7e'][0], shapes['0x2feea5d2'][0], police['0x2feea5d2'][0]
    files = {file['0x827ad7fc']: file['0xaebe582a'] for file in layer['0x8177042f']}
    outline = zone['0xab0b13d9']
    corners = outline['0x6120cade']
    west, east = min(c[0] for c in corners), max(c[0] for c in corners)
    south, north = min(c[1] for c in corners), max(c[1] for c in corners)
    middle = build.SEA_SPOT
    tiles = [int(f[len('nodes'):-len('.zmt')]) for f in os.listdir(os.path.join(out, 'roads'))]
    covered = {tile_of((x, y)) for x in range(int(west), int(east), 100) for y in range(int(south), int(north), 100)}
    results = [
        check('the manifest names one layer, loaded at the start', len(manifest['0xef888d7e']) == 1 and entry['0xb012deba'] == 1),
        check('each is of the kind that the game takes there', [t['_type'] for t in (manifest, layer, shapes, walkers, police, respawns, homes)] == KINDS),
        check('the manifest leads to the layer', entry['0xaebe582a'] == hex(joaat(name + '/streets'))),
        check('the layer leads to all files of shapes', files == {hex(joaat(file)): hex(joaat('%s/%s' % (name, file))) for file in ('zones', 'walkers', 'police', 'respawns', 'homes')}),
        check('and all say that they are its own', all(s['0xacec22be'] in files and s['0x19579573'] == hex(joaat('streets')) for s in (shapes, walkers, police, respawns, homes))),
        check('one zone, whose one part has the same corners', len(shapes['0x2feea5d2']) == len(outline['0x34c0a703']) == 1 and outline['0x34c0a703'][0]['0x6120cade'] == corners),
        check('one zone of walkers, over the same place', len(walkers['0x2feea5d2']) == 1 and people['0xab0b13d9']['0x6120cade'] == corners),
        check('its people are those of South Beach', [(p['_type'], [(s['0x834f097f'], s['0x44130b46']) for s in p['0x586c3f07']]) for p in people['0x183b01c0']] == [(WALKERS_PART, [(WALKERS_GRID, SOUTH_BEACHS_PEOPLE)])]),
        *spots_are_right('after a death or an arrest', respawns, zones.RESPAWN_PLACES, corners),
        *spots_are_right('after loading a save', homes, zones.homes(scripts, key, natives), corners),
        check('one police district, over the same place', len(police['0x2feea5d2']) == 1 and district['0xab0b13d9']['0x6120cade'] == corners),
        check('its force is that of Vice Beach, which has officers', [(p['_type'], p[FORCE]) for p in district['0x183b01c0']] == [(POLICE_PART, VICE_BEACHS_FORCE)] and VICE_BEACHS_FORCE != NOBODY),
        check('its police station is in the city, and its radio names no place of Leonida', west < district['0x183b01c0'][0]['0xe99b1f4f'][0][0] < east and not any(k['0xce559722'] for k in district['0x183b01c0'][0]['0xd21fe4f4'])),
        check('it reaches %.0f m each way from the middle' % ((east - west) / 2), all(abs(a - b) >= FARTHEST_ROAD for a, b in ((west, middle[0]), (east, middle[0]), (south, middle[1]), (north, middle[1])))),
        check('every one of the %d tiles of roads is in it' % len(tiles), set(tiles) <= covered),
        check('it has a schedule', any(part.get('0xf654c2e3', {}).get('0x2236c815', '0x0') != '0x0' for part in zone['0x183b01c0']))]
    return 0 if all(results) else 1


if __name__ == '__main__':
    if len(sys.argv) != 6:
        raise SystemExit(__doc__)
    raise SystemExit(main(*sys.argv[1:]))
