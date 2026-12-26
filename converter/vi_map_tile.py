"""Writes tiles of GTA VI's map: dictionaries of models (.zdd) with positions in the world, a normal, and two colours a point.

The layout is that of the game's own tiles (levels/americas/map/minimap); test_map_tile.py makes one of those again and compares.
"""
import math
import struct
from dataclasses import dataclass

import numpy as np

from rpf9_rename import joaat

SYSTEM, GRAPHICS, PAGE = 0x50000000, 0x60000000, 0x10000
FARTHEST = 9998.0
SHADER = 0x3D88F3F5
SHADER_KIND = 0x6D657461
VIEW_WORDS = 0xFFFFFFFFFFFF0214
VERTEX_HEADER, STREAM_SIZES = 0x80, (8, 4, 4, 4)
SLOTS, FORMATS = (0, 4, 24, 25), (0x10, 0x29, 0x1C, 0x1C)              # position, normal, colour, the number of its colour in the map's settings
HOLDS, HEADER_WORDS = (0x42, 0x21, 0x26, 0x26), (0, 2, 1, 12)
MOST_VERTICES, MOST_CLUSTERS, CLUSTER = 65535, 2047, 128
AXES_BY_NARROW = ((2, 1, 0), (2, 0, 1), (0, 1, 2))
MOST = (0xFFFFFF, 0xFFFFFF, 0xFFFF)
CELL_ZERO, CELL_STEP_ZERO, NO_CONE = 2048, 4, 0x7DF7C
FLAT, FLAT_NORMAL, ON_OCTAHEDRON = 0.999, np.uint32(0x20408080), np.uint32(0x80000000)
NOT_TURNED = struct.pack('<12f', 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0)               # the axes of a piece's box


@dataclass
class Part:
    """One model of a tile. shade: the four bytes that choose its colour"""
    name: str
    positions: np.ndarray
    triangles: np.ndarray
    normals: np.ndarray
    shade: tuple


class Block:
    """A part of the file: no piece may lie across the start of the last page"""

    def __init__(self):
        self.data, self.across = bytearray(), 0

    def add(self, content):
        size, at = len(content), (len(self.data) + 15) & ~15
        if size <= PAGE and at // PAGE != (at + size - 1) // PAGE:
            at = -(-at // PAGE) * PAGE
        last = (at + size - 1) // PAGE * PAGE
        if last > at:
            self.across = last
        self.data += bytes(at - len(self.data)) + content
        self.data += bytes(-len(self.data) % 16)
        return at

    def room(self, size):
        return self.add(bytes(size))

    def put(self, at, form, *values):
        struct.pack_into('<' + form, self.data, at, *values)

    def point(self, at, to):
        self.put(at, 'Q', SYSTEM + to)

    def close(self):
        edge = len(self.data) // PAGE * PAGE
        if edge and self.across >= edge and len(self.data) != edge:
            self.data += bytes(-len(self.data) % PAGE)

    def pieces(self):
        return (len(self.data) >= PAGE) + (len(self.data) % PAGE != 0)


def pack_normals(normals):
    """On an octahedron, 10 bits each; the game has one number for all that lies flat"""
    n = normals / np.abs(normals).sum(axis=1, keepdims=True)
    sign = np.where(n < 0, -1.0, 1.0)
    folded = np.where(n[:, 2:] < 0, (1 - np.abs(n[:, 1::-1])) * sign[:, :2], n[:, :2])
    u, v = np.rint((folded.T + 1) / 2 * 1023).astype(np.uint32)
    return np.where(normals[:, 2] > FLAT, FLAT_NORMAL, u | v << 10 | ON_OCTAHEDRON)


def half_up(value):
    """The bits of a half float that is not below the value"""
    half = np.float16(value)
    return int(half.view(np.uint16)) + 1


def sphere(points):
    """The radius and the packed middle of the ball round a cluster, in cells of a size that reaches the place"""
    middle = (points.min(axis=0) + points.max(axis=0)) / 2
    scale = next(s for s in range(16) if (np.abs(middle) < (CELL_ZERO - 1) * 2.0 ** (s - CELL_STEP_ZERO)).all())
    size = 2.0 ** (scale - CELL_STEP_ZERO)
    cells = np.floor(middle / size).astype(int) + CELL_ZERO
    radius = float(np.linalg.norm(points - (cells - CELL_ZERO + 0.5) * size, axis=1).max())
    return half_up(radius * 1.001 + 0.001), int(cells[0]) | int(cells[1]) << 12 | scale << 28 | int(cells[2]) << 32 | NO_CONE << 44


def in_order(positions, triangles):
    """Triangles along a curve that fills the plane, so that a cluster's are near each other"""
    middle = positions[triangles].mean(axis=1)[:, :2]
    span = np.maximum(np.ptp(middle, axis=0), 1e-6)
    cells = ((middle - middle.min(axis=0)) / span * 1023).astype(np.uint32)
    key = sum((cells[:, a] >> bit & 1) << (2 * bit + a) for bit in range(10) for a in range(2))
    return triangles[np.argsort(key, kind='stable')]


def clusters(positions, triangles):
    """(the index buffer, how many clusters, how many references)"""
    heads, packed, references = [], [], []
    local, first_triangle = {}, 0

    def finish():
        mine = list(local)
        radius, place = sphere(positions[mine])
        heads.append(struct.pack('<HHHHQ', (len(packed) - first_triangle - 1) << 7 | (len(mine) - 1), radius, len(references) & 0xFFFF, first_triangle & 0xFFFF, place))
        references.extend(mine)

    for corners in triangles.tolist():
        fresh = sum(v not in local for v in corners)
        if len(packed) - first_triangle == CLUSTER or len(local) + fresh > CLUSTER:
            finish()
            local, first_triangle = {}, len(packed)
        a, b, c = (local.setdefault(v, len(local)) for v in corners)
        packed.append(a | b << 7 | c << 14 | (len(heads) & 2047) << 21)
    finish()
    if len(heads) > MOST_CLUSTERS:
        raise ValueError('%d clusters in one model' % len(heads))
    data = struct.pack('<3I', 0x80000000 | len(heads), len(packed), len(references)) + b''.join(heads)
    data += np.array(packed, '<u4').tobytes() + np.array(references, '<u2').tobytes()
    return data + bytes(-len(data) % 16), len(heads), len(references)


def vertex_buffer(part):
    low, high, count = part.positions.min(axis=0), part.positions.max(axis=0), len(part.positions)
    narrow = int(np.argmin(high - low))
    axes = AXES_BY_NARROW[narrow]
    origin = [float(low[a]) for a in axes]
    step = [float(high[a] - low[a]) / most if high[a] > low[a] else 1e-9 for a, most in zip(axes, MOST)]
    f = [np.clip(np.rint((part.positions[:, a] - o) / s), 0, most).astype(np.uint64) for a, o, s, most in zip(axes, origin, step, MOST)]
    eight, high_shift, narrow_shift = np.uint64(8), np.uint64(32), np.uint64(48)
    packed = f[0] << eight | f[1] & np.uint64(0xFF) | (f[1] >> eight) << high_shift | f[2] << narrow_shift
    header, offset = bytearray(VERTEX_HEADER), VERTEX_HEADER
    for size, holds, word in zip(STREAM_SIZES, HOLDS, HEADER_WORDS):
        struct.pack_into('<I', header, 4 * word, offset << 7 | holds)
        offset += size * count
    struct.pack_into('<I', header, 92, 4 << 7)
    struct.pack_into('<3fI3ff', header, 0x60, *origin, narrow, *step, 4.0)
    return bytes(header) + packed.astype('<u8').tobytes() + pack_normals(part.normals).astype('<u4').tobytes() + b'\xFF' * (4 * count) + bytes(part.shade) * count


def add_buffer(system, graphics, data, unit, use):
    view = system.room(0x20)
    system.put(view + 0x10, 'Q', VIEW_WORDS)
    buffer = system.room(0x50)
    system.put(buffer + 8, 'III', len(data) // 4, unit, use)
    system.put(buffer + 0x18, 'Q', GRAPHICS + graphics.add(data))
    system.point(buffer + 0x28, view)
    return buffer


def add_layout(system, count):
    offsets, sizes, formats, offset = [VERTEX_HEADER] * 52, bytearray(52), bytearray(52), VERTEX_HEADER
    for slot, size, form in zip(SLOTS, STREAM_SIZES, FORMATS):
        offsets[slot], sizes[slot], formats[slot] = offset, size, form
        offset += size * count
    return system.add(struct.pack('<52I', *offsets) + bytes(sizes) + bytes(formats) + struct.pack('<II', count << 10 | sum(STREAM_SIZES) // 4 << 4 | 1, 0))


def add_list(system, at, targets):
    entries = system.add(struct.pack('<%dQ' % len(targets), *(SYSTEM + t for t in targets)))
    system.point(at, entries)
    system.put(at + 8, 'HH', len(targets), len(targets))


def add_shader(system):
    material, parameters, use = system.room(0x40), system.room(0x20), system.add(struct.pack('<II', 0, 0x08000000))
    system.put(material, 'II', SHADER, SHADER_KIND)
    system.point(material + 8, parameters), system.point(material + 0x20, use)
    system.put(material + 0x38, 'II', 0x200000, 0xFF01)
    group = system.room(0x40)
    add_list(system, group + 0x10, [material])
    return group


def add_model(system, graphics, part, box):
    data, cluster_count, reference_count = clusters(part.positions, in_order(part.positions, part.triangles))
    vertices = add_buffer(system, graphics, vertex_buffer(part), 0x00090004, 0x1601)
    system.point(vertices + 0x40, add_layout(system, len(part.positions)))
    index = system.room(0x20)
    system.point(index, add_buffer(system, graphics, data, 0x00080004, 0x1380))
    system.put(index + 8, 'HHI', cluster_count, len(part.triangles) & 0xFFFF, reference_count << 8)
    geometry, model = system.room(0x50), system.room(0x40)
    system.point(geometry + 8, vertices), system.point(geometry + 0x40, index)
    add_list(system, model + 8, [geometry])
    system.put(model + 0x14, 'I', 0x10000), system.point(model + 0x18, system.add(box)), system.point(model + 0x20, system.room(2))
    system.put(model + 0x30, 'II', 0x2400, 0x000102FF)
    return model


def add_extra(system, low, high):
    """What every model of a tile has beside its meshes: the pieces that each mesh was made of, with their boxes. Ours is of one"""
    extra = system.room(0x70)
    system.point(extra, system.room(16)), system.put(extra + 8, 'HH', 4, 4)
    for at in (0x10, 0x20, 0x30):
        system.point(extra + at, system.add(struct.pack('<I', 0x10000))), system.put(extra + at + 8, 'HH', 1, 1)
    system.point(extra + 0x40, system.add(struct.pack('<8f', *low, 0, *high, 0) + NOT_TURNED)), system.put(extra + 0x48, 'HH', 1, 1)
    return extra


def add_drawable(system, graphics, part):
    low, high = part.positions.min(axis=0), part.positions.max(axis=0)
    drawable = system.room(0xE0)
    box = struct.pack('<8f', *low, low[0], *high, high[0])
    system.point(drawable + 0x10, add_shader(system))
    system.put(drawable + 0x20, '12f', *((low + high) / 2), float(np.linalg.norm(high - low)) / 2, *low, 0, *high, 0)
    levels = system.room(0x10)
    add_list(system, levels, [add_model(system, graphics, part, box)]), system.point(drawable + 0x50, levels)
    system.put(drawable + 0x70, '4fI', *[FARTHEST] * 4, 0xFF01)
    system.point(drawable + 0xA8, system.add(part.name.encode() + b'.#dr\0')), system.point(drawable + 0xB0, add_extra(system, low, high)), system.put(drawable + 0xB8, 'I', 0x103)
    return drawable


def tile_file(parts):
    """(the file, the size of its system part)"""
    system, graphics = Block(), Block()
    system.room(0x40)
    parts = sorted(parts, key=lambda part: joaat(part.name))
    for part in parts:
        if not 0 < len(part.positions) <= MOST_VERTICES or not np.isfinite(part.positions).all():
            raise ValueError('%s has %d points, or some that are no numbers' % (part.name, len(part.positions)))
    drawables = [add_drawable(system, graphics, part) for part in parts]
    names = system.add(struct.pack('<%dI' % len(parts), *(joaat(part.name) for part in parts)))
    system.put(0x18, 'I', 1), system.point(0x20, names), system.put(0x28, 'HH', len(parts), len(parts))
    add_list(system, 0x30, drawables)
    pages = system.room(0x30)
    system.point(8, pages)
    graphics.close()
    system.put(pages + 8, 'BB', system.pieces(), graphics.pieces())
    return bytes(system.data + graphics.data), len(system.data)
