"""Finds fields of our models that the game's own never have like that.

usage: check_model_fields.py STOCK_FOLDER OUR_FOLDER      each a folder of .zdr; only the materials that we use are looked at
For each structure it takes the 4-byte words that hold one value in every model of the game, and lists those that ours have otherwise.
"""
import collections
import glob
import os
import struct
import sys

MATERIALS = {0xBCF03FC1: 'surface', 0xE0B4C573: 'decal'}
SYSTEM, GRAPHICS = 0x5, 0x6
ENOUGH = 200                   # structures of the game's to have seen before a word counts as always the same
POINTER = 'a pointer'
# Ours on purpose: no turned boxes round the parts, which are optional; and collision in the models of a state of the city.
OURS = {('drawable', 0xB0), ('drawable', 0xC8)}
SIZES = {'drawable': 0xE0, 'shader group': 0x40, 'surface shader': 0x40, 'decal shader': 0x40, 'texture': 0x50, 'surface settings': 0x108, 'decal settings': 0x118, 'surface parameters': 0x1C0, 'decal parameters': 0x1B0, 'level': 0x10, 'model': 0x40, 'geometry': 0x50,
         'vertex buffer': 0x50, 'buffer view': 0x20, 'layout': 0x140, 'clusters': 0x20, 'cluster buffer': 0x50}


def structures(data):
    """(kind, offset) of each part of a model that belongs to our materials."""
    def u(form, at):
        return struct.unpack_from('<' + form, data, at)[0]

    def follow(at):
        return u('Q', at) - 0x50000000

    group, level = follow(0x10), follow(0x50)
    shaders = [follow(follow(group + 0x10) + 8 * i) for i in range(u('H', group + 0x18))]
    for s in shaders:
        name = MATERIALS.get(u('I', s))
        if not name:
            continue
        yield name + ' shader', s
        yield name + ' settings', follow(s + 8)
        yield name + ' parameters', follow(s + 0x20)
        for k in range(6):
            if u('Q', follow(s + 0x10) + 8 * k):
                yield 'texture', follow(follow(s + 0x10) + 8 * k)
    if not all(u('I', s) in MATERIALS for s in shaders):
        return
    yield 'drawable', 0
    yield 'shader group', group
    yield 'level', level
    for m in range(u('H', level + 8)):
        model = follow(follow(level) + 8 * m)
        yield 'model', model
        for k in range(u('H', model + 0x10)):
            geometry = follow(follow(model + 8) + 8 * k)
            vertices, clusters = follow(geometry + 8), follow(geometry + 0x40)
            yield 'geometry', geometry
            yield 'vertex buffer', vertices
            yield 'buffer view', follow(vertices + 0x28)
            yield 'layout', follow(vertices + 0x40)
            yield 'clusters', clusters
            yield 'cluster buffer', follow(clusters)
            yield 'buffer view', follow(follow(clusters) + 0x28)


def words(data, kind, at):
    size = SIZES[kind]
    for o in range(0, size, 4):
        value = struct.unpack_from('<I', data, at + o)[0]
        if o % 8 == 0 and value >> 28 in (SYSTEM, GRAPHICS) and struct.unpack_from('<I', data, at + o + 4)[0] == 0:
            value = POINTER
        yield o, value


def values_of(folder):
    """{(kind, offset): Counter of values}"""
    seen = collections.defaultdict(collections.Counter)
    for path in glob.glob(os.path.join(folder, '**', '*.zdr'), recursive=True):
        with open(path, 'rb') as f:
            data = f.read()
        for kind, at in structures(data):
            for offset, value in words(data, kind, at):
                seen[kind, offset][value] += 1
    return seen


def shown(value):
    return value if value == POINTER else hex(value)


def main(stock_folder, our_folder):
    stock, ours = values_of(stock_folder), values_of(our_folder)
    checked = wrong = 0
    for key, values in sorted(stock.items()):
        if key in OURS or len(values) != 1 or sum(values.values()) < ENOUGH:
            continue
        checked += 1
        usual = next(iter(values))
        other = {v: n for v, n in ours[key].items() if v != usual}
        if other:
            wrong += 1
            print('%s +0x%X: always %s in the game (%d), ours %s' % (*key, shown(usual), values[usual], ', '.join('%s (%d)' % (shown(v), n) for v, n in list(other.items())[:3])))
    print('%d words that are always the same in the game; ours differ in %d' % (checked, wrong))
    return 1 if wrong else 0


if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    raise SystemExit(main(*sys.argv[1:]))
