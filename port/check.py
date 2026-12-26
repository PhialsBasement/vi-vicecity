"""Runs each function of Story000 and our version of it side by side, and compares all that they do. usage: check.py PORT.bin PORT.sasm SOURCE.scr,... [function...]

Each pair runs RUNS times, with other made-up answers from the rest of the game each time (see machine.py). The lists must be the same."""
import collections
import re
import struct
import sys

import lift                                   # finds the compiler
from lift import ENGINE_ROOT, LibraryClass, Program, slots_of, u16, u32, u64
from libraries import Libraries
from machine import Machine, Stop, Unknown
from port import ARCHIVE, CFG, LISTING, PAGE_NAMES, STORY, Names, natives_by_address
from vmdecode import PAGE_BASE, Script, VmConfig

RUNS, FIRST_ARGUMENT = 100, 2 << 40
FUNCTION, CLASS = 3 << 56, 5 << 56
NAMED = {0x5AD5C: "make_statics", 0x307D3: "set_state_relations", 0x4BC06: "make_services"}
CLOSURE_CACHES = range(0xE50, 0x1178)         # statics that only keep a delegate for the next time: ours are made anew
LONG_JUMPS = {156, 159, 161, 162, 164} | set(range(165, 197))


class Targets:
    """Where each jump of a program goes, read from its instructions"""
    def __init__(self, script, data):
        self.script, self.data, self.known = script, data, {}

    def __getitem__(self, pos):
        if pos not in self.known:
            op, o, length = self.script.insn(pos)
            if op == 158:
                table = u64(self.data, 0xF0) - PAGE_BASE + u32(o, 4)
                self.known[pos] = [pos + 2 + u32(self.data, table + 4 * k) for k in range(u32(o))]
            else:
                step = struct.unpack("<i", o[:4])[0] if len(o) == 4 else struct.unpack("<b", o[:1])[0]
                self.known[pos] = [pos + 2 + step]
        return self.known[pos]


class Code(Program):
    """A program as the machine sees it. Functions and classes have numbers that are the same in both versions."""
    def __init__(self, data, cfg, libraries, name, own_functions=None, own_classes=None, own_statics=None):
        self.data, self.script, self.libraries, self.name = data, Script(data, cfg), libraries, name
        n, table = u32(data, 0x144), u64(data, 0x148) - PAGE_BASE
        self.pages = [struct.unpack_from("<QIIII", data, table + 24 * k) for k in range(n)]
        self.own_classes = u32(data, 0x2C)
        self.targets = Targets(self.script, data)
        self.own_functions, self.class_numbers, self.own_statics = own_functions, own_classes, own_statics
        self.cfg, self.all = cfg, None

    def owner(self, page):
        return self.pages[page][1] if page else self.name

    def function_number(self, page, at):
        if page == 0 and self.own_functions:
            at = self.own_functions[at]
        return FUNCTION + (self.owner(page) << 24) + at

    def class_number(self, cid):
        if cid & ENGINE_ROOT:
            return cid
        page = self.page_of_class(cid) if cid >= self.own_classes else 0
        index = cid - self.pages[page][3] if page else self.class_numbers[cid] if self.class_numbers else cid
        return CLASS + (self.owner(page) << 24) + index

    def static_place(self, page, at):
        if page == 0 and self.own_statics:
            at = self.own_statics.get(at, at)
        return (1 << 50) + (self.owner(page) & 0xFF) * 0x1000 * 0x10 % 0x100000 + at % 0x10000

    def place_of(self, original):
        """Where the static that Story000 has at a place is in this version"""
        return next((ours for ours, theirs in (self.own_statics or {}).items() if theirs == original), original)

    def keeps_static(self, at):
        return self.name != 0 or (self.own_statics or {}).get(at, at) not in CLOSURE_CACHES

    def other(self, page):
        return self if page == 0 else self.all[self.owner(page)]

    def open_returns(self, cid, slot):
        page = self.page_of_class(cid) if cid >= self.own_classes else 0
        found = self.all["program"].implemented[self.owner(page), cid - (self.pages[page][3] if page else 0), slot]
        return next(iter(found)) if len(found) == 1 else 1

    def element_slots(self, at):
        op, o, _ = self.script.insn(at)
        if op in (104, 112, 118):
            return slots_of(o[1])
        if op in (439, 445):
            return slots_of(u16(o, 2))
        return 2 if op == 493 else o[1] if op in (31, 10) else u16(o, 2) if op == 397 else o[0]


def our_functions(script, listing):
    """{place in our code: the original's place}: functions follow each other as in the listing"""
    out, at, current = {}, 0, None
    for line in open(listing):
        if line.startswith("F_"):
            name = line.strip()[2:-1]
            out[at] = int(name[2:], 16) if re.match(r"f_[0-9a-f]{5}$", name) else {v: k for k, v in NAMED.items()}.get(name, 0xFFFF00)
        elif re.match(r"    op\d+", line):
            at += script.insn(at)[2]
    return out


def run(code, start, nargs, seed, engine, fresh):
    m = Machine(code, seed, engine, fresh)
    end = "returned"
    try:
        out = m.call(code, start, [FIRST_ARGUMENT + 0x10000 * k if (seed + k) % 4 else seed % 3 for k in range(nargs)])
        m.events.append(("return", tuple(m.plain(v) for v in out)))
    except Stop:
        end = "long"
    return m.events, end


def main(binary, listing, source, only):
    cfg = VmConfig(CFG)
    libraries, names = Libraries(ARCHIVE, cfg), Names()
    data, ours_data = open(STORY, "rb").read(), open(binary, "rb").read()
    program = Program(STORY, LISTING, cfg, Script(data, cfg), libraries, PAGE_NAMES, natives_by_address(), names)
    program.implementers(program.pages[1][3], 0)          # finds them all
    everything = {h: Code(lib.script.data, cfg, libraries, h) for h, lib in libraries.libs.items() if lib.script}
    everything["program"] = program
    text = "\n".join(open(f).read() for f in source.split(","))
    classes = [int(c[6:], 16) if c.startswith("Class_") else 0x900 + k for k, c in enumerate(re.findall(r"^class (\w+) :", text, re.M))]
    statics = {8 * k: int(n, 16) for k, n in enumerate(re.findall(r"^static \w+ static_([0-9a-f]+);", text, re.M))}
    story = Code(data, cfg, libraries, 0)
    ours = Code(ours_data, cfg, libraries, 0, None, classes, statics)
    ours.own_functions = our_functions(ours.script, listing)
    for code in [story, ours] + [everything[h] for h in libraries.libs if h in everything]:
        code.all, code.names, code.engine = everything, names, names.engine_table
    good, bad, unknown, seen = [], {}, collections.Counter(), 0
    for at, start in sorted((s, a) for a, s in ours.own_functions.items() if s != 0xFFFF00 and s not in (0x3ECCF, 0x4347A)):
        if only and at not in only:
            continue
        nargs, _ = story.script.signature(at)
        for seed in range(RUNS):
            try:
                a, enda = run(story, at, nargs, seed, names.engine_table, 0)
                b, endb = run(ours, start, nargs, seed, names.engine_table, 0xDEAD0000DEAD)
            except (Unknown, KeyError, IndexError, TypeError, ValueError, RecursionError, StopIteration) as err:
                unknown["%s %s" % (type(err).__name__, err)] += 1
                bad.setdefault(at, "%s: %s" % (type(err).__name__, err))
                break
            n = min(len(a), len(b)) if "long" in (enda, endb) else max(len(a), len(b))
            seen += n
            if a[:n] != b[:n]:
                k = next((k for k in range(min(len(a), len(b))) if a[k] != b[k]), min(len(a), len(b)))
                bad[at] = "run %d, step %d of %d: theirs %s, ours %s" % (seed, k, n, a[k:k + 1], b[k:k + 1])
                break
        else:
            good.append(at)
    print("%d functions do the same as the original in all %d runs (%d actions compared)" % (len(good), RUNS, seen))
    print("%d do not:" % len(bad))
    for at, why in sorted(bad.items()):
        print("  f_%05x %s" % (at, why[:330]))
    return len(bad)


if __name__ == "__main__":
    sys.exit(bool(main(*sys.argv[1:4], {int(x, 16) for x in sys.argv[4:]})))
