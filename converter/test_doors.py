"""Tests that every converted door turns on its hinge, as the game's swinging doors do, and does not slide.

usage: test_doors.py OUT      OUT: from convert_models
"""
import glob
import os
import re
import struct
import sys

BASE = 0x50000000                                    # where a resource's pointers start to count
DRAWABLE_AT, SKELETON_AT, BONES_AT, BONE_COUNT_AT = 0x18, 0x18, 0x28, 0x6C
BONE, NAME_AT, FREEDOM_AT = 80, 0x30, 0x40           # bytes of a bone; its name; what it may do
LIMITED_TURN, LIMITED_MOVE = 0x08, 0x80              # the swinging doors looked at have the first, sliding ones the second
MOVER = b'DoorMoverLimit'


def mover_freedom(data):
    def follow(at):
        return struct.unpack_from('<Q', data, at)[0] - BASE
    skeleton = follow(follow(DRAWABLE_AT) + SKELETON_AT)
    for bone in range(follow(skeleton + BONES_AT), follow(skeleton + BONES_AT) + BONE * struct.unpack_from('<H', data, skeleton + BONE_COUNT_AT)[0], BONE):
        if re.match(rb'[ -~]*', data[follow(bone + NAME_AT):])[0] == MOVER:
            return data[bone + FREEDOM_AT]
    return 0


def main(out):
    doors = sorted(glob.glob(os.path.join(out, 'models', '*.zft')))
    good = bool(doors)
    for path in doors:
        with open(path, 'rb') as f:
            freedom = mover_freedom(f.read())
        swings = bool(freedom & LIMITED_TURN) and not freedom & LIMITED_MOVE
        good &= swings
        print('PASS' if swings else 'FAIL', os.path.basename(path), 'swings on its hinge')
    return 0 if good else 1


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    raise SystemExit(main(sys.argv[1]))
