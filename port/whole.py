"""Runs our script's whole start here, without the game: our code and the real library code; only the engine's own functions are made up.

usage: whole.py OURS.bin OURS.sasm SOURCE.scr,... SECONDS      Says where a method is called on nothing, or on an object that does not have it.
"""
import collections
import functools
import math
import re
import struct
import sys
import time

import machine
from check import *
from machine import HEAP, HEAP_STEP, MASK, MASK32, STATIC, Machine, Stop, Unknown, bits, double, signed, single, value

SCRIPTBASE, TYPE_NUMBER, TASKS = 0xE435BF6C, 1 << 62, 1 << 61      # TASKS: the engine's one object that runs what takes time


class Broken(Exception):
    pass


class FromEngine(int):
    """A made-up 0 of the engine, that remembers which of its functions it stands for: not a fault of the script when something is called on it"""
    def __new__(cls, origin):
        made = super().__new__(cls, 0)
        made.origin = origin
        return made


signed64 = lambda v: (v & MASK) - ((v & 1 << 63) << 1)
FAMILIES = [lambda a, b: a == b, lambda a, b: a != b, lambda a, b: a > b, lambda a, b: a >= b, lambda a, b: a < b, lambda a, b: a <= b]
READ_AS = {"i32": signed, "u32": lambda v: v & MASK32, "i64": signed64, "u64": lambda v: v & MASK, "f32": single, "f64": double}
EVEN, UNEVEN = ("i32", "i64", "f32", "f64"), ("i32", "u32", "i64", "u64", "f32", "f64")      # the kinds of numbers that == and !=, and the others, have


def comparisons(first, order):
    """{instruction: (test, how both sides are read)} of a group of them, from the first number on"""
    out = {}
    for family in order:
        for kind in EVEN if family < 2 else UNEVEN:
            out[first] = FAMILIES[family], READ_AS[kind]
            first += 1
    return out


COMPARES = comparisons(201, (0, 2, 4, 1, 3, 5))
COMPARE_JUMPS = comparisons(165, (0, 1, 2, 3, 4, 5))
long_bits = lambda f: struct.unpack("<Q", struct.pack("<d", f))[0]
REAL_OF_ONE = {308: abs, 309: lambda v: abs(v) ** 0.5, 310: lambda v: v * v, 314: math.sin, 315: lambda v: math.asin(max(-1, min(1, v))), 316: math.cos,
               317: lambda v: math.acos(max(-1, min(1, v))), 318: math.tan, 319: math.atan, 331: round, 332: math.floor, 333: math.ceil,
               340: lambda v: (v > 0) - (v < 0)}
WHOLE_NUMBERS = {250: lambda a, b: a + b, 254: lambda a, b: a - b, 272: lambda a, b: a * b, 288: lambda a, b: a & b, 290: lambda a, b: a | b,
                 292: lambda a, b: a ^ b}
REAL_NUMBERS = {252: lambda a, b: a + b, 256: lambda a, b: a - b, 274: lambda a, b: a * b, 280: lambda a, b: a / b if b else 0.0}
DIVISIONS = {276: ("i32", 0), 277: ("u32", 0), 278: ("i64", 0), 279: ("u64", 0), 282: ("i32", 1), 283: ("u32", 1), 284: ("i64", 1), 285: ("u64", 1)}
ROOT_METHODS = {4: lambda args: args[0] >> 20 & MASK32, 6: lambda args: int(args[0] == args[1])}        # of every object: its hash, equal
STATICS_ORDER = [0x48391B87, 0xE435BF6C, 0xB6CB0CEB, 0x08D17348, 0x17CA1D94, 0xC3607FD5, 0x0E8E47D1]            # scrcc's PAGE_ORDER: as the game walks them
STRUCT_BASES = (ENGINE_ROOT | 1, ENGINE_ROOT | 0x29)         # of a struct, and of a set of named numbers
ENGINE_SIZES = {7: 1, 8: 1, 9: 2, 10: 2, 11: 4, 12: 4, 13: 8, 14: 8, 15: 4, 16: 8, 17: 1, 18: 2, 21: 16}      # 7, 9 and 11 seen in the engine, others by their order
START = 0x562                                              # scriptbase's interface of what is started; its method 0 does it
STATICS_SIZE, TABLE = 0x100000, 0x80000                      # each program's statics have a range, its table the upper half of it


@functools.lru_cache(None)
def class_record(code, index):
    return LibraryClass(code.data, index)


class Whole(Machine):
    """Objects know their class, and a call finds the code of the object's own class"""
    def __init__(self, code, engine, until):
        super().__init__(code, 1, engine, 0)
        self.classes, self.trail, self.asked, self.until = {}, [], collections.Counter(), until
        self.tables, self.layouts = {}, {}         # of each dictionary: {key: place}, (where in an entry its key is, its value)
        self.memory, self.stood_in, self.wanted_returns = {}, collections.Counter(), 0

    def slot(self, at):
        return self.memory.get(at, 0)

    def put(self, base, first, values):
        for k, v in enumerate(values):
            self.memory[base + 8 * (first + k)] = v if isinstance(v, FromEngine) else v & MASK

    def write(self, at, size, v, ref=False):
        if size == 8 and at % 8 == 0:
            self.memory[at] = v if isinstance(v, FromEngine) else v & MASK
            return
        super().write(at, size, v, ref)

    def read(self, at, size):
        return self.slot(at) if size == 8 and at % 8 == 0 else super().read(at, size)

    def event(self, *what):
        if time.monotonic() > self.until:
            raise Stop("out of time")

    def plain(self, v):
        return v

    def make(self, *what):
        self.made += 1
        at = HEAP + self.made * HEAP_STEP
        if what[0] == "engine new" and what[1] == 2:
            self.classes[at] = ("delegate",) + tuple(what[3])
        return at

    def owner_of(self, cid, code=None):
        """(the program that has a class, its index there)"""
        c = code or self.code
        if cid & ENGINE_ROOT:
            return "engine", cid
        if cid < c.own_classes:
            return c, cid
        page = next((k for k in range(1, len(c.pages)) if c.pages[k][3] <= cid < c.pages[k][4]), None)
        if page is None:
            raise Broken("%s has no class 0x%x" % (c.called, cid))
        return c.other(page), cid - c.pages[page][3]

    @functools.lru_cache(None)
    def pairs(self, owner):
        code, index = owner
        return [(self.owner_of(cid, code), first) for cid, first in class_record(code, index).pairs]

    def has(self, v, wanted):
        have = self.classes.get(v)
        return bool(have) and isinstance(have[0], Code) and (have == wanted or any(p == wanted for p, _ in self.pairs(have)))

    def jump(self, op, o, pos, length, stack):
        if op in COMPARE_JUMPS:
            b, a = value(stack.pop()), value(stack.pop())
            test, read = COMPARE_JUMPS[op]
            return self.code.targets[pos][0] if test(read(a), read(b)) else pos + length
        return super().jump(op, o, pos, length, stack)

    def real_sums(self, op, s):
        if op in REAL_OF_ONE:
            s[-1] = bits(float(REAL_OF_ONE[op](single(value(s[-1])))))
        elif op in (313, 320, 325, 330):
            a, b = map(single, self.take(s, 2))
            s.append(bits({313: lambda: abs(a) ** b if a else 0.0, 320: lambda: math.atan2(a, b), 325: lambda: max(a, b), 330: lambda: min(a, b)}[op]()))
        elif op in (336, 337):
            a, b, c = map(single, self.take(s, 3))
            s.append(bits(min(max(a, b), c) if op == 336 else a + (b - a) * c))
        elif op in (334, 335):
            a, b, c = map(signed, self.take(s, 3))
            s.append(min(max(a, b), c) & MASK32)
        elif op in (253, 257, 275, 281):
            a, b = map(double, self.take(s, 2))
            s.append(long_bits({253: a + b, 257: a - b, 275: a * b, 281: a / b if b else 0.0}[op]))
        elif op in (306, 338):
            v = signed(value(s[-1]))
            s[-1] = (abs(v) if op == 306 else (v > 0) - (v < 0)) & MASK32
        elif op == 361:
            s[-1] = bits(double(value(s[-1])))
        elif op in (358, 359, 360):
            s[-1] = bits(float({358: READ_AS["u32"], 359: signed64, 360: READ_AS["u64"]}[op](value(s[-1]))))
        elif op in (362, 363, 364, 365):
            s[-1] = long_bits(float({362: signed, 363: READ_AS["u32"], 364: signed64, 365: READ_AS["u64"]}[op](value(s[-1]))))
        elif op == 351:
            s[-1] = int(double(value(s[-1]))) & MASK32
        elif op == 354:
            s[-1] = int(single(value(s[-1]))) & MASK
        elif op == 355:
            s[-1] = int(double(value(s[-1]))) & MASK
        else:
            return False
        return True

    def sums(self, op, o, s):
        if self.real_sums(op, s):
            return True
        if op in COMPARES or op in DIVISIONS or op - op % 2 in WHOLE_NUMBERS or op in REAL_NUMBERS:
            a, b = self.take(s, 2)
            if op in COMPARES:
                test, read = COMPARES[op]
                s.append(int(test(read(a), read(b))))
            elif op in DIVISIONS:
                kind, rest = DIVISIONS[op]
                a, b = READ_AS[kind](a), READ_AS[kind](b)
                part = abs(a) // abs(b) * (1 if (a < 0) == (b < 0) else -1) if b else 0
                s.append((a - part * b if rest else part) & (MASK32 if "32" in kind else MASK))
            elif op in REAL_NUMBERS:
                s.append(bits(REAL_NUMBERS[op](single(a), single(b))))
            else:
                s.append(WHOLE_NUMBERS[op - op % 2](a, b) & (MASK if op % 2 else MASK32))
        elif op in (296, 297, 298, 299, 300, 301):
            a, b = self.take(s, 2)
            wide = op in (297, 300, 301)
            by = b & (63 if wide else 31)
            a = signed(a) if op == 298 else signed64(a) if op == 300 else a & (MASK if wide else MASK32)
            s.append((a << by if op < 298 else a >> by) & (MASK if wide else MASK32))
        elif op in (294, 295, 302, 303):
            v = value(s[-1])
            s[-1] = (~v if op < 296 else -v) & (MASK if op in (295, 303) else MASK32)
        elif op == 198:
            s[-1] = int(value(s[-1]) == 0)
        elif op == 233:
            c, a, b = self.take(s, 3)
            s.append(b if c & MASK32 else a)
        elif op in (321, 322, 326, 327):
            a, b = self.take(s, 2)
            read = signed if op in (321, 326) else READ_AS["u32"]
            s.append((max if op < 326 else min)(read(a), read(b)) & MASK32)
        elif 341 <= op <= 348:
            size = 8 if op < 345 else 16
            v = value(s[-1]) & (1 << size) - 1
            s[-1] = (v - (1 << size) if (op - 341) % 4 < 2 and v >> size - 1 else v) & MASK32
        elif op == 349:                                            # nothing: the interpreter only goes on (its handler is the end of the others)
            pass
        elif op in (352, 366):
            s[-1] = value(s[-1]) if op == 352 else long_bits(single(value(s[-1])))
        elif op == 350:
            s[-1] = int(single(value(s[-1]))) & MASK32
        elif op == 353:
            s[-1] = signed(value(s[-1])) & MASK
        elif op == 356:
            s[-1] = value(s[-1]) & MASK32
        elif op == 357:
            s[-1] = bits(float(signed(value(s[-1]))))
        else:
            return super().sums(op, o, s)
        return True

    def numbers(self, op, o, s):
        takes = {473: 4, 474: 4, 475: 4, 476: 4, 477: 4, 478: 4, 479: 6, 480: 6, 482: 6, 481: 3, 484: 2, 487: 2, 485: 1}
        if op == 47:
            s.append(u32(o))
        elif op in takes:                                            # sums with places and directions: no object depends on them
            self.take(s, takes[op])
            s += [0, 0]
        elif op in (483, 486):
            self.take(s, 4)
            s.append(0)
        else:
            return super().numbers(op, o, s)
        return True

    def variables(self, op, o, s):
        if op in (259, 263, 264, 266, 270, 271):
            base = self.a if op in (259, 263, 266, 270) else self.l
            v = self.get(base, o[0])[0]
            if op not in (259, 266):
                s.append(v)
            self.put(base, o[0], [v + (1 if op < 266 else -1) & MASK32])
            return True
        return super().variables(op, o, s)

    def shuffle(self, op, o, s):
        if op in (43, 44, 152):
            s.append({43: MASK32, 44: bits(1.0), 152: TASKS}[op])
            return True
        if 461 <= op <= 469 or 507 <= op <= 529:                    # only for the engine's tools: nothing on the stack
            return True
        if op == 55:
            s.append(value(s[-(o[0] - 256 if o[0] > 127 else o[0]) or -1]))
            return True
        return super().shuffle(op, o, s)

    def loads(self, op, o, s):
        table = TABLE if 451 <= op <= 458 else 0
        if op in (97, 433, 458):
            s.append(self.code.static_place(o[0], (o[1] if op == 97 else u32(o, 1)) + table))
        elif 90 <= op <= 95 or 426 <= op <= 431 or 451 <= op <= 456:
            first = 90 if op < 100 else 426 if op < 432 else 451
            size, sign = (1, 1, 2, 2, 4, 8)[op - first], op - first in (0, 2)
            at = self.code.static_place(o[0], (o[1] if op < 100 else u32(o, 1)) + table)
            v = self.read(at, size)
            s.append(v - (1 << 8 * size) & MASK32 if sign and v >> 8 * size - 1 else v)
        elif op in (501, 504):
            at = self.code.static_place(o[0], u32(o, 1) + (TABLE if op == 504 else 0))
            s += [self.read(at, 8), self.read(at + 8, 8)]
        elif op == 457:
            at = self.code.static_place(o[0], u32(o, 1) + table)
            s += [self.read(at + 8 * k, min(8, u16(o, 5) - 8 * k)) for k in range(slots_of(u16(o, 5)))]
        elif 382 <= op <= 386 or op == 154:
            array, i = self.take(s, 2)
            size, sign = {382: (1, 1), 383: (1, 0), 384: (2, 1), 385: (2, 0)}.get(op, (8, 0))
            v = self.read(self.element(array, i), size)
            s.append(v - (1 << 8 * size) & MASK32 if sign and v >> 8 * size - 1 else v)
        elif op in (495, 497, 499):
            at = value(s.pop()) + o[0] + {495: 8, 497: 24, 499: 0}[op]
            s += [self.read(at, 8), self.read(at + 8, 8)]
        else:
            return super().loads(op, o, s)
        return True

    def stores(self, op, o, s):
        if 121 <= op <= 125 or 446 <= op <= 450 or op == 459:
            short = op < 200
            size = {121: 1, 122: 2, 123: 4, 124: 8, 446: 1, 447: 2, 448: 4, 449: 8}.get(op) or (o[2] if short else u16(o, 5))
            values = self.take(s, max(slots_of(size), 1))
            at = self.code.static_place(o[0], (o[1] if short else u32(o, 1)) + (TABLE if op == 459 else 0))
            self.write_slots(at, size or 8, values)
        elif op == 502:
            self.write_slots(self.code.static_place(o[0], u32(o, 1)), 16, self.take(s, 2))
        elif op in (388, 389):
            array, i, v = self.take(s, 3)
            self.write(self.element(array, i), op - 387, v)
        elif op in (106, 120):
            values = self.take(s, o[1])
            self.write_slots(value(s.pop()) + o[0] + (8 if op == 106 else 0), 8 * o[1], values)
        else:
            return super().stores(op, o, s)
        return True

    def found_method(self, wanted, slot, v):
        """(program, place) of the code that a method of an object has"""
        have = self.classes.get(v)
        if not have or not isinstance(have[0], Code):
            return None
        first = 0 if have == wanted else next((f for p, f in self.pairs(have) if p == wanted), None)
        page, at = class_record(*have).methods[first + slot]
        return (have[0].other(page), at) if page != 0xFF and at != 0xFFFFFFFF else None

    def objects(self, op, o, s):
        if op in (127, 400):                                       # a method of an object, for a callback
            slot = o[4] if op == 127 else u16(o, 4)
            found = self.found_method(self.owner_of(u32(o)), slot, value(s.pop()))
            s.append(found[0].function_number(0, found[1]) if found else 0)
            return True
        if op == 151:
            kept = self.take(s, o[4] - 1 if o[4] else 0)
            at = self.make("new")
            self.classes[at] = self.owner_of(u32(o))
            s += [at, at] + kept
        elif op == 141:
            v = value(s.pop())
            wanted = self.owner_of(u32(o))
            as_list = self.classes.get(v, ("",))[0] == "array" and generic_of(wanted) is not None       # an array is a collection as well
            s.append(v if v and (as_list or self.has(v, wanted)) else 0)
        elif op == 142:
            v = value(s.pop())
            s.append(v if self.classes.get(v, ("",))[0] == "array" else 0)
        elif op in (150, 374):                                     # a struct as an object of its own
            owner = self.owner_of(u32(o))
            n = max(slots_of(class_record(*owner).size), 1)
            at = self.make("box")
            self.classes[at] = owner
            self.put(at + 8, 0, self.take(s, n) if op == 150 else [self.read(value(s[-o[4]]) + 8 * k, 8) for k in range(n)])
            if op == 150:
                s.append(at)
            else:
                s[-o[4]] = at
        elif op == 371:
            v = value(s.pop())
            s += [self.read(v + 8 + 8 * k, 8) for k in range(max(slots_of(class_record(*self.owner_of(u32(o))).size), 1))]
        elif op in (147, 379):
            n = value(s.pop())
            at = self.make("array")
            self.memory[at + 8] = n
            self.classes[at] = ("array", n)
            s.append(at)
        else:
            return super().objects(op, o, s)
        return True

    def calls(self, op, o, s):
        self.event()
        if op in (135, 136, 399):
            cid, slot = u32(o, 1) if op != 136 else u16(o, 1), o[3] if op == 136 else o[5] if op == 135 else u16(o, 5)
            args = [value(v) for v in self.take(s, o[0])]
            s += self.method(self.owner_of(cid), slot, args, cid)
        elif op == 137:
            args = [value(v) for v in self.take(s, o[0])]
            s += self.method(("engine", ENGINE_ROOT | o[1]), o[2], args, None)
        elif op == 140:
            self.wanted_returns = u16(o, 2)
            s += self.delegate([value(v) for v in self.take(s, u16(o))])
        else:
            return super().calls(op, o, s)
        return True

    def delegate(self, args):
        kept = self.classes.get(args[0])
        if isinstance(args[0], FromEngine):
            self.stood_in[args[0].origin] += 1
            return [0] * self.wanted_returns
        if kept and kept[0] == "callbacks":
            for one in kept[1]:
                out = self.delegate([one] + args[1:])
            return out
        if not kept or kept[0] != "delegate":
            raise Broken("a function is called through %s" % ("something else" if args[0] else "nothing"))
        _, target, number = kept
        if number < FUNCTION:
            raise Unknown("an engine function as a callback")
        library, at = number - FUNCTION >> 24, number & 0xFFFFFF
        code = self.root.all[library] if library else self.root
        at = at if library else self.root.back[at]
        rest = ([target] if target else []) + args[1:]
        wants = code.script.signature(at)[0]
        if wants != len(rest):
            raise Broken("a callback hands %d values to %s, which takes %d" % (len(rest), self.title(code, at), wants))
        return self.enter(code, at, rest)

    def method(self, wanted, slot, args, cid):
        have = self.classes.get(args[0])
        if isinstance(args[0], FromEngine):                         # what the engine would have given: its answers are made up as well
            self.stood_in[args[0].origin] += 1
            signature = self.code.method_signature(cid, slot) if cid is not None and not cid & ENGINE_ROOT else None
            n = signature[1] if signature else self.engine_slots(wanted[1] & 0xFF, slot) if wanted[0] == "engine" else 1
            return [FromEngine(args[0].origin) for _ in range(n)]
        if not args[0]:
            raise Broken("method %d of %s is called on nothing" % (slot, self.name(wanted)))
        if have and have[0] in ("array", "walk"):
            return self.engine_list(have, wanted, slot, args)
        if have is None or not isinstance(have[0], Code):
            signature = self.code.method_signature(cid, slot) if cid is not None else None
            return [0] * (signature[1] if signature else 1)
        first = 0 if have == wanted else next((f for p, f in self.pairs(have) if p == wanted), None)
        if first is None:                                          # the same generic interface of a more special type does as well
            first = next((f for p, f in self.pairs(have) if generic_of(p) and generic_of(p) == generic_of(wanted)), None)
        if first is None:
            raise Broken("method %d of %s is called on a %s, which does not have it" % (slot, self.name(wanted), self.name(have)))
        page, at = class_record(*have).methods[first + slot]
        if page == 0xFF and at in ROOT_METHODS:
            return [ROOT_METHODS[at](args)]
        if page == 0xFF and at in (0x100, 0x102):                  # of every struct: equal, its hash
            return [int(self.same(*args)) if at == 0x100 else 1]
        if page == 0xFF or at == 0xFFFFFFFF:
            raise Unknown("the engine's own method %d of %s" % (slot, self.name(have)))
        c = class_record(*have)
        if u64(c.data, u64(c.data, c.rec + 0x58) - PAGE_BASE + 8 * (first + slot)) >> 40 & 1:      # a struct's own method: what is in the box
            args = [args[0] + 8] + args[1:]
        return self.enter(have[0].other(page), at, args)

    @staticmethod
    def engine_slots(kind, slot):
        """How many slots a method of an engine type returns: a list's walk; whether there is another; the item; closing"""
        known = {(0x14, 4): 1, (0x54, 0): 1, (0x54, 2): 1, (0x51, 0): 0, (0x81, 0): 0, (0x84, 0): 1, (0x84, 2): 1}
        if (kind, slot) not in known:
            raise Unknown("what method %d of engine type 0x%x returns" % (slot, kind))
        return known[kind, slot]

    def engine_list(self, have, wanted, slot, args):
        """An array seen as a collection: how many, copy, go through. have: ("array", count) or ("walk", array)"""
        at = args[0]
        if have[0] == "walk":
            array, count = have[1], self.classes[have[1]][1]
            if wanted == ("engine", ENGINE_ROOT | 0x54) and slot == 0:
                self.memory[at + 8] = self.slot(at + 8) + 1
                return [int(self.slot(at + 8) <= count)]
            if wanted[0] == "engine":
                return []
            after = self.code.script.insn(self.next)[0]            # what is done with the item shows how many slots it has
            n = self.code.element_slots(self.next) if after in (31, 397, 493, 104, 112, 118) or 73 <= after <= 79 else 1
            return [self.read(self.element(array, self.slot(at + 8) - 1) + 8 * k, 8) for k in range(n)]
        methods = len(class_record(*wanted).methods) if isinstance(wanted[0], Code) else 0
        if methods == 1 and len(args) == 1:                        # what can be gone through
            walk = self.make("walk")
            self.classes[walk], self.memory[walk + 8] = ("walk", at), 0
            return [walk]
        if slot == 0 and len(args) == 1:
            return [have[1]]
        if slot == 5 and len(args) == 3:
            self.answer(("engine", 20, 0), [at, 0, args[1], args[2], have[1]], 0)
            return []
        raise Unknown("method %d of %s (%d methods) on an array" % (slot, self.name(wanted), methods))

    @staticmethod
    def name(owner):
        return "%s[0x%x]" % (owner[0].called if isinstance(owner[0], Code) else owner[0], owner[1] & 0xFFFFFFF)

    @staticmethod
    def title(code, at):
        return "%s::func_%05x" % (code.called, code.own_functions[at] if code.own_functions else at)

    def direct(self, page, at, args, nret):
        return self.enter(self.code.other(page), at, args)

    def enter(self, code, at, args):
        kept = self.a, self.l, self.code, self.depth, self.next, self.stack
        self.trail.append(self.title(code, at))
        out = [value(v) for v in self.call(code, at, args, self.depth + 1)]
        self.trail.pop()
        self.a, self.l, self.code, self.depth, self.next, self.stack = kept
        return out

    def callbacks(self, add, a, b):
        have = [x for v in (a,) if v for x in (self.classes[v][1] if self.classes.get(v, ("",))[0] == "callbacks" else [v])]
        have = have + [b] if add and b else have if add else [x for x in have if self.classes.get(x) != self.classes.get(b)]
        if len(have) < 2:
            return have[0] if have else 0
        at = self.make("callbacks")
        self.classes[at] = ("callbacks", have)
        return at

    def same(self, a, b):
        """Two objects that are one, or two boxed structs with the same in them"""
        if a == b:
            return True
        have = self.classes.get(a)
        if not have or have != self.classes.get(b) or not isinstance(have[0], Code):
            return False
        c = class_record(*have)
        return c.base in STRUCT_BASES and all(self.read(a + 8 + k, 1) == self.read(b + 8 + k, 1) for k in range(c.size))

    def size_of_type(self, number):
        """(bytes, alignment) of a value of a type: a struct is itself there, an object by its address"""
        if number & ENGINE_ROOT:
            size = ENGINE_SIZES.get(number & 0xFF, 8)
            return size, min(size, 8)
        c = class_record(*self.owner_of(number))
        return (max(c.size, 1), 1 << c.align_log2) if c.base in STRUCT_BASES else (8, 8)

    def move(self, to, start, size):
        """Copies bytes; whole slots keep what they are"""
        if size % 8 == 0 and to % 8 == 0 and start % 8 == 0:
            for k in range(0, size, 8):
                self.write(to + k, 8, self.read(start + k, 8))
            return
        for k in range(size):
            self.write(to + k, 1, self.read(start + k, 1))

    def dictionary(self, method, args):
        """The engine's dictionary: +0x10 its entries, +0x18 how many there were, +0x24 how many of them are free. An entry: hash, next, key, value."""
        at, table = args[0], self.tables.setdefault(args[0], {})
        if method in (0, 8):
            table.clear()
            self.write(at + 0x18, 4, 0)
            self.write(at + 0x24, 4, 0)
            return []
        if method in (5, 6):                                       # all keys, or all values, into an array
            entries, places = self.slot(at + 0x10), self.layouts.get(at, (8, 16))
            for k, place in enumerate(sorted(table.values())):
                self.move(self.element(args[1], args[2] + k), self.element(entries, place) + places[method - 5], args[3])
            return []
        if method not in (1, 2, 3):
            raise Unknown("the dictionary's method %d" % method)
        (key_size, key_align), (size, align) = self.size_of_type(args[-2]), self.size_of_type(args[-1])
        key_at = 8 + -8 % key_align
        value_at = (key_at + key_size + align - 1) // align * align
        self.layouts[at] = key_at, value_at
        key = tuple(int(self.read(args[1] + k, 1)) for k in range(key_size))
        if method == 1:
            return [table.get(key, MASK32)]
        entries = self.slot(at + 0x10)
        if method == 3:
            place = table.pop(key, None)
            if place is not None:
                self.write(self.element(entries, place), 4, MASK32)
                self.write(at + 0x24, 4, self.read(at + 0x24, 4) + 1)
            return [int(place is not None)]
        if not entries:
            entries = self.make("array")
            self.classes[entries], self.memory[at + 0x10] = ("array", 1 << 16), entries
            self.memory[entries + 8] = 1 << 16
        if key in table and args[4]:
            raise Broken("a dictionary gets a key twice: %s" % bytes(reversed(key)).hex())
        if key not in table:
            table[key] = self.read(at + 0x18, 4)
            self.write(at + 0x18, 4, table[key] + 1)
        entry = self.element(entries, table[key])
        self.write(entry, 4, 1)
        self.move(entry + key_at, args[1], key_size)
        self.move(entry + value_at, args[2], size)
        return []

    def answer(self, what, args, count):
        """The engine's part. What copies or makes numbers of types is done for real; any other question gets 0 for an answer."""
        self.asked[what] += 1
        if what == ("engine", 5, 1):
            return [TYPE_NUMBER + self.code.class_number(args[0])]            # the same in every program
        if what[0] == "value" and len(args) == 2:
            return args
        if what in (("engine", 21, 4), ("engine", 21, 5)):           # two ids of 16 bytes: equal, not equal
            return [int((args[:2] == args[2:]) == (what[2] == 4))]
        if what in (("engine", 2, 2), ("engine", 2, 3)):            # callbacks put together, or one taken out
            return [self.callbacks(what[2] == 2, *args)]
        if what == ("engine", 71, 25):                              # if it is still the old one, put the new one there
            old = self.read(args[0], 8)
            if old == args[2]:
                self.write(args[0], 8, args[1])
            return [old]
        if what == ("engine", 20, 2):                               # turns part of a list around
            places = [self.element(args[0], args[1] + k) for k in range(args[2] & 0xFFFF)]
            kept = [[self.slot(p + part) for part in range(0, machine.ELEMENT, 8)] for p in places]
            for p, values in zip(places, reversed(kept)):
                for k, v in enumerate(values):
                    self.memory[p + 8 * k] = v
            return []
        if what[:2] == ("engine", 46) and what[2] in (12, 13):      # something that is done already, with or without a result
            return [self.make("done")]
        if what == ("engine", 46, 0):
            return [1]
        if what == ("engine", 0, 3):                                # the type of an object
            have = self.classes.get(args[0])
            if have and isinstance(have[0], Code):
                return [TYPE_NUMBER + have[0].class_number(have[1])]
        if what == ("engine", 5, 4):                                # two types: equal
            return [int(int(args[0]) == int(args[1]))]
        if what == ("engine", 0, 5):
            return [int(self.same(*args))]
        if what[:2] == ("engine", 74):
            return self.dictionary(what[2], args)
        if what == ("engine", 20, 0):
            for k in range(args[4] & 0xFFFF):
                for part in range(0, machine.ELEMENT, 8):
                    v = self.slot(self.element(args[0], args[1] + k) + part)
                    self.memory[self.element(args[2], args[3] + k) + part] = v
            return []
        return [FromEngine(what) for _ in range(count)]


def generic_of(owner):
    """The generic type that a class was made of, as the record has it at +0x28; None for other classes"""
    if not isinstance(owner[0], Code):
        return None
    c = class_record(*owner)
    return u64(c.data, c.rec + 0x28) or None


def start_services(m, services):
    """The game's next step: each service that wants to be started is, in the order they were registered (scriptbase func_b23ad)"""
    base, started, faults = m.root.all[SCRIPTBASE], 0, collections.Counter()
    m.code = base
    for v in services:
        if not m.has(v, (base, START)):
            continue
        m.trail, m.depth, m.steps = [], 0, 0
        try:
            m.method((base, START), 0, [v], None)
            started += 1
        except (Broken, Unknown, Stop) as err:
            faults["%s: %s %s | in %s" % (m.name(m.classes[v]), type(err).__name__, err, " > ".join(m.trail[-4:]))] += 1
    print("%d services started, %d not:" % (started, sum(faults.values())))
    for text in faults:
        print("  ", text)


def run_part(m, code, at, args, title):
    m.trail, m.depth, m.steps = [], 0, 0
    try:
        m.enter(code, at, args)
        print("%s: ran to its end, %d steps" % (title, m.steps), flush=True)
    except (Broken, Unknown, Stop) as err:
        print("%s: stopped after %d steps: %s %s\n    in %s" % (title, m.steps, type(err).__name__, err, " > ".join(m.trail[-7:])), flush=True)


def place_of_static(code, page, at):
    owner = code.all_places.index(code.owner(page))
    return STATIC + owner * STATICS_SIZE + (code.own_statics.get(at, at) if page == 0 and code.own_statics else at)


def remember_instructions(code):
    code.script.insn = functools.lru_cache(None)(code.script.insn)
    code.script.signature = functools.lru_cache(None)(code.script.signature)


def main(binary, listing, source, seconds):
    until = time.monotonic() + float(seconds)
    machine.MOST_STEPS = 1 << 40
    cfg = VmConfig(CFG)
    libraries, names = Libraries(ARCHIVE, cfg), Names()
    ours_data = open(binary, "rb").read()
    wanted = {SCRIPTBASE} | set(PAGE_NAMES)
    everything = {h: Code(lib.script.data, cfg, libraries, h) for h, lib in libraries.libs.items() if lib.script and h in wanted}
    text = "\n".join(open(f).read() for f in source.split(","))
    found = re.findall(r"^class (\w+) :", text, re.M)
    classes = [int(c[6:], 16) if c.startswith("Class_") else 0x900 + k for k, c in enumerate(found)]
    statics = {8 * k: int(n, 16) for k, n in enumerate(re.findall(r"^static \w+ static_([0-9a-f]+);", text, re.M))}
    ours = Code(ours_data, cfg, libraries, 0, None, classes, statics)
    ours.own_functions = our_functions(ours.script, listing)
    ours.back = {b: a for a, b in ours.own_functions.items()}
    for h, code in list(everything.items()) + [(0, ours)]:
        code.all_places = [0] + sorted(everything)
        code.called = PAGE_NAMES.get(h, "ours")
        code.all, code.names, code.engine = everything, names, names.engine_table
        code.open_returns = lambda cid, slot: 1
        code.static_place = functools.partial(place_of_static, code)
        remember_instructions(code)
    m = Whole(ours, names.engine_table, until)
    m.root, m.code, m.depth, m.a, m.l, m.next, m.stack = ours, ours, 0, 0, 0, 0, []
    for library in STATICS_ORDER:                               # each library fills its statics first, as the game has it do
        code = everything[library]
        at = u32(code.data, 0xBC)
        if at != 0xFFFFFFFF:
            run_part(m, code, at, [], "statics of " + code.called)
    run_part(m, ours, ours.back[0x5AD5C], [], "our statics")
    run_part(m, ours, ours.back[0x307D3], [], "set_state_relations")
    base = everything[SCRIPTBASE]
    scope, parts, items, array = (m.make("new") for _ in range(4))
    m.classes.update({scope: (base, 0x575), parts: (base, 0x66E), items: (base, 0x187), array: ("array", 0)})
    m.memory.update({scope + 8: parts, parts + 8: items, items + 8: array})
    run_part(m, ours, ours.back[0x4BC06], [0, scope], "make_services")
    print(m.read(items + 16, 4), "services registered;", len(m.stood_in), "engine functions gave an object that is made up here")
    kept = m.slot(items + 8)
    services = [m.slot(m.element(kept, k)) for k in range(m.read(items + 16, 4))]
    print("time left: %.0f s" % (until - time.monotonic()))
    start_services(m, services)
    for v, owner in list(m.classes.items()):
        if owner == (ours, found.index("Class_33")):
            print("the service that crashes, its fields:")
            for k in range(8, 0x78, 8):
                held = m.classes.get(m.slot(v + k))
                print("   +%x" % k, m.name(held) if held and isinstance(held[0], Code) else hex(m.slot(v + k)))


if __name__ == "__main__":
    sys.setrecursionlimit(20000)
    main(*sys.argv[1:5])
