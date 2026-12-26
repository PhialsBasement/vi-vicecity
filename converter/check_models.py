"""Checks converted models with OpenVI's reader, which was made on the game's own files, against their originals.

usage: check_models.py UNPACKED OUT [EVERY]     looks at one model in EVERY (default 10)
"""
import os
import struct
import sys
import zlib

import numpy as np

sys.path.insert(0, os.path.join(os.environ['OPENVI'], 'openvi'))
import rpf9_model

PAGE = 0x10000
LARGEST_STEP = 1 / 0xFFFF                # of a mesh's width: what a packed position can be off by
MOST_AGAINST = 0.02                      # share of triangles that may come to face against their normals


def original(path):
    """(positions, normals, triangles) of a GTA IV model's nearest level, per mesh."""
    raw = open(path, 'rb').read()
    flags = struct.unpack_from('<I', raw, 8)[0]
    system = (flags & 0x7FF) << ((flags >> 11 & 15) + 8)
    d = zlib.decompress(raw[12:])
    u32, u16 = (lambda a: struct.unpack_from('<I', d, a)[0]), (lambda a: struct.unpack_from('<H', d, a)[0])
    at = lambda p: (p & 0xFFFFFFF) + (system if p >> 28 == 6 else 0)
    meshes = []
    for level in range(4):
        collection = u32(0x40 + 4 * level)
        if not collection:
            continue
        for m in range(u16(at(collection) + 4)):
            model = at(u32(at(u32(at(collection))) + 4 * m))
            for g in range(u16(model + 8)):
                geometry = at(u32(at(u32(model + 4)) + 4 * g))
                vertices, indices = at(u32(geometry + 0x0C)), at(u32(geometry + 0x1C))
                count, stride = u16(geometry + 0x34), u32(vertices + 0x0C)
                data = np.frombuffer(d, np.uint8, count * stride, at(u32(vertices + 0x18))).reshape(count, stride)
                corners = np.frombuffer(d, '<u2', u32(geometry + 0x2C), at(u32(indices + 8))).reshape(-1, 3)
                if len(corners):
                    meshes.append((data[:, :12].copy().view('<f4').astype(float), data[:, 12:24].copy().view('<f4').astype(float), corners))
        return meshes
    return meshes


def against(positions, normals, triangles):
    """The share of triangles that face against their corners' normals."""
    across = np.cross(positions[triangles[:, 1]] - positions[triangles[:, 0]], positions[triangles[:, 2]] - positions[triangles[:, 0]])
    return float(((across * normals[triangles].sum(1)).sum(1) < 0).mean())


def problems_of(converted, system_size, meshes):
    resource, out = rpf9_model.Resource(converted, system_size), []
    edge = (len(converted) - system_size) // PAGE * PAGE
    found = rpf9_model.drawable_meshes(resource)
    if len(found) != len(meshes):
        return ['%d meshes for %d' % (len(found), len(meshes))]
    for (_, _, _, mesh), (positions, normals, triangles) in zip(found, meshes):
        got = np.asarray(mesh.positions)[:, :3]
        faces = np.asarray(mesh.triangles)
        if len(faces) != len(triangles):
            out.append('%d triangles for %d' % (len(faces), len(triangles)))
            continue
        used = positions[np.unique(triangles)]
        width = float((used.max(0) - used.min(0)).max())
        a, b = (np.sort(p[t].mean(1), axis=0) for p, t in ((got, faces), (positions, triangles)))
        if np.abs(a - b).max() > 2 * width * LARGEST_STEP + 1e-4:
            out.append('triangles moved by %g m' % np.abs(a - b).max())
        ours, theirs = against(got, np.asarray(mesh.streams['normal'])[:, :3], faces), against(positions, normals, triangles)
        if ours > theirs + MOST_AGAINST:
            out.append('%.0f%% of triangles face against their normals, %.0f%% did' % (100 * ours, 100 * theirs))
    for _, model in rpf9_model.lod_models(resource):
        for geometry in resource.array(model + 8):
            for buffer in (resource.deref(geometry + 8), resource.deref(resource.deref(geometry + 0x40))):
                start = resource.deref(buffer + 0x18) - system_size
                if start % 16 or start < edge < start + 4 * resource.u32(buffer + 8):
                    out.append('a buffer across the last page, or not on 16 bytes')
    return out


def main(unpacked, folder, every):
    looked = bad = 0
    with open(os.path.join(folder, 'models.tsv')) as f:
        rows = [line.rstrip('\n').split('\t') for line in f]
    for name, source, _, system_size, *_ in rows[::every]:
        if not os.path.exists(os.path.join(unpacked, 'wdr', source + '.wdr')):
            continue                     # a fragment, which original() does not read
        with open(os.path.join(folder, 'models', name + '.zdr'), 'rb') as f:
            converted = f.read()
        problems = problems_of(converted, int(system_size), original(os.path.join(unpacked, 'wdr', source + '.wdr')))
        looked, bad = looked + 1, bad + bool(problems)
        for problem in problems[:3]:
            print(name, problem)
    print('%d models looked at, %d with problems' % (looked, bad))
    return 1 if bad else 0


if __name__ == '__main__':
    if len(sys.argv) not in (3, 4):
        raise SystemExit(__doc__)
    raise SystemExit(main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) == 4 else 10))
