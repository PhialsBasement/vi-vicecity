"""Checks that the models which scenes move have a skeleton of one bone like the game's own.

usage: test_skeletons.py OUR_MODELS STOCK_MODELS      folders of .zdr; the stock ones are plain models that stock scenes move
"""
import glob
import os
import struct
import sys

VIRTUAL_BASE, MODEL_SKELETON = 0x50000000, 0x18
SKELETON_BYTES, BONE_BYTES, MATRIX_BYTES, TAG_BYTES = 0x80, 0x50, 0x40, 32 * 8
OWN = {"skeleton": range(0x60, 0x6C), "bone": range(0x1C, 0x20), "from the bone": range(60, 64)}      # signatures and name hashes


def tag_slots(table, name_hash):
    """[what is in each used slot], with the name's hash as such; where it is follows from the hash"""
    slots = [struct.unpack_from("<2I", table, 8 * i) for i in range(len(table) // 8)]
    if slots[name_hash % len(slots) or 1] != (name_hash, 0):
        return "the name is in another slot"
    return sorted(("name" if key == name_hash else str(key), bone) for key, bone in slots if key != 0xFFFFFFFF)


def parts(path):
    """{part: bytes, with pointers and what is the model's own as zeros}, None for a model with more bones"""
    with open(path, "rb") as f:
        data = f.read()
    at = lambda place: struct.unpack_from("<Q", data, place)[0] - VIRTUAL_BASE
    if at(MODEL_SKELETON) < 0:
        return {}
    skeleton = at(MODEL_SKELETON)
    if struct.unpack_from("<H", data, skeleton + 0x6C)[0] != 1:
        return None
    places = {"skeleton": (skeleton, SKELETON_BYTES), "tags": (at(skeleton + 0x20), TAG_BYTES), "bone": (at(skeleton + 0x28), BONE_BYTES), "count before the bones": (at(skeleton + 0x28) - 16, 16),
              "to the bone": (at(skeleton + 0x30), MATRIX_BYTES), "from the bone": (at(skeleton + 0x38), MATRIX_BYTES), "parents": (at(skeleton + 0x40), 2),
              "names' head": (at(skeleton + 0x48), 2)}
    name_hash = struct.unpack_from("<I", data, at(skeleton + 0x28) + 0x1C)[0]
    found = {}
    for part, (start, size) in places.items():
        content = bytearray(data[start:start + size])
        for place in range(0, size - 7, 8):
            if VIRTUAL_BASE <= struct.unpack_from("<Q", content, place)[0] < VIRTUAL_BASE + len(data):
                content[place:place + 8] = b"\1POINTER"[:8]
        for place in OWN.get(part, ()):
            content[place] = 0
        found[part] = tag_slots(bytes(content), name_hash) if part == "tags" else bytes(content)
    return found


def main(ours, stock):
    pattern = [p for p in map(parts, sorted(glob.glob(os.path.join(stock, "*.zdr")))) if p]
    models = sorted(glob.glob(os.path.join(ours, "*.zdr")))
    wrong = [(os.path.basename(path), part) for path in models for part in pattern[0] if (parts(path) or {}).get(part) not in [p[part] for p in pattern]]
    print("%s  %d models have a skeleton like those of %d stock models%s" % ("FAIL" if wrong or not models else "PASS", len(models), len(pattern), ": " + str(wrong[:6]) if wrong else ""))
    return bool(wrong) or not models


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    sys.exit(main(*sys.argv[1:]))
