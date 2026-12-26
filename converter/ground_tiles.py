"""The ground heights of convert_collision as tiles of the game's own grid of them (texture dictionaries, .ztd).

The grid goes over the sea around Leonida too, 32 tiles of 512 m across from -13312, 24576 south and east. A tile is
watersystemheightmap-N, with N counted along the rows; the game has none where Vice City stands, and looks for them by name.
"""
import os

import numpy as np

import rpf9_texture

GRID_WEST, GRID_NORTH, GRID_ACROSS = -13312, 24576, 32       # metres, metres, tiles; common/data/levels/americas/water/watersystemheightmap.meta
TILE = 512                                                   # metres, and points: one for each metre
ACROSS, DOWN = 12, 13                                        # tiles that convert_collision writes (ground.h)
FIRST_STOCK = 912                                            # the lowest number of the game's own
PLAIN = 20480                                                # stored for -300 m: no ground at all
TEMPLATE = 'ground.ztd'
SYSTEM_SIZE = 256                                            # bytes of that file before its points
ELEMENT = 2                                                  # bytes of a point


def tile_number(west, north):
    """Of the tile whose north-west corner this is, in metres"""
    return (GRID_NORTH - north) // TILE * GRID_ACROSS + (west - GRID_WEST) // TILE


def points_order():
    """For each point of a file, which one of the tile it is"""
    swizzle = rpf9_texture.Swizzle(ELEMENT)
    levels, size = swizzle.layout(TILE, TILE, 1, 1)
    order = np.arange(TILE * TILE, dtype='<u4')
    halves = [swizzle.read_slab(half.astype('<u2').tobytes(), levels[0])[0].copy().view('<u2').reshape(-1) for half in (order & 0xFFFF, order >> 16)]
    assert size == TILE * TILE * ELEMENT
    stored_at = halves[0].astype(np.int64) | halves[1].astype(np.int64) << 16
    order = np.empty_like(stored_at)
    order[stored_at] = np.arange(TILE * TILE)
    return order


def ground_files(template_folder, out, west, north):
    """(file name, content, size of its first part) of each tile that has ground. west, north: the corner of the whole, in metres"""
    with open(os.path.join(template_folder, TEMPLATE), 'rb') as f:
        head = f.read()[:SYSTEM_SIZE]
    ground = np.fromfile(os.path.join(out, 'ground.raw'), '<u2').reshape(DOWN * TILE, ACROSS * TILE)
    order = points_order()
    for row in range(DOWN):
        for column in range(ACROSS):
            points = ground[row * TILE:(row + 1) * TILE, column * TILE:(column + 1) * TILE]
            if (points == PLAIN).all():
                continue
            number = tile_number(west + column * TILE, north - row * TILE)
            if not 0 <= number < FIRST_STOCK:
                raise ValueError('tile %d is one of the game\'s own, or outside its grid' % number)
            yield 'watersystemheightmap-%d.ztd' % number, head + points.reshape(-1)[order].tobytes(), SYSTEM_SIZE
