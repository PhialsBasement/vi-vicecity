"""Makes the tiles of Vice City for the map and the minimap: sea, land, roads and buildings, in the shapes and colours of GTA VI's own.

usage: convert_minimap.py NODES OUT      reads OUT/ground.raw, OUT/earth.raw and OUT/road_floors.txt, writes OUT/minimap/*.zdd, OUT/minimap_sizes.json and OUT/minimap.json
       NODES: a folder with nodes0.nod and on, from paths.img; OUT/minimap.json goes in the loader mod's folder

The game's map is 21 x 24 tiles of 1024 m from a corner in the north-west. The mod adds rows in the north, so that the city is on it. A tile is
named by where it is: minimap_n15e01 has x from 0 to 1024 and y from 14336 to 15360.
Land and buildings are cut out of the heights that convert_collision found, along the line where they reach a level.
"""
import json
import math
import os
import sys

import numpy as np

import build_map_pack as build
import convert_roads
import ground_tiles
import vi_map_tile

TILE, ACROSS = 1024, 21
WEST, ROW_OF_ORIGIN, STOCK_ROW_OF_ORIGIN = -14336, 18, 13             # metres; rows north of 0 with those that the mod adds, and as the game has it
GROUND_WEST, GROUND_NORTH = -3072, 18944                             # metres: the corner of ground.raw
SEA, SHORE = 0.3, 0.5                                                # metres: above it is land
LAND_CELL, BUILDING_CELL = 8, 4                                      # metres
SHALLOWS = 96                                                        # metres that shallow water reaches from the land
BUILDING_LEAST, GROUND_REACH = 4, 256                                # metres over the ground; how far off the ground is looked for round one
EARTH_LEAST = 0.2                                                    # of a cell, for its height to count
LANE, KERB, ROUND_SIDES = 4.2, 1.5, 10                               # metres; corners of the disc where roads meet
SAME_HEIGHT = 0.5                                                    # metres that a flat piece may be off
STREET_STEPS, ROAD_CLEAR = 7, 1.0                                     # points along and across a piece of street; metres of ground below it
ROAD_LOWEST = SHORE + ROAD_CLEAR                                     # metres: land is not drawn lower than the shore
ROAD_LIFT = 0.4                                                      # metres over the ground
WATER_HEIGHT, SHALLOWS_HEIGHT = 0.0, 0.1

# The number of its colour that every kind has in Leonida's tiles.
SHADES = {'water': (40, 0, 0, 40), 'water_shallows': (10, 0, 0, 10), 'terrain': (20, 5, 0, 20), 'routes_ab': (10, 35, 0, 10), 'routes_cd': (10, 35, 0, 10), 'buildings': (0, 5, 0, 0)}
LAYER_OF = {'water': 'water', 'water_shallows': 'water', 'terrain': 'terrain', 'routes_ab': 'routes', 'routes_cd': 'routes', 'buildings': 'buildings'}


def tile_name(column, row):
    """row: counted north from the origin, column: east from it; both from 0, and below it for the other side"""
    north = 'n%02d' % (row + 1) if row >= 0 else 's%02d' % -row
    east = 'e%02d' % (column + 1) if column >= 0 else 'w%02d' % -column
    return 'minimap_%s%s_3d01_%%s_std' % (north, east)


def blurred(values, reach):
    """The mean of the square that reaches so many cells to each side"""
    for axis in (0, 1):
        padded = np.concatenate([np.repeat(values.take([0], axis), reach + 1, axis), values, np.repeat(values.take([-1], axis), reach, axis)], axis).cumsum(axis, dtype=np.float64)
        size, width = values.shape[axis], 2 * reach + 1
        values = (padded.take(range(width, width + size), axis) - padded.take(range(size), axis)) / width
    return values.astype(np.float32)


def spread_out(values, known):
    """The values where they are known, and between them the mean of the nearest"""
    out, filled, reach = np.where(known, values, 0), known.copy(), 1
    while reach <= GROUND_REACH // LAND_CELL:
        weight = blurred(known.astype(np.float32), reach)
        near = ~filled & (weight > 1e-6)
        out[near] = (blurred(np.where(known, values, 0), reach) / np.maximum(weight, 1e-6))[near]
        filled |= near
        reach *= 2
    return out


def in_cells(values, cell, pick):
    rows, columns = values.shape[0] // cell, values.shape[1] // cell
    return pick(values[:rows * cell, :columns * cell].reshape(rows, cell, columns, cell), axis=(1, 3))


class Field:
    """Heights at the corners of a grid whose lines fall on those of the tiles"""

    def __init__(self, values, cell):
        self.cell = cell
        corners = np.pad(values, 1, mode='edge')
        self.values = (corners[1:, 1:] + corners[:-1, 1:] + corners[1:, :-1] + corners[:-1, :-1]) / 4

    def of_tile(self, west, north):
        across, first_row, first_column = TILE // self.cell, int(GROUND_NORTH - north) // self.cell, int(west - GROUND_WEST) // self.cell
        rows, columns = (np.clip(np.arange(first, first + across + 1), 0, size - 1) for first, size in zip((first_row, first_column), self.values.shape))
        return self.values[np.ix_(rows, columns)]


def rectangles(cells, heights):
    """[(row, column, rows, columns)] that cover the cells, each as large as its flat ground lets it be"""
    left = cells.copy()
    found = []
    for r, c in zip(*(a.tolist() for a in np.nonzero(cells))):
        if not left[r, c]:
            continue
        level = heights[r, c]
        if np.abs(heights[r:r + 2, c:c + 2] - level).max() > SAME_HEIGHT:
            left[r, c] = False
            found.append((r, c, 1, 1))
            continue
        right = 1
        while c + right < left.shape[1] and left[r, c + right] and np.abs(heights[r:r + 2, c + right + 1] - level).max() <= SAME_HEIGHT:
            right += 1
        down = 1
        while r + down < left.shape[0] and left[r + down, c:c + right].all() and np.abs(heights[r + down + 1, c:c + right + 1] - level).max() <= SAME_HEIGHT:
            down += 1
        left[r:r + down, c:c + right] = False
        found.append((r, c, down, right))
    return found


def cut_out(level_of, heights, cell, west, north):
    """(positions, triangles, edges) of where the level is above 0, cut along the line where it is 0. edges: pairs of points on that line, the inside to the left"""
    points, number, triangles, edges = [], {}, [], []
    level_of = np.where(level_of == 0, 1e-6, level_of)

    def corner(r, c):
        if (r, c) not in number:
            number[r, c] = len(points)
            points.append((west + c * cell, north - r * cell, heights[r, c]))
        return number[r, c]

    def crossing(a, b):
        key = (min(a, b), max(a, b))
        if key not in number:
            (r0, c0), (r1, c1) = key
            share = level_of[r0, c0] / (level_of[r0, c0] - level_of[r1, c1])
            inner = heights[r0, c0] if level_of[r0, c0] > 0 else heights[r1, c1]
            number[key] = len(points)
            points.append((west + (c0 + (c1 - c0) * share) * cell, north - (r0 + (r1 - r0) * share) * cell, inner))
        return number[key]

    def whole(cells):
        """Two triangles for each rectangle of cells that lie inside and as high as each other"""
        for r, c, down, right in rectangles(cells, heights):
            a, b, d, e = corner(r, c), corner(r + down, c), corner(r + down, c + right), corner(r, c + right)
            triangles.extend(((a, b, d), (a, d, e)))

    inside = level_of > 0
    count = inside[:-1, :-1].astype(int) + inside[1:, :-1] + inside[:-1, 1:] + inside[1:, 1:]
    whole(count == 4)
    for r, c in zip(*(a.tolist() for a in np.nonzero((count > 0) & (count < 4)))):
        for three in (((r, c), (r + 1, c), (r + 1, c + 1)), ((r, c), (r + 1, c + 1), (r, c + 1))):       # both turn left, seen from above
            shape, line = [], []
            for a, b in zip(three, three[1:] + three[:1]):
                if inside[a]:
                    shape.append(corner(*a))
                if inside[a] != inside[b]:
                    shape.append(crossing(a, b))
                    line.append((bool(inside[a]), shape[-1]))
            triangles += [(shape[0], shape[i], shape[i + 1]) for i in range(1, len(shape) - 1)]
            if line:
                edges.append((dict(line)[True], dict(line)[False]))
    return np.array(points, float).reshape(-1, 3), np.array(triangles, int).reshape(-1, 3), edges


def merged(positions, triangles, normals):
    """Without the triangles that have no surface"""
    p = positions[triangles]
    good = np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1) > 1e-4
    used, back = np.unique(triangles[good], return_inverse=True)
    return positions[used], back.reshape(-1, 3), normals[used]


def part(kind, positions, triangles, normals=None):
    if normals is None:
        normals = np.tile((0.0, 0.0, 1.0), (len(positions), 1))
    positions, triangles, normals = merged(positions, triangles, normals)
    return vi_map_tile.Part('maptile_3d01_%s_std' % kind, positions, triangles, normals, SHADES[kind]) if len(triangles) else None


def square(west, north, height):
    return np.array([(west, north - TILE, height), (west + TILE, north - TILE, height), (west + TILE, north, height), (west, north, height)], float), np.array([(0, 1, 2), (0, 2, 3)])


def with_walls(positions, triangles, edges, floors):
    """The roofs, and a wall under each edge, with points of its own for its normal"""
    points, faces, normals = [positions], [triangles], [np.tile((0.0, 0.0, 1.0), (len(positions), 1))]
    at = len(positions)
    for a, b in edges:
        p, q = positions[a], positions[b]
        along = q - p
        length = math.hypot(along[0], along[1])
        if length < 1e-3:
            continue
        low = floors(p, q)
        points.append(np.array([(p[0], p[1], low), (q[0], q[1], low), q, p])), faces.append(np.array([(at, at + 1, at + 2), (at, at + 2, at + 3)]))
        normals.append(np.tile((along[1] / length, -along[0] / length, 0.0), (4, 1)))
        at += 4
    return np.concatenate(points), np.concatenate(faces), np.concatenate(normals)


class City:
    def __init__(self, nodes_folder, out):
        raw = np.fromfile(os.path.join(out, 'ground.raw'), '<u2').reshape(ground_tiles.DOWN * ground_tiles.TILE, -1).astype(np.float32) * (1600 / 65535) - 800
        surface = np.where(raw > SEA, raw, 0)
        earth = (np.fromfile(os.path.join(out, 'earth.raw'), np.uint8).reshape(raw.shape) > 0) & (raw > SEA)
        amount = in_cells(earth.astype(np.float32), LAND_CELL, np.mean)
        height = in_cells(np.where(earth, raw, 0), LAND_CELL, np.mean) / np.maximum(amount, 1e-6)
        ground = blurred(spread_out(height, amount > EARTH_LEAST), 1)
        share = blurred(in_cells((raw > SEA).astype(np.float32), LAND_CELL, np.mean), 1)
        self.land, self.ground = Field(share - 0.5, LAND_CELL), Field(ground, LAND_CELL)
        self.shallows = Field(blurred(share, SHALLOWS // LAND_CELL) - 0.02, LAND_CELL)
        fine = in_cells(surface, BUILDING_CELL, np.median)
        times = LAND_CELL // BUILDING_CELL
        under = ground.repeat(times, 0).repeat(times, 1)
        self.over = Field(np.clip(fine - under, 0, 2 * BUILDING_LEAST) - BUILDING_LEAST, BUILDING_CELL)
        self.roofs, self.under = Field(fine, BUILDING_CELL), Field(under, BUILDING_CELL)
        self.nodes = convert_roads.city_roads(nodes_folder, out)[0]
        self.streets = {kind: self.roads(kind) for kind in ('routes_ab', 'routes_cd')}
        self.press_ground()

    def press_ground(self):
        """Lowers the ground under the streets, which it would hide where it is a slope"""
        lowest = np.full(self.ground.values.shape, np.inf, np.float32)
        steps = np.linspace(0, 1, STREET_STEPS)
        for corners, _ in (piece for pieces in self.streets.values() for piece in pieces):
            if len(corners) == ROUND_SIDES:
                points = (corners.mean(axis=0) + (corners - corners.mean(axis=0)) * steps[:, None, None]).reshape(-1, 3)
            else:
                a, b, c, d = corners
                points = np.array([(a * (1 - u) + b * u) * (1 - v) + (d * (1 - u) + c * u) * v for u in steps for v in steps])
            rows, columns = ((GROUND_NORTH - points[:, 1]) / LAND_CELL).astype(int), ((points[:, 0] - GROUND_WEST) / LAND_CELL).astype(int)
            for down, right in ((0, 0), (0, 1), (1, 0), (1, 1)):
                np.minimum.at(lowest, (rows + down, columns + right), points[:, 2] - ROAD_CLEAR)
        self.ground.values = np.minimum(self.ground.values, lowest)

    def roads(self, kind):
        """[(positions, triangles)] of the links, and of a disc on each node"""
        pieces = []
        for a, node in self.nodes.items():
            widest = 0
            for b, (there, back) in node.links.items():
                if node.side and self.nodes[b].side:                         # a yard, a car park or a track on the beach
                    continue
                half = (max(1, there + back) * LANE) / 2 + KERB
                wide = max(there, back) > 1
                if ('routes_ab' if wide else 'routes_cd') != kind:
                    continue
                widest = max(widest, half)
                if b < a:
                    continue
                p, q = np.array(node.position), np.array(self.nodes[b].position)
                length = math.hypot(*(q - p)[:2])
                if length < 0.1:
                    continue
                side = np.array([-(q - p)[1], (q - p)[0], 0]) / length * half
                pieces.append((over_ground(np.array([p - side, q - side, q + side, p + side])), np.array([(0, 1, 2), (0, 2, 3)])))
            if widest:
                turns = [2 * math.pi * i / ROUND_SIDES for i in range(ROUND_SIDES)]
                disc = np.array([(widest * math.cos(t), widest * math.sin(t), 0) for t in turns]) + node.position
                pieces.append((over_ground(disc), np.array([(0, i, i + 1) for i in range(1, ROUND_SIDES - 1)])))
        return pieces


def over_ground(corners):
    """A piece of street a little over its floor, and never under the lowest land"""
    return np.column_stack([corners[:, :2], np.maximum(corners[:, 2] + ROAD_LIFT, ROAD_LOWEST)])


def road_part(kind, pieces, west, north):
    """Those whose middle is on the tile; a road that crosses its edge reaches a little over it"""
    mine = [(p, t) for p, t in pieces if west <= p[:, 0].mean() < west + TILE and north - TILE <= p[:, 1].mean() < north]
    if not mine:
        return None
    starts = np.cumsum([0] + [len(p) for p, _ in mine])
    return part(kind, np.concatenate([p for p, _ in mine]), np.concatenate([t + s for (_, t), s in zip(mine, starts)]))


def building_part(city, west, north):
    roofs, under = city.roofs.of_tile(west, north), city.under.of_tile(west, north)
    positions, triangles, edges = cut_out(city.over.of_tile(west, north), roofs, BUILDING_CELL, west, north)

    def floor(p, q):
        c, r = (int(np.clip(v, 0, TILE // BUILDING_CELL)) for v in ((p[0] - west) / BUILDING_CELL, (north - p[1]) / BUILDING_CELL))
        return min(float(under[r, c]), p[2], q[2])
    return part('buildings', *with_walls(positions, triangles, edges, floor)) if len(triangles) else None


def parts_of_tile(city, roads, west, north):
    parts = [part('water', *square(west, north, WATER_HEIGHT))]
    if not (GROUND_WEST <= west < -GROUND_WEST and GROUND_NORTH - ground_tiles.DOWN * ground_tiles.TILE <= north - TILE):
        return parts
    land, ground = city.land.of_tile(west, north), city.ground.of_tile(west, north)
    shallow = city.shallows.of_tile(west, north)
    parts.append(part('water_shallows', *cut_out(shallow, np.full_like(shallow, SHALLOWS_HEIGHT), LAND_CELL, west, north)[:2]))
    parts.append(part('terrain', *cut_out(land, np.maximum(ground, SHORE), LAND_CELL, west, north)[:2]))
    parts += [road_part(kind, pieces, west, north) for kind, pieces in roads.items()]
    parts.append(building_part(city, west, north))
    return [p for p in parts if p]


def main(nodes_folder, out):
    folder = os.path.join(out, 'minimap')
    os.makedirs(folder, exist_ok=True)
    for old in os.listdir(folder):
        os.remove(os.path.join(folder, old))
    city, sizes, totals = City(nodes_folder, out), {}, {}
    roads = city.streets
    for row in range(STOCK_ROW_OF_ORIGIN, ROW_OF_ORIGIN):                    # the tiles north of the game's own
        for column in range(WEST // TILE, WEST // TILE + ACROSS):
            layers = {}
            for made in parts_of_tile(city, roads, column * TILE, (row + 1) * TILE):
                kind = made.name.removeprefix('maptile_3d01_').removesuffix('_std')
                layers.setdefault(LAYER_OF[kind], []).append(made)
                count, most = totals.get(kind, (0, 0))
                totals[kind] = count + len(made.triangles), max(most, len(made.triangles))
            for layer, parts in layers.items():
                file = tile_name(column, row) % layer + '.zdd'
                data, sizes[file] = vi_map_tile.tile_file(parts)
                with open(os.path.join(folder, file), 'wb') as f:
                    f.write(data)
    with open(os.path.join(out, 'minimap_sizes.json'), 'w') as f:
        json.dump(sizes, f)
    with open(os.path.join(out, 'minimap.json'), 'w') as f:
        json.dump({'pack': 'vicecity_map', 'north': ROW_OF_ORIGIN}, f)
    for kind, (count, most) in totals.items():
        print('%-16s %8d triangles, at most %d on a tile' % (kind, count, most))
    print('%d tiles' % len(sizes))


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(*sys.argv[1:])
