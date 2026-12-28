"""A car's model of GTA VI (resource version 3), as far as fitting one to another body needs it: its bones, and pointers to follow."""
import struct

import numpy as np

SYSTEM = 0x50000000
DRAWABLE, SKELETON = 0x18, 0x18
BONES, INVERSES, LOCALS, BONE_COUNT = 0x28, 0x30, 0x38, 0x6C
BONE_SIZE, TRANSLATION, NAME, PARENT = 0x50, 0x10, 0x30, 0x46
LONGEST_NAME = 64


class Fragment:
    def __init__(self, system, graphics):
        self.v, self.p = bytearray(system), bytes(graphics)
        self.draw = self.ptr(DRAWABLE)
        self.skeleton = self.ptr(self.draw + SKELETON)

    def read(self, form, at):
        return struct.unpack_from("<" + form, self.v, at)

    def ptr(self, field):
        at = self.read("Q", field)[0] - SYSTEM
        if not 0 <= at < len(self.v):
            raise ValueError("no pointer at %#x" % field)
        return at

    def text(self, at):
        return bytes(self.v[at:self.v.index(b"\0", at, at + LONGEST_NAME)]).decode("ascii")

    def matrices(self, at, count):
        return np.frombuffer(bytes(self.v[at:at + 64 * count]), "<f4").reshape(count, 4, 4).astype(float)

    def bones(self):
        """[{index, name, parent, translation, pivot: its place in the car, bind_matrix}]; a parent comes before what hangs on it"""
        count, rows = self.read("H", self.skeleton + BONE_COUNT)[0], self.ptr(self.skeleton + BONES)
        own = self.matrices(self.ptr(self.skeleton + LOCALS), count)
        own[:, :, 3] = [0, 0, 0, 1]
        placed, bones = [], []
        for i in range(count):
            at = rows + BONE_SIZE * i
            parent, = self.read("h", at + PARENT)
            if parent >= i:
                raise ValueError("bone %d comes before its parent" % i)
            placed.append(own[i] if parent < 0 else own[i] @ placed[parent])
            bones.append({"index": i, "name": self.text(self.ptr(at + NAME)), "parent": None if parent < 0 else parent, "translation": self.read("3f", at + TRANSLATION),
                          "pivot": placed[i][3, :3].tolist(), "bind_matrix": placed[i].reshape(-1).tolist()})
        return bones
