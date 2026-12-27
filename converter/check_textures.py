"""Checks a texture store against the originals, with other code than what wrote it, and its forms against the game's own.

usage: check_textures.py UNPACKED OUT NAME [EVERY]     looks at one texture in EVERY (default 40); needs RPF9_GAME
"""
import collections
import glob
import os
import struct
import sys
import zlib

import numpy as np

sys.path.insert(0, os.path.join(os.environ['OPENVI'], 'openvi'))
import rpf9_texture

PAGE = 0x1000
# Bytes of an element by DXGI format: DXT1, DXT3, DXT5 and BGRA8, each plain and as colour.
BYTES = {71: 8, 72: 8, 74: 16, 75: 16, 77: 16, 78: 16, 87: 4, 91: 4}
FOURCC = {b'DXT1': 8, b'DXT3': 16, b'DXT5': 16}
LARGE = {8: 'x0 y0 x1 x2 y1 y2 x3 y3 x4 y4 x5 y5 x6', 16: 'x0 y0 x1 y1 y2 x2 y3 x3 y4 x4 y5 x5'}


class Store:
    def __init__(self, path):
        self.file = open(path, 'rb')
        head = self.file.read(16)
        assert head[:4] == b'RDS5'
        self.words = np.frombuffer(self.file.read(8 * struct.unpack_from('<I', head, 4)[0]), '<u8')
        self.pages = ((self.words >> np.uint64(30)) & np.uint64(0x3FFFFF)).astype(np.int64)
        self.offsets = ((self.words & np.uint64(0xFFFFFF)) << np.uint64(8)).astype(np.int64)
        assert (np.diff(self.pages[1:]) > 0).all() and (np.diff(self.offsets) > 0).all()
        self.file.seek(int(self.offsets[0]))
        magic, _, count, _ = struct.unpack('<4s3I', self.file.read(16))
        assert magic == b'ETPF'
        self.descriptors = np.frombuffer(self.file.read(16 * count), '<u4').reshape(-1, 4)
        self.keys = np.frombuffer(self.file.read(8 * count), '<u8')
        assert (np.diff(self.keys.astype(object)) > 0).all()

    def pieces(self, page, count):
        first = int(np.searchsorted(self.pages[1:], page)) + 1
        assert self.pages[first] == page
        for k in range(first, first + count):
            word = int(self.words[k])
            self.file.seek(int(self.offsets[k]))
            stored = self.file.read(int(self.offsets[k + 1] - self.offsets[k]) - (word >> 52))
            assert word >> 26 & 15 == 8
            data = zlib.decompress(stored)
            assert len(data) == (self.pages[k + 1] - self.pages[k]) * PAGE
            yield data


def form(d):
    """What a descriptor says but for its page and which of the two kinds of the format it has."""
    dxgi = int(d[1]) >> 3 & 0x7F
    return (int(d[0]), int(d[1]) & ~0x3F8 | BYTES[dxgi] << 16, int(d[2]) >> 21, int(d[3]))


def swizzle(size, large):
    s = rpf9_texture.Swizzle(size)
    if not large:
        return s
    bits = LARGE[size].split()
    index = np.arange(1 << len(bits))
    s.block_log2, s.coord = 16, {axis: np.zeros_like(index) for axis in 'xyz'}
    for i, name in enumerate(bits):
        s.coord[name[0]] |= ((index >> i) & 1) << int(name[1:])
    s.block = tuple(1 << sum(b[0] == axis for b in bits) for axis in 'xyz')
    return s


def originals(path):
    raw = open(path, 'rb').read()
    flags = struct.unpack_from('<I', raw, 8)[0]
    system = (flags & 0x7FF) << ((flags >> 11 & 15) + 8)
    d = zlib.decompress(raw[12:])
    at = lambda p: (p & 0xFFFFFFF) + (system if p >> 28 == 6 else 0)
    u32 = lambda a: struct.unpack_from('<I', d, a)[0]
    out = {}
    for i in range(struct.unpack_from('<H', d, 0x1C)[0]):
        t = at(u32(at(u32(0x18)) + 4 * i))
        name = d[at(u32(t + 0x14)):at(u32(t + 0x14)) + 256].split(b'\0')[0]
        name = name.decode('latin1').removeprefix('pack:/').removesuffix('.dds').lower()[:63]
        out.setdefault(name, (*struct.unpack_from('<2H', d, t + 0x1C), d[t + 0x20:t + 0x24], d[t + 0x27], d, at(u32(t + 0x48))))
    return out


def same_pixels(store, d, source):
    width, height, fourcc, levels, data, at = source
    size = FOURCC[fourcc]
    assert ((int(d[0]) & 0x3FFF) + 1, (int(d[0]) >> 14 & 0x3FFF) + 1) == (width, height)
    own, rest = int(d[1]) & 7, int(d[0]) >> 28
    assert own + rest == levels
    raw = b''.join(store.pieces(int(d[2]) & 0x1FFFFF, own + (rest > 0)))
    s = swizzle(size, not int(d[1]) >> 24 & 15)
    placed, _ = s.layout(-(-width // 4), -(-height // 4), 1, levels)
    for level in placed:
        got = s.read_slab(raw[level.offset:], level)[0].tobytes()
        if got != data[at:at + len(got)]:
            return False
        at += len(got)
    return True


def main(unpacked, out, name, every):
    store = Store(os.path.join(out, name + '.ttpf'))
    by_key = {int(k): d for k, d in zip(store.keys, store.descriptors)}
    wanted = [line.rstrip('\n').split('\t') for line in open(os.path.join(out, 'textures.tsv'))]
    are_there = set(by_key) == {int(w[0], 16) for w in wanted}
    print('%d textures in the store of %d wanted' % (len(by_key), len(wanted)))
    wanted = [w for w in wanted if w[3] != 'g']            # those of light are made from the originals, and differ
    looked = wrong = 0
    for key, dictionary, texture, _ in wanted[::every]:
        source = originals(os.path.join(unpacked, 'wtd', dictionary + '.wtd'))[texture]
        if source[2] not in FOURCC:
            continue
        looked += 1
        if not same_pixels(store, by_key[int(key, 16)], source):
            wrong += 1
            print('other pixels in', dictionary, texture)
    print('%d compared, %d wrong' % (looked, wrong))
    stock = collections.Counter()
    for path in glob.glob(os.environ['RPF9_GAME'] + '/data/ttdb/**/*.ttpf', recursive=True):
        stock.update(form(d) for d in Store(path).descriptors if int(d[1]) >> 3 & 0x7F in BYTES)
    ours = collections.Counter(form(d) for d in store.descriptors)
    known = sum(n for f, n in ours.items() if f in stock)
    print('%d of them have a form that a texture of the game has too, of the same size and levels' % known)
    for f, n in [x for x in ours.most_common() if x[0] not in stock][:8]:
        print('   not in the game: %dx%d, levels %d+%d, tile mode %d, fields %x %x: %d' % ((f[0] & 0x3FFF) + 1, (f[0] >> 14 & 0x3FFF) + 1, f[0] >> 28, f[1] & 7, f[1] >> 24 & 15, f[2], f[3], n))
    return 1 if wrong or not looked or not are_there else 0


if __name__ == '__main__':
    if len(sys.argv) not in (4, 5):
        raise SystemExit(__doc__)
    raise SystemExit(main(*sys.argv[1:4], int(sys.argv[4]) if len(sys.argv) == 5 else 40))
