"""Tests that the game keeps all of a map file that is made from a small stock one.

usage: test_map_files.py TEMPLATE_FOLDER      from templates.sh; needs VI_INTERIORS
"""
import math
import os
import struct
import sys

import build_map_pack as build

PAGE = 0x10000                       # bytes that the game loads in one piece; a rest is a second piece
USED_PAGES_AT, PAGE_MAP_AT, PIECES_AT = 0x4E, 8, 8
KEEPS_ALL = 0
MOST_ERROR = 0.001                   # metres
MODEL = build.Model('test_model', 0, 100.0, 100.0, (-1.0, -1.0, -1.0), (1.0, 1.0, 1.0), 'o', 0.0, 0.0, 0)
FEW, MANY = 3, build.MOST_ENTITIES   # placements: a file under one page, and one of several


def map_with(folder, count):
    template = build.Template(os.path.join(folder, build.MAP_FILE), build.ENTITY_TYPE)
    things = [build.Thing('test_model', MODEL, [float(i), 0.0, 0.0], [0.0, 0.0, 0.0, 1.0], False) for i in range(count)]
    return build.map_file(template, 'test', 'test_map', things)


def door_error():
    """Metres between a corner of a door as GTA IV has it, and as it is placed here after the converter turned and lowered it."""
    turn, bottom, corner = 2.0, -1.6, (0.3, -1.2, 0.9)          # radians, metres, metres: a leaf that hangs neither upright on 0 nor along x
    stored = [0.0, 0.0, 0.5, math.sqrt(0.75)]                   # the leaf's own rotation, 60 degrees, from the world to the model
    def to_world(rotation, point):
        return build.rotated([-v for v in rotation[:3]] + [rotation[3]], point)
    in_model = build.rotated([0.0, 0.0, -math.sin(turn / 2), math.cos(turn / 2)], (corner[0], corner[1], corner[2] - bottom))
    position, rotation = build.placed_as(MODEL._replace(kind=build.DOOR, turn=turn, bottom=bottom), (0.0, 0.0, 0.0), stored)
    here = [p + v for p, v in zip(position, to_world(rotation, in_model))]
    there = [s + v for s, v in zip(build.SEA_SPOT, to_world(stored, corner))]
    return math.dist(here, there)


def check(what, good):
    print('PASS' if good else 'FAIL', what)
    return good


def main(folder):
    results = [check('a door stands where GTA IV has it', door_error() < MOST_ERROR)]
    for count in (FEW, MANY):
        content = map_with(folder, count)
        used, = struct.unpack_from('<H', content, USED_PAGES_AT)
        page_map = struct.unpack_from('<Q', content, PAGE_MAP_AT)[0] & 0xFFFFFFF
        pieces = 2 if len(content) > PAGE and len(content) % PAGE else 1
        name = 'a map of %d placements, %d bytes: ' % (count, len(content))
        results.append(check(name + 'the game keeps all of it', used == KEEPS_ALL))
        results.append(check(name + 'it has as many pieces as its header has room for', pieces == content[page_map + PIECES_AT]))
    return 0 if all(results) else 1


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    raise SystemExit(main(sys.argv[1]))
