"""Checks the tiles of convert_minimap.py as the files have them.

usage: test_minimap.py OUT      exits with 1 at the first thing that is wrong
"""
import json
import os
import re
import sys

import numpy as np

import convert_minimap as city
import rpf9_model
from test_map_tile import mesh_of

NEW_ROWS = city.ROW_OF_ORIGIN - city.STOCK_ROW_OF_ORIGIN
ROAD_OVER_EDGE = 60                                      # metres that a road may reach over its tile's edge
HIGHEST, LOWEST = 400, -10                               # metres; the city's highest tower has its mast at 367
KNOWN = {vi: city.LAYER_OF[vi] for vi in city.SHADES}
OCEAN_VIEW_HOTEL_STREET = 'minimap_n14e01_3d01_routes_std.zdd'


def fail(message, *values):
    sys.exit('FAIL ' + message % values)


def corner_of(file):
    ns, north, ew, east, layer = re.fullmatch(r'minimap_([ns])(\d\d)([ew])(\d\d)_3d01_(\w+)_std\.zdd', file).groups()
    return (int(east) - 1 if ew == 'e' else -int(east)) * city.TILE, (int(north) if ns == 'n' else 1 - int(north)) * city.TILE, layer


def main(out):
    folder = os.path.join(out, 'minimap')
    files = sorted(os.listdir(folder))
    with open(os.path.join(out, 'minimap_sizes.json')) as f:
        sizes = json.load(f)
    if set(files) != set(sizes) or not files:
        fail('%d files and %d sizes', len(files), len(sizes))
    layers = {}
    for file in files:
        west, north, layer = corner_of(file)
        layers.setdefault(layer, set()).add((west, north))
        with open(os.path.join(folder, file), 'rb') as f:
            resource = rpf9_model.Resource(f.read(), sizes[file])
        drawables = rpf9_model.resource_drawables(resource, 4)
        if not drawables:
            fail('%s is empty', file)
        for name, at in drawables:
            kinds = [k for k in KNOWN if city.vi_map_tile.joaat('maptile_3d01_%s_std' % k) == name]
            if not kinds or KNOWN[kinds[0]] != layer:
                fail('%s has a model %#x that is none of its layer', file, name)
            mesh = mesh_of(resource, at)
            over = ROAD_OVER_EDGE if layer == 'routes' else 1
            low, high = mesh.positions.min(axis=0), mesh.positions.max(axis=0)
            if low[0] < west - over or high[0] > west + city.TILE + over or low[1] < north - city.TILE - over or high[1] > north + over:
                fail('%s reaches from %s to %s, out of its square', file, low, high)
            if low[2] < LOWEST or high[2] > HIGHEST:
                fail('%s is %.0f to %.0f m high', file, low[2], high[2])
            p = mesh.positions[mesh.triangles]
            up = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])[:, 2]
            if (up < -1e-3).any():
                fail('%s has %d triangles that face down', file, (up < -1e-3).sum())
    if len(layers['water']) != NEW_ROWS * city.ACROSS:
        fail('%d tiles of sea, and the grid has %d new ones', len(layers['water']), NEW_ROWS * city.ACROSS)
    if OCEAN_VIEW_HOTEL_STREET not in files:
        fail('no streets on the tile of the Ocean View Hotel')
    print('PASS %d tiles: %s' % (len(files), ', '.join('%s %d' % (k, len(v)) for k, v in sorted(layers.items()))))


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
