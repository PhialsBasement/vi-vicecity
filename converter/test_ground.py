"""Tests the ground heights that the game takes its water's depth from.

usage: test_ground.py TEMPLATE_FOLDER OUT      OUT: from convert_collision
"""
import sys

import numpy as np

import build_map_pack as build
import ground_tiles
import rpf9_texture

SEA = 0.3                                            # metres, as the game has it
STEP, LOWEST = 1600 / 65535, -800                    # metres of a stored number, and of 0
NO_GROUND = -300                                     # metres: what the game takes where there is no tile
# Places by GTA IV's own x and y; its water.dat has the sea in the last three of these and none in the first four.
DRY = {'the mall, whose floor is under the sea': (846.8, 1657.2), 'a sunken square, open to the sky': (565.0, -803.0), 'Ocean Drive': (655.0, -872.0), 'the hotel': (652.0, -750.0)}
WET = {'the sea off the beach': (1250.0, -700.0), 'the open sea in the west': (-2500.0, 0.0), 'the open sea in the north': (0.0, 2600.0)}


def check(what, good):
    print('PASS' if good else 'FAIL', what)
    return good


def main(template_folder, out):
    tiles = {}
    for name, data, system_size in ground_tiles.ground_files(template_folder, out, build.GROUND_WEST, build.GROUND_NORTH):
        texture = rpf9_texture.parse_dictionary(data, system_size)[0][1]
        points = np.frombuffer(rpf9_texture.read_texture(data, texture)[0][0], '<u2').reshape(texture.height, texture.width)
        tiles[name] = points * STEP + LOWEST

    def height(place):
        x, y = (p + s for p, s in zip(place, build.SEA_SPOT))
        east, south = x - ground_tiles.GRID_WEST, ground_tiles.GRID_NORTH - y
        size = ground_tiles.TILE
        number = int(south // size) * ground_tiles.GRID_ACROSS + int(east // size)
        tile = tiles.get('watersystemheightmap-%d.ztd' % number)
        return NO_GROUND if tile is None else tile[int(south % size), int(east % size)]
    results = [check('%s is dry: the ground is at %.1f m' % (what, height(place)), height(place) > SEA) for what, place in DRY.items()]
    results += [check('%s is wet: the ground is at %.1f m' % (what, height(place)), height(place) < SEA) for what, place in WET.items()]
    print('%d tiles' % len(tiles))
    return 0 if all(results) else 1


if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    raise SystemExit(main(*sys.argv[1:]))
