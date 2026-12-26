"""Compares each class of our script with the one of Story000 that it was written from. usage: check_classes.py OURS.bin SOURCE.scr..."""
import re
import sys

import lift                                   # finds the compiler
from classes import u32, u64
from check import PAGE_BASE, CFG, STORY, Code, Libraries, ARCHIVE, VmConfig, LibraryClass

HASH_BITS, NAMES = 0x18, ("size", "references", "interfaces", "flags", "methods")


def facts(code, c):
    pairs = sorted((code.class_number(cid), at) for cid, at in c.pairs)
    methods = [(code.owner(page) if page not in (0, 0xFF) else page, at if page else "ours") for page, at in c.methods]
    table = u64(c.data, c.rec + 0x58) - PAGE_BASE
    methods = [m + (u64(c.data, table + 8 * k) >> 40,) for k, m in enumerate(methods)]            # and how the object is handed over
    size = (c.size + 7) // 8 * 8                # ours fill whole slots
    return size, sorted(c.ref_slots), pairs, hex(u32(c.data, c.rec + 0x6C)), methods


def main(ours_path, sources):
    cfg = VmConfig(CFG)
    libraries = Libraries(ARCHIVE, cfg)
    names = [n for path in sources for n in re.findall(r"^class (\w+) :", open(path).read(), re.M)]
    data = open(ours_path, "rb").read()
    index = {n: k for k, n in enumerate(names)}
    numbers = [int(n[6:], 16) if n.startswith("Class_") else 0x900 + k for k, n in enumerate(names)]
    ours, theirs = Code(data, cfg, libraries, 0, None, numbers), Code(open(STORY, "rb").read(), cfg, libraries, 0)
    bad = 0
    for name, number in zip(names, numbers):
        if not name.startswith("Class_"):
            continue
        a, b = facts(theirs, LibraryClass(theirs.data, number)), facts(ours, LibraryClass(data, index[name]))
        for what, x, y in zip(NAMES, a, b):
            if x != y:
                bad += 1
                print(name, what, "theirs", x, "ours", y)
    print("%d classes compared, %d differences" % (sum(n.startswith("Class_") for n in names), bad))
    return bad


if __name__ == "__main__":
    sys.exit(bool(main(sys.argv[1], sys.argv[2:])))
