"""GTA IV navmeshes (.wnv, RSC5 version 1): vertices, polygons and polygon adjacency, in GTA IV's world.

Read off Vice City NextGen's 809 tiles of 100 m, `sectors2x2_X_Y`; X and Y count 50 m from -3000.
  root +0x40 f32 size xyz, +0x58 vertices (u16 xyz), +0x60 indices (u16), +0x64 edges, +0x68 u32 index count,
       +0x6C polygons (40 bytes), +0x70 sector tree, whose root starts with the box, +0x78 u32 vertices, +0x7C u32 polygons
"""
import os
import re
import struct
import zlib
from dataclasses import dataclass

import numpy as np

MAGIC, HEADER_BYTES = b"RSC\x05", 12
SIZE, VERTICES, INDICES, EDGES, INDEX_COUNT, POLYGONS, SECTORS, VERTEX_COUNT, POLYGON_COUNT = 0x40, 0x58, 0x60, 0x64, 0x68, 0x6C, 0x70, 0x78, 0x7C
POINTER_KIND, SYSTEM = 0xF0000000, 0x50000000
VERTEX_BYTES, INDEX_BYTES, POLYGON_BYTES = 6, 2, 40
QUANTUM = 65535.0
CELL, WORLD_MIN = 50.0, -3000.0            # metres


@dataclass
class Tile:
    raw: bytes
    low: np.ndarray
    size: np.ndarray
    vertices: np.ndarray       # (n, 3) metres
    indices: np.ndarray
    polygons: np.ndarray       # (p, 40) bytes


def unpack(path):
    data = open(path, "rb").read()
    if data[:4] != MAGIC:
        raise ValueError("%s is not a GTA IV resource" % path)
    return zlib.decompress(data[HEADER_BYTES:])


def place(raw, at):
    pointer = struct.unpack_from("<I", raw, at)[0]
    if pointer & POINTER_KIND != SYSTEM:
        raise ValueError("no pointer at 0x%x: 0x%x" % (at, pointer))
    return pointer & ~POINTER_KIND


def items(raw, at, count, width):
    first = place(raw, at)
    if first + count * width > len(raw):
        raise ValueError("the list at 0x%x runs past the file" % at)
    return raw[first:first + count * width]


def name_place(path):
    """(x, y) of a tile's corner from its name, or None for the mesh of a boat"""
    found = re.search(r"sectors2x2_(\d+)_(\d+)", os.path.basename(path).lower())
    return found and tuple(WORLD_MIN + CELL * int(n) for n in found.groups())


def read(path):
    raw = unpack(path)
    word = lambda at: struct.unpack_from("<I", raw, at)[0]
    size = np.array(struct.unpack_from("<3f", raw, SIZE))
    low = np.array(struct.unpack_from("<3f", raw, place(raw, SECTORS)))
    grid = np.frombuffer(items(raw, VERTICES, word(VERTEX_COUNT), VERTEX_BYTES), "<u2").reshape(-1, 3)
    indices = np.frombuffer(items(raw, INDICES, word(INDEX_COUNT), INDEX_BYTES), "<u2").astype(np.int64)
    if len(indices) and indices.max() >= len(grid):
        raise ValueError("%s: an index past the vertices" % path)
    polygons = np.frombuffer(items(raw, POLYGONS, word(POLYGON_COUNT), POLYGON_BYTES), np.uint8).reshape(-1, POLYGON_BYTES)
    return Tile(raw, low, size, low + grid / QUANTUM * size, indices, polygons)
