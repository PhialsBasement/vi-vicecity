"""Makes one of the game's own map tiles again with vi_map_tile, and compares the two field by field.

usage: test_map_tile.py TILE.zdd SYSTEM_SIZE      a stock tile, and the size of its system part, both from vicerpf
"""
import struct
import sys

import numpy as np

import rpf9_model
import vi_map_tile

FARTHEST_OFF = 0.02                     # metres; a tile's 1024 m in the 16 bits of a position is 0.016
STOCK_BALLS_OFF = 1                     # metres; how our reading of the game's own balls is known to be right
RAW = {'drawable': (0x70, 0x84), 'kind': (0xB8, 0xC0)}
SHADER_BYTES, LAYOUT_BYTES = (0x30, 0x40), (0xD0, 0x138)


PIECES, PIECE_BYTES, NAME = '/b0/40', 80, '/a8'


def text(data, at):
    return data[at:data.index(b'\0', at)].decode()


def mesh_of(resource, drawable):
    found = rpf9_model.drawable_meshes(resource, drawable)[0]
    return found if hasattr(found, 'positions') else next(m for m in found if hasattr(m, 'positions'))


def normal_words(resource, drawable):
    vertices = resource.deref(resource.deref(resource.deref(resource.deref(resource.deref(resource.deref(drawable + 0x50))) + 8)) + 8)
    layout = resource.deref(vertices + 0x40)
    return np.frombuffer(resource.buffer(vertices), '<u4', resource.u32(layout + 0x138) >> 10, resource.u32(layout + 4 * vi_map_tile.SLOTS[1]))


def fixed_fields(resource, drawable):
    """{name: bytes} of what must be the same whatever the mesh is"""
    data, group = resource.data, resource.deref(drawable + 0x10)
    material = resource.deref(resource.deref(group + 0x10))
    model = resource.deref(resource.deref(resource.deref(drawable + 0x50)))
    geometry = resource.deref(resource.deref(model + 8))
    vertices, index = resource.deref(geometry + 8), resource.deref(resource.deref(geometry + 0x40))
    layout = resource.deref(vertices + 0x40)
    fields = {name: data[drawable + a:drawable + b] for name, (a, b) in RAW.items()}
    fields |= {'shader': data[material:material + 8], 'shader state': data[material + SHADER_BYTES[0]:material + SHADER_BYTES[1]]}
    fields |= {'model': data[model + 0x28:model + 0x35], 'streams': data[layout + LAYOUT_BYTES[0]:layout + LAYOUT_BYTES[1]]}
    fields |= {'vertex use': data[vertices + 0xC:vertices + 0x14], 'index use': data[index + 0xC:index + 0x14]}
    return fields


def cluster_errors(resource, drawable):
    """How far each cluster's points stand out of the ball that its head gives, in metres, and the scales in use"""
    geometry = resource.deref(resource.deref(resource.deref(resource.deref(resource.deref(drawable + 0x50))) + 8))
    data = resource.buffer(resource.deref(resource.deref(geometry + 0x40)))
    positions, count = mesh_of(resource, drawable).positions, struct.unpack_from('<H', data)[0]
    triangles, out, scales = struct.unpack_from('<I', data, 4)[0], [], set()
    list_at = 12 + 16 * count + 4 * triangles
    for i in range(count):
        counts, radius, first, _, place = struct.unpack_from('<HHHHQ', data, 12 + 16 * i)
        scale = place >> 28 & 15
        size = 2.0 ** (scale - 4)
        middle = (np.array([place & 4095, place >> 12 & 4095, place >> 32 & 4095]) - 2048 + 0.5) * size
        mine = np.frombuffer(data, '<u2', (counts & 127) + 1, list_at + 2 * first)
        reach = float(np.frombuffer(struct.pack('<H', radius), '<f2')[0])
        out.append(float(np.linalg.norm(positions[mine] - middle, axis=1).max()) - reach)
        scales.add(scale)
    return max(out), scales


def is_wall(resource, drawable):
    """Which points have a normal on the octahedron"""
    return normal_words(resource, drawable) >= vi_map_tile.ON_OCTAHEDRON


def normals_off(stock, a, ours, b):
    """The most that a normal differs; those that the game has as lying flat must have the same number"""
    old, new, wall = normal_words(stock, a), normal_words(ours, b), is_wall(stock, a)
    if (new[old == vi_map_tile.FLAT_NORMAL] != vi_map_tile.FLAT_NORMAL).any():
        return np.inf
    steep = wall & (new != vi_map_tile.FLAT_NORMAL)
    return np.abs(mesh_of(stock, a).normals[steep, :3] - mesh_of(ours, b).normals[steep, :3]).max(initial=0)


def records(resource):
    """{way to it: (its size, the places in it that point on)} of all records of the system part, by following the pointers from the start. A record ends where the next begins"""
    data, end = resource.data, resource.system_size
    starts = {0} | {to - vi_map_tile.SYSTEM for (to,) in struct.iter_unpack('<Q', data[:end // 8 * 8]) if vi_map_tile.SYSTEM < to < vi_map_tile.SYSTEM + end}
    order = sorted(starts) + [end]
    size_of, found, waiting = {a: b - a for a, b in zip(order, order[1:])}, {}, [('', 0)]
    while waiting:
        way, at = waiting.pop()
        places = [o for o in range(0, size_of[at] - 7, 8) if struct.unpack_from('<Q', data, at + o)[0] - vi_map_tile.SYSTEM in starts - {0}]
        found[way] = size_of[at], places
        waiting += [('%s/%x' % (way, o), struct.unpack_from('<Q', data, at + o)[0] - vi_map_tile.SYSTEM) for o in places]
    return found


def check_records(stock, ours):
    """Each record of the game's must be in ours, with the same pointers and room for as much. Returns how many were compared"""
    theirs, made = records(stock), records(ours)
    for way, (size, places) in theirs.items():
        if way not in made:
            sys.exit('FAIL no record at %s' % way)
        if way.endswith(PIECES):                         # one entry for each piece that a mesh was made of; ours is of one
            size = PIECE_BYTES
        if way.endswith(NAME):                           # as long as the text is, and what is left before the next
            continue
        if made[way][0] < size or made[way][1] != places:
            sys.exit('FAIL the record at %s has %#x bytes and points on at %s, the game\'s %#x and %s' % (way, made[way][0], made[way][1], size, places))
    return len(theirs)


def main(path, system_size):
    with open(path, 'rb') as f:
        stock = rpf9_model.Resource(f.read(), int(system_size))
    drawables = rpf9_model.resource_drawables(stock, 4)
    if not drawables:
        sys.exit('FAIL no models in the stock tile')
    parts = []
    for _, at in drawables:
        mesh = mesh_of(stock, at)
        shade = tuple(int(round(v * 255)) for v in np.asarray(mesh.streams['colour1'])[0])
        parts.append(vi_map_tile.Part(text(stock.data, stock.deref(at + 0xA8)).removesuffix('.#dr'), np.asarray(mesh.positions, np.float64), np.asarray(mesh.triangles), np.where(is_wall(stock, at)[:, None], mesh.normals[:, :3], (0.0, 0.0, 1.0)), shade))
    ours = rpf9_model.Resource(*vi_map_tile.tile_file(parts))
    made = rpf9_model.resource_drawables(ours, 4)
    if [n for n, _ in made] != [n for n, _ in drawables]:
        sys.exit('FAIL other names or another order')
    print('PASS %d records are as large as the game\'s and point to the same' % check_records(stock, ours))
    for (name, a), (_, b), part in zip(drawables, made, parts):
        for field, value in fixed_fields(stock, a).items():
            if fixed_fields(ours, b)[field] != value:
                sys.exit('FAIL %s: %s is %s, the game has %s' % (part.name, field, fixed_fields(ours, b)[field].hex(), value.hex()))
        old, new = mesh_of(stock, a), mesh_of(ours, b)
        if len(old.triangles) != len(new.triangles) or np.abs(old.positions - new.positions).max() > FARTHEST_OFF or normals_off(stock, a, ours, b) > 0.01:
            sys.exit('FAIL %s: other triangles, points or normals' % part.name)
        (stock_out, stock_scales), (out, scales) = cluster_errors(stock, a), cluster_errors(ours, b)
        if out > 0 or stock_out > STOCK_BALLS_OFF:
            sys.exit('FAIL %s: points %.2f m out of our balls, %.2f m out of the game\'s' % (part.name, out, stock_out))
        print('PASS %s: %d triangles; scales of the balls %s, the game\'s %s' % (part.name, len(new.triangles), sorted(scales), sorted(stock_scales)))


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(*sys.argv[1:])
