"""The skeleton of a GTA IV model (.wdr, RSC5 version 110), and where an animation puts its bones.

  drawable +0x0C skeleton; skeleton +0x00 bones, +0x04 parents (i32), +0x14 u16 count
  bone     0xE0 bytes: +0x00 name, +0x14 u16 index, +0x16 u16 id, +0x20 position and +0x40 rotation (x, y, z, w) from the parent,
           +0x60 position in the model
usage: iv_skeleton.py MODEL.wdr     lists it
"""
import sys
from dataclasses import dataclass

import numpy as np

from iv_animation import ROTATION, TRANSLATION
from iv_resource import DRAWABLE, Resource

SKELETON, BONE_BYTES = 0x0C, 0xE0
FRAGMENT, ITS_DRAWABLE = 112, 0xB4
STRETCH = 0.05                    # metres; the animations move a joint by up to 3 cm


@dataclass
class Skeleton:
    names: list
    ids: list
    parents: list                 # indices; -1 for the root
    positions: np.ndarray         # (bones, 3) metres, from the parent
    rotations: np.ndarray         # (bones, 4) x, y, z, w, from the parent
    model_positions: np.ndarray   # (bones, 3) metres, as the file gives them


def read(path):
    return read_at(Resource(path, DRAWABLE), 0)


def read_fragment(path):
    """Of a person of the street or a vehicle (.wft)"""
    r = Resource(path, FRAGMENT)
    return read_at(r, r.place(ITS_DRAWABLE))


def read_at(r, drawable):
    skeleton = r.place(drawable + SKELETON)
    count = r.u16(skeleton + 0x14)
    bones = [r.place(skeleton) + BONE_BYTES * i for i in range(count)]
    parents = [-1] + list(r.read("%di" % count, r.place(skeleton + 4)))[1:]
    if any(not 0 <= parent < i for i, parent in enumerate(parents) if i) or [r.u16(b + 0x14) for b in bones] != list(range(count)):
        raise ValueError("%s: the bones are not in order" % r.path)
    vectors = lambda form, offset: np.array([r.read(form, b + offset) for b in bones])
    return Skeleton([r.text(b) for b in bones], [r.u16(b + 0x16) for b in bones], parents,
                    vectors("3f", 0x20), vectors("4f", 0x40), vectors("3f", 0x60))


def multiply(a, b):
    """quaternion product: b's rotation, then a's"""
    ax, ay, az, aw = np.moveaxis(a, -1, 0)
    bx, by, bz, bw = np.moveaxis(b, -1, 0)
    return np.stack([aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
                     aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz], axis=-1)


def rotate(q, v):
    across = 2 * np.cross(q[..., :3], v)
    return v + q[..., 3:] * across + np.cross(q[..., :3], across)


def mend(moved, built):
    """In some sections the encoder turned a bone's place on its parent around, which would throw Sonny's arm 39 cm to the other side: turn it back"""
    turned_around = (moved @ built < 0) & (np.linalg.norm(moved + built, axis=1) < STRETCH)
    return np.where(turned_around[:, None], -moved, moved)


def pose(skeleton, animation):
    """(positions, rotations) of each bone from its parent, in each frame; bones without a track stay as built"""
    frames = animation.frames
    positions = np.tile(skeleton.positions, (frames, 1, 1))
    rotations = np.tile(skeleton.rotations, (frames, 1, 1))
    for i, bone in enumerate(skeleton.ids):
        moved, turned = animation.values(TRANSLATION, bone), animation.values(ROTATION, bone)
        if moved is not None:
            positions[:, i] = mend(moved, skeleton.positions[i])         # the root's built place is 0, so it stays as it is
        if turned is not None:
            rotations[:, i] = turned / np.linalg.norm(turned, axis=1, keepdims=True)
    return positions, rotations


def place(parents, positions, rotations):
    """the same positions and rotations, from the scene's origin"""
    positions, rotations = positions.copy(), rotations.copy()
    for i, parent in enumerate(parents):
        if parent < 0:
            continue
        positions[:, i] = positions[:, parent] + rotate(rotations[:, parent], positions[:, i])
        rotations[:, i] = multiply(rotations[:, parent], rotations[:, i])
    return positions, rotations


def main():
    s = read(sys.argv[1])
    for i, name in enumerate(s.names):
        print("%3d %-20s id %5d parent %3d  %s" % (i, name, s.ids[i], s.parents[i], s.positions[i].round(3)))


if __name__ == "__main__":
    main()
