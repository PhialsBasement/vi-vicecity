"""Plans the city's water for the loader mod: which rectangles of sea to put in place of the game's own, which is everywhere around Leonida.

usage: plan_water.py WATER.dat OUT PACK      reads OUT/floors.raw (convert_collision), writes OUT/water.json, for the loader mod's folder

The game cuts its water into cells of 512 m and has room for 7,232 rectangles, of which it uses 7,216. Vice City's own sea has more edges than
that leaves room for. So sea may go under land, where it is not seen, but not where a floor is so low that it would be flooded: that is worth
a rectangle first, and then as much other land as can be had.
"""
import json
import os
import sys

import numpy as np

import build_map_pack as build
import ground_tiles

CELL, GRID_WEST, GRID_SOUTH = 512, -19456, -17408        # metres: the game's cells (sub_1455B3070, sub_1455B30A0)
ACROSS, DOWN = 60, 68                                    # of them; beyond is sea without end
ROOM, USED = 7232, 7216                                  # rectangles, in the game
SPARE_KEPT = 2                                           # of what is left
SEA_LEVEL, SEA_OF_GTA_IV = 0.3, 1.0                      # metres
CORNER_FIELDS, CORNERS = 7, 4
LOW, DEEP = SEA_LEVEL + 0.2, -6.0                        # metres: a floor between these must stay dry; lower ones are undersides of the ground
DRY_WORTH = 1000                                         # square metres of other land that one of low floor is worth
MOST_IN_CELL = 6
SIDE = 6000                                              # metres that GTA IV's water.dat covers, around its 0, 0


def sea_areas(path):
    """[(west, south, east, north)] of the sea, in metres of this game"""
    areas = []
    with open(path, errors='ignore') as f:
        for line in f:
            values = [float(v) for v in line.split()]
            if len(values) < CORNER_FIELDS * CORNERS or values[2] != SEA_OF_GTA_IV:
                continue
            x, y = (values[a:CORNER_FIELDS * CORNERS:CORNER_FIELDS] for a in (0, 1))
            areas.append(tuple(round(v + s) for v, s in ((min(x), build.SEA_SPOT[0]), (min(y), build.SEA_SPOT[1]), (max(x), build.SEA_SPOT[0]), (max(y), build.SEA_SPOT[1]))))
    return areas


def floors(out):
    height = np.fromfile(os.path.join(out, 'floors.raw'), '<u2').reshape(ground_tiles.DOWN * ground_tiles.TILE, -1).astype(np.float32)
    return height * (1600 / 65535) - 800


class Cell:
    """One cell of the game's grid; its arrays have a point for each metre, from the south-west."""

    def __init__(self, west, south, sea, worth):
        self.west, self.south, self.sea, self.worth = west, south, sea, worth
        self.sums = np.pad((worth * ~sea).cumsum(0).cumsum(1), ((1, 0), (1, 0)))
        self.cuts = [(np.flatnonzero((np.diff(sea.astype(np.int8), axis=a) != 0).any(axis=1 - a)) + 1).tolist() for a in (1, 0)]
        self.known = {}

    def around_sea(self, box):
        """The smallest rectangle around all sea in a box, (left, bottom, right, top); None for none"""
        left, bottom, right, top = box
        part = self.sea[bottom:top, left:right]
        columns, rows = np.flatnonzero(part.any(axis=0)), np.flatnonzero(part.any(axis=1))
        return (left + int(columns[0]), bottom + int(rows[0]), left + int(columns[-1]) + 1, bottom + int(rows[-1]) + 1) if len(rows) else None

    def flooded(self, box):
        """What the land in a rectangle is worth"""
        left, bottom, right, top = box
        return self.sums[top, right] - self.sums[bottom, right] - self.sums[top, left] + self.sums[bottom, left]

    def best(self, box, count):
        """(worth of the land it floods, rectangles): at most so many that cover all sea in the box"""
        box = self.around_sea(box)
        if box is None:
            return 0, ()
        if (box, count) in self.known:
            return self.known[box, count]
        found = self.flooded(box), (box,)
        left, bottom, right, top = box
        if count > 1 and found[0]:
            halves = [((left, bottom, x, top), (x, bottom, right, top)) for x in self.cuts[0] if left < x < right]
            halves += [((left, bottom, right, y), (left, y, right, top)) for y in self.cuts[1] if bottom < y < top]
            for one, other in halves:
                for share in range(1, count):
                    a = self.best(one, share)
                    if a[0] >= found[0]:
                        continue
                    b = self.best(other, count - share)
                    if (a[0] + b[0], len(a[1]) + len(b[1])) < (found[0], len(found[1])):
                        found = a[0] + b[0], a[1] + b[1]
        self.known[box, count] = found
        return found


def cells_of_city(areas, floor):
    """The cells that the city's own water.dat reaches into, each with where its sea is and what its land is worth"""
    west, south = (round(s) - SIDE // 2 for s in build.SEA_SPOT[:2])
    low = [(v - g) // CELL for v, g in ((west, GRID_WEST), (south, GRID_SOUTH))]
    high = [min(-(-(v + SIDE - g) // CELL), most) for v, g, most in ((west, GRID_WEST, ACROSS), (south, GRID_SOUTH, DOWN))]
    corner = [GRID_WEST + low[0] * CELL, GRID_SOUTH + low[1] * CELL]
    shape = [(h - l) * CELL for l, h in zip(low, high)]
    sea = np.ones((shape[1], shape[0]), bool)                                        # there is only sea outside of GTA IV's
    sea[south - corner[1]:south - corner[1] + SIDE, west - corner[0]:west - corner[0] + SIDE] = False
    for a, b, c, d in areas:
        sea[b - corner[1]:d - corner[1], a - corner[0]:c - corner[0]] = True
    height = np.full(sea.shape, np.nan, np.float32)
    rows, columns = floor.shape
    x, y = build.GROUND_WEST - corner[0], build.GROUND_NORTH - rows - corner[1]
    from_x, from_y = max(x, 0), max(y, 0)
    to_x, to_y = min(x + columns, sea.shape[1]), min(y + rows, sea.shape[0])
    height[from_y:to_y, from_x:to_x] = floor[::-1][from_y - y:to_y - y, from_x - x:to_x - x]
    worth = np.where((height < LOW) & (height > DEEP), DRY_WORTH, 1)
    cells = [Cell(corner[0] + i, corner[1] + j, sea[j:j + CELL, i:i + CELL], worth[j:j + CELL, i:i + CELL])
             for i in range(0, shape[0], CELL) for j in range(0, shape[1], CELL)]
    return cells, (*corner, corner[0] + shape[0], corner[1] + shape[1])


def spend(cells, room):
    """[rectangles of each cell], with no more than `room` in all: each goes where it keeps the most land dry"""
    whole = 0, 0, CELL, CELL
    chosen = [cell.best(whole, 1) for cell in cells]
    while True:
        left = room - sum(len(c[1]) for c in chosen)
        gains = [((chosen[i][0] - more[0]) / extra, i, more) for i, cell in enumerate(cells) if chosen[i][0]
                 for more in (cell.best(whole, n) for n in range(len(chosen[i][1]) + 1, min(MOST_IN_CELL, len(chosen[i][1]) + left) + 1))
                 if (extra := len(more[1]) - len(chosen[i][1])) > 0]
        if not gains or max(gains)[0] <= 0:
            return chosen
        _, i, more = max(gains)
        chosen[i] = more


def main(water_dat, out, name):
    cells, area = cells_of_city(sea_areas(water_dat), floors(out))
    room = len(cells) + ROOM - USED - SPARE_KEPT
    chosen = spend(cells, room)
    rectangles = [[cell.west + a, cell.south + b, cell.west + c, cell.south + d] for cell, (_, boxes) in zip(cells, chosen) for a, b, c, d in boxes]
    land = low = wet_land = wet_low = 0
    for cell, (_, boxes) in zip(cells, chosen):
        wet = np.zeros_like(cell.sea)
        for left, bottom, right, top in boxes:
            wet[bottom:top, left:right] = True
        assert wet[cell.sea].all()
        is_low = ~cell.sea & (cell.worth == DRY_WORTH)
        land, low = land + int((~cell.sea).sum()), low + int(is_low.sum())
        wet_land, wet_low = wet_land + int((wet & ~cell.sea).sum()), wet_low + int((wet & is_low).sum())
    print('%d rectangles in the place of %d; there is room for %d' % (len(rectangles), len(cells), room))
    print('water under %d of %d ha of land, and over %d of %d m2 of low floors' % (wet_land // 10000, land // 10000, wet_low, low))
    with open(os.path.join(out, 'water.json'), 'w') as f:
        json.dump({'pack': name, 'level': SEA_LEVEL, 'area': area, 'sea': rectangles}, f)


if __name__ == '__main__':
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
