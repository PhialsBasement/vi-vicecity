"""What the scenes have to know of GTA VI's people, out of the game's own files.

usage: stock_people.py SKELETON.zft KITPED_DEFINITIONS.zmt PACKS.ls LEVELS.ls OUT      the last two: all entries of packs.rpf and levels.rpf, by `vicerpf ls -r`
  OUT/skeleton.json     a man's bones as he is modelled; metres and quaternions x, y, z, w; from the parent, and as bind_ from the origin
  OUT/game_looks.json   {model: {look: [how often it is picked, whether it is ever picked by itself]}}, both by joaat of their names
  OUT/game_models.txt   64-bit names of all people and vehicles, one a line
"""
import json
import os
import re
import struct
import sys

import numpy as np

import rpf9_model
from psolib.pso_decode import Pso

HOLDER = 0x18                                     # of a .zft: its drawable
BONES_AT, BONE_BYTES = 0x28, 0x50                 # a skeleton's list of bones: rotation, place, joaat of the name, scale
SKELETON_AT = 0x18                                # of a drawable
MODELS, LOOK, WEIGHT, IS_PICKED = "0xa0dab8b2", "0xfee182a6", "0x3cba3fe6", "0x548de055"
FEWEST_MODELS = 1000


def multiply(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx, aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz)


def rotate(q, v):
    u, v = np.array(q[:3]), np.array(v)
    return v + 2 * np.cross(u, np.cross(u, v) + q[3] * v)


def bones(path):
    with open(path, "rb") as f:
        data = f.read()
    resource = rpf9_model.Resource(data, len(data))
    drawable = resource.deref(HOLDER)
    table = resource.deref(resource.deref(drawable + SKELETON_AT) + BONES_AT)
    made, world = [], []
    for i, bone in enumerate(rpf9_model.skeleton(resource, drawable)):
        turn, place = struct.unpack_from("<4f", resource.data, table + BONE_BYTES * i), struct.unpack_from("<3f", resource.data, table + BONE_BYTES * i + 16)
        at = (np.array(place), turn)
        if bone.parent is not None:
            origin, outer = world[bone.parent]
            at = (origin + rotate(outer, place), multiply(outer, turn))
        world.append(at)
        made.append({"name": bone.name, "parent": bone.parent, "position": [round(v, 6) for v in place], "rotation": [round(v, 7) for v in turn],
                     "bind_place": [round(float(v), 5) for v in at[0]], "bind_rotation": [round(float(v), 6) for v in at[1]]})
    return made


def looks(path):
    with open(path, "rb") as f:
        models = Pso(f.read()).root()[MODELS]
    if len(models) < FEWEST_MODELS:
        raise SystemExit("%s has only %d models" % (path, len(models)))
    name = lambda number: "%08x" % int(number, 16)
    return {name(model): {name(look[LOOK]): [round(look[WEIGHT], 2), look[IS_PICKED]] for look in listed} for model, listed in models.items()}


def main(skeleton, definitions, packs, levels, out):
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "skeleton.json"), "w") as f:
        json.dump({"male": {"bones": bones(skeleton)}}, f, indent=1)
    with open(os.path.join(out, "game_looks.json"), "w") as f:
        json.dump(looks(definitions), f)
    names = set()
    for path, kind in ((packs, "zkit"), (levels, "zft")):
        with open(path) as f:
            names |= set(re.findall(r"([0-9a-f]{16})\.%s" % kind, f.read()))
    with open(os.path.join(out, "game_models.txt"), "w") as f:
        f.write("".join(name + "\n" for name in sorted(names)))


if __name__ == "__main__":
    if len(sys.argv) != 6:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
