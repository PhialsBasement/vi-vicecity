"""GTA IV resource files (RSC5): unpacked, with checked reads through their pointers."""
import struct
import zlib

MAGIC, HEADER_BYTES = b"RSC\x05", 12
POINTER_KIND, SYSTEM = 0xF0000000, 0x50000000      # animations and skeletons are all in the system part
LONGEST_TEXT = 256
ANIMATIONS, DRAWABLE = 1, 110                       # the versions read here


class Resource:
    def __init__(self, path, version):
        data = open(path, "rb").read()
        if data[:4] != MAGIC or struct.unpack_from("<I", data, 4)[0] != version:
            raise ValueError("%s is not a GTA IV resource of version %d" % (path, version))
        self.path = path
        self.raw = zlib.decompress(data[HEADER_BYTES:])

    def read(self, form, at):
        if at < 0 or at + struct.calcsize("<" + form) > len(self.raw):
            raise ValueError("%s: 0x%x is outside of the file" % (self.path, at))
        return struct.unpack_from("<" + form, self.raw, at)

    def u16(self, at):
        return self.read("H", at)[0]

    def u32(self, at):
        return self.read("I", at)[0]

    def place(self, at):
        """the offset that the pointer at `at` leads to"""
        pointer = self.u32(at)
        if pointer & POINTER_KIND != SYSTEM:
            raise ValueError("%s: no pointer at 0x%x: 0x%x" % (self.path, at, pointer))
        return pointer & ~POINTER_KIND

    def places(self, at, count):
        """the offsets in the list of pointers that the pointer at `at` leads to"""
        first = self.place(at)
        return [self.place(first + 4 * i) for i in range(count)]

    def text(self, at):
        start = self.place(at)
        return self.raw[start:start + LONGEST_TEXT].split(b"\0")[0].decode("ascii")
