"""A small copy of the game's script machine, to run one function and write down all it does to the rest of the game.

Calls to other code are not made: each gets an answer that depends only on the seed and on how many came before it. So two versions of
a function that do the same get the same answers, and leave the same list. Memory that nobody wrote reads as a number made from its place."""
import hashlib
import os
import struct

from lift import slots_of, u16, u32, u64

MASK, MASK32 = (1 << 64) - 1, (1 << 32) - 1
STACK, HEAP, HEAP_STEP, ELEMENT = 1 << 60, 1 << 40, 1 << 20, 0x100       # places of variables, of new objects; bytes per array element
STATIC = 1 << 50
CLOSURE, CLOSURE_OBJECT = 0xE50, 0xC1050 << 40      # the static with the empty object of the callbacks
MOST_STEPS, MOST_EVENTS, DEEPEST = int(os.environ.get("STEPS", 6000)), int(os.environ.get("ACTIONS", 500)), 6
is_variable = lambda at: STACK <= at < STACK + (1 << 32)
signed = lambda v: (v & MASK32) - ((v & 0x80000000) << 1)
single = lambda v: struct.unpack("<f", struct.pack("<I", v & MASK32))[0]
bits = lambda f: struct.unpack("<I", struct.pack("<f", f))[0]
double = lambda v: struct.unpack("<d", struct.pack("<Q", v & MASK))[0]


class Stop(Exception):
    """The run is long enough"""


class Unknown(Exception):
    """An instruction that this machine does not have"""


class Machine:
    def __init__(self, code, seed, engine, fresh):
        self.c, self.seed, self.engine, self.fresh = code, seed, engine, fresh     # fresh: what a variable holds before anything is put in
        self.events, self.steps, self.made, self.memory, self.frame = [], 0, 0, {}, STACK
        self.memory[code.static_place(0, code.place_of(CLOSURE))] = CLOSURE_OBJECT

    # --- made-up numbers ---
    def number(self, *key):
        h = hashlib.blake2b(repr((self.seed,) + key).encode(), digest_size=9).digest()
        choice, value = h[8] % 8, u64(h)
        if choice < 2:
            return 0
        if choice < 4:
            return 1
        if choice < 6:
            return value % 7
        return HEAP * 2 + (value % (1 << 30)) * 0x1000

    # --- memory, in 8-byte slots ---
    def slot(self, at):
        if at in self.memory:
            return self.memory[at]
        return self.fresh if is_variable(at) else 0 if STATIC <= at < STATIC + 0x100000 else self.number("memory", at)

    def read(self, at, size):
        at &= MASK
        low = at & ~7
        both = self.slot(low) | (self.slot(low + 8) << 64 if (at & 7) + size > 8 else 0)
        return both >> 8 * (at & 7) & (1 << 8 * size) - 1

    def write(self, at, size, value, ref=False):
        at &= MASK
        if not is_variable(at) and not STATIC <= at < STATIC + 0x100000:
            self.event("ref" if ref else "put", at, size, value & (1 << 8 * size) - 1)
        for k in range(size):
            low = at + k & ~7
            shift = 8 * (at + k & 7)
            self.memory[low] = self.slot(low) & ~(0xFF << shift) | (value >> 8 * k & 0xFF) << shift

    def write_slots(self, at, size, values):
        for k, v in enumerate(values):
            self.write(at + 8 * k, min(8, size - 8 * k), v)

    def plain(self, v):
        """A value for the list: a variable's address can be another one in the other version, so what is there counts"""
        return ("variable", self.read(v, 8)) if is_variable(v) else v

    def event(self, *what):
        self.events.append(what)
        if len(self.events) >= MOST_EVENTS:
            raise Stop

    def answer(self, what, args, count):
        """Another part of the game is asked: noted, and answered with made-up numbers"""
        self.event(*what, tuple(self.plain(a) for a in args))
        n = len(self.events)
        for k, a in enumerate(args):
            if is_variable(a):
                self.memory[a & ~7] = self.number("out", n, k)
        return [self.number("answer", n, k) for k in range(count)]

    def make(self, *what):
        self.event(*what)
        self.made += 1
        at = HEAP + self.made * HEAP_STEP
        for k in range(64):
            self.memory[at + 8 * k] = 0
        return at

    # --- running ---
    def call(self, code, start, args, depth=0):
        """Runs a function; returns what it leaves"""
        first = code.script.insn(start)
        wide = first[0] == 398
        entered = first[0] in (131, 132, 398)
        locals_ = u16(first[1], 1) if wide else first[1][0] & 15 if entered else 0
        frame = self.frame
        self.frame += 8 * (len(args) + locals_ + 4096)
        self.a, self.l = frame, frame + 8 * len(args) + 512
        for k, v in enumerate(args):
            self.memory[self.a + 8 * k] = v
        for k in range(locals_):
            self.memory[self.l + 8 * k] = self.fresh if code.name == 0 else 0      # only our own variables are under test
        kept = self.a, self.l
        pos = start + (first[2] if entered else 0)
        stack = []
        while True:
            self.steps += 1
            if self.steps > MOST_STEPS:
                raise Stop
            op, o, length = code.script.insn(pos)
            self.a, self.l = kept
            self.code, self.stack, self.depth, self.next = code, stack, depth, pos + length
            if op in (144, 145, 146):
                self.frame = frame
                n = 0 if op == 144 else 1 if op == 145 else o[0]
                return self.take(stack, n) if n else []
            if op == 158 or 156 <= op <= 196:
                pos = self.jump(op, o, pos, length, stack)
                continue
            self.step(op, o, stack)
            pos += length

    def jump(self, op, o, pos, length, stack):
        targets = self.code.targets[pos]
        if op == 158:
            v = value(stack.pop()) & MASK32
            return targets[v] if v < len(targets) else pos + length
        if op in (156, 157):
            return targets[0]
        if op <= 164:
            v = value(stack.pop())
            v = v if op in (161, 164) else v & MASK32
            return targets[0] if (v == 0) == (op <= 161) else pos + length
        b, a = value(stack.pop()), value(stack.pop())
        tests = {165: signed(a) == signed(b), 166: a == b, 169: signed(a) != signed(b), 170: a != b, 173: signed(a) > signed(b),
                 174: a & MASK32 > b & MASK32, 179: signed(a) >= signed(b), 180: a & MASK32 >= b & MASK32, 185: signed(a) < signed(b),
                 191: signed(a) <= signed(b)}
        if op == 184:
            tests[op] = double(a) >= double(b)
        if op not in tests:
            raise Unknown(op)
        return targets[0] if tests[op] else pos + length

    def step(self, op, o, s):
        for part in (self.variables, self.numbers, self.shuffle, self.loads, self.stores, self.sums, self.calls, self.objects):
            if part(op, o, s):
                return
        raise Unknown(op)

    def get(self, base, first, n=1):
        return [self.slot(base + 8 * (first + k)) for k in range(n)]

    def put(self, base, first, values):
        for k, v in enumerate(values):
            self.memory[base + 8 * (first + k)] = v & MASK

    @staticmethod
    def take(s, n):
        if len(s) < n:
            raise Unknown("the stack is empty")
        out = [value(v) for v in s[len(s) - n:]]
        del s[len(s) - n:]
        return out

    def variables(self, op, o, s):
        if 1 <= op <= 6:
            s += self.get(self.a, o[0] if op == 1 else op - 2)
        elif 13 <= op <= 19 or op in (12, 393):
            s += self.get(self.l, op - 13 if op > 12 and op < 20 else o[0] if op == 12 else u16(o))
        elif op in (7, 8, 490):
            s += self.get(self.a, o[0], 2 if op == 490 else o[1])
        elif op in (20, 21, 492):
            s += self.get(self.l, o[0], 2 if op == 492 else o[1])
        elif op == 394:
            s += self.get(self.l, u16(o), u16(o, 2))
        elif 24 <= op <= 30 or op in (23, 396):
            self.put(self.l, op - 24 if op > 23 and op < 31 else o[0] if op == 23 else u16(o), self.take(s, 1))
        elif op == 9:
            self.put(self.a, o[0], self.take(s, 1))
        elif op == 10:
            self.put(self.a, o[0], self.take(s, o[1]))
        elif op in (31, 493):
            self.put(self.l, o[0], self.take(s, 2 if op == 493 else o[1]))
        elif op == 397:
            self.put(self.l, u16(o), self.take(s, u16(o, 2)))
        elif op == 32:
            self.put(self.l, o[0], [value(s[-1])])
            s[-1] = value(s[-1])
        elif op in (11, 22, 395):
            s.append((self.a if op == 11 else self.l) + 8 * (u16(o) if op == 395 else o[0]))
        elif op in (260, 267):
            self.put(self.l, o[0], [self.get(self.l, o[0])[0] + (1 if op == 260 else -1) & MASK32])
        else:
            return False
        return True

    def numbers(self, op, o, s):
        if 33 <= op <= 42:
            s.append(op - 33)
        elif op == 45:
            s.append(o[0])
        elif op == 46:
            s.append(u32(o))
        elif op == 47:
            s.append(self.code.class_number(u32(o)))
        elif op == 48:
            s.append(u64(o))
        elif op == 49:
            s += o[:4]
        elif op == 50:
            s += [u32(o, 4 * k) for k in range(4)]
        elif op == 51:
            s.append(1 << o[0])
        elif op == 126:
            s.append(self.code.function_number(o[0], u32(o, 1)))
        elif op == 153:
            s.append(self.code.class_number(u32(o)))
        elif op == 489:
            s += [u64(o), u32(o, 8)]
        elif op == 488:
            x, y, z = self.take(s, 3)
            s += [x & MASK32 | (y & MASK32) << 32, z & MASK32]
        elif op == 98:
            s += [o[0] + 0x9800, 0x9800]
        else:
            return False
        return True

    def shuffle(self, op, o, s):
        if op == 0:
            return True
        if op in (53, 54):
            s += [value(v) for v in s[-(1 if op == 53 else o[0]):]]
        elif op == 128:
            self.take(s, 1)
        elif op == 129:
            self.take(s, o[0])
        elif op == 130:
            s.insert(len(s) - o[0], s.pop())
        elif op == 143:
            s[-o[0]] = value(s[-o[0]]) + 8
        elif op == 249:
            s[-o[0]] = self.read(value(s[-o[0]]), 8)
        elif op in (368, 472):
            self.struct_on_stack(op, o, s)
        else:
            return False
        return True

    def struct_on_stack(self, op, o, s):
        """The values on the stack are memory that the address on top points to: they are looked up again when they are taken"""
        n = o[0]
        kept = self.take(s, o[1] - 1) if op == 368 and o[1] else []
        first = [0] * n if op == 368 else self.take(s, n)
        at = self.frame
        self.frame += 8 * n
        self.put(at, 0, first)
        s += [Place(self, at + 8 * k) for k in range(n)] + [at] + kept

    def loads(self, op, o, s):
        for first, extra, wide in ((56, 8, 0), (66, 24, 0), (80, 0, 0), (403, 8, 1), (418, 0, 1), (237, 0, 2)):
            if first <= op < first + (5 if first in (56, 80) else 6):
                self.load(s, extra + (0 if wide == 2 else u16(o) if wide else o[0]), (1, 1, 2, 2, 4, 8)[op - first], op - first in (0, 2))
                return True
        blocks = {64: (8, 0), 72: (24, 0), 88: (0, 0), 409: (8, 1), 424: (0, 1)}
        if op in (62, 86):
            self.load(s, o[0] + (8 if op == 62 else 0), 8)
        elif op in (381, 460):
            self.load(s, 8, 4)
        elif op in (61, 63, 85, 87):
            s += self.get(self.a, 0)
            self.load(s, o[0] + (8 if op < 64 else 0), 4 if op in (61, 85) else 8)
        elif op in (65, 89, 372, 410, 425):
            s[-1] = value(s[-1]) + {65: 8, 89: 0, 372: 8, 410: 8, 425: 0}[op] + (0 if op == 372 else u16(o) if op > 400 else o[0])
        elif op in blocks or op == 243:
            extra, wide = blocks.get(op, (0, 0))
            size = u16(o) if op == 243 else u16(o, 2) if wide else o[1]
            at = value(s.pop()) + (0 if op == 243 else extra + (u16(o) if wide else o[0]))
            s += [self.read(at + 8 * k, min(8, size - 8 * k)) for k in range(slots_of(size))]
        elif 73 <= op <= 79:
            values = b"".join(struct.pack("<Q", value(v)) for v in self.take(s, o[0]))
            size = o[2] if op == 79 else (1, 1, 2, 2, 4, 8)[op - 73]
            part = values[o[1]:o[1] + size]
            v = int.from_bytes(part, "little", signed=op in (73, 75))
            s += [v & MASK32 if v < 0 else v] if op != 79 else [int.from_bytes(part[k:k + 8], "little") for k in range(0, size, 8)]
        elif op in (90, 91, 94, 95, 96, 426, 427, 430, 431, 432):
            short = op < 100
            size = (o[2] if short else u16(o, 5)) if op in (96, 432) else {0: 1, 1: 1, 4: 4, 5: 8}[op - (90 if short else 426)]
            at = self.code.static_place(o[0], o[1] if short else u32(o, 1))
            s += [self.read(at + 8 * k, min(8, size - 8 * k)) for k in range(slots_of(size))]
        else:
            return False
        return True

    def load(self, s, offset, size, sign=False):
        v = self.read(value(s.pop()) + offset, size)
        s.append(v - (1 << 8 * size) & MASK32 if sign and v >> 8 * size - 1 else v)

    def stores(self, op, o, s):
        for first, extra, wide in ((99, 8, 0), (107, 24, 0), (113, 0, 0), (434, 8, 1), (440, 0, 1), (244, 0, 2)):
            if first <= op < first + 5:
                at, v = map(value, self.take(s, 2))
                size, ref = (1, 2, 4, 8, 8)[op - first], op == first + 4
                self.write(at + extra + (0 if wide == 2 else u16(o) if wide else o[0]), size, v, ref)
                return True
        blocks = {104: (8, 0), 112: (24, 0), 118: (0, 0), 439: (8, 1), 445: (0, 1), 496: (8, 2), 498: (24, 2), 500: (0, 2)}
        if op in blocks:
            extra, wide = blocks[op]
            size = 16 if wide == 2 else u16(o, 2) if wide else o[1]
            values = [value(v) for v in self.take(s, slots_of(size))]
            self.write_slots(value(s.pop()) + extra + (u16(o) if wide == 1 else o[0]), size, values)
        elif op in (105, 119):                   # several floats, 4 bytes each
            values = self.take(s, o[1])
            at = value(s.pop()) + o[0] + (8 if op == 105 else 0)
            for k, v in enumerate(values):
                self.write(at + 4 * k, 4, v)
        elif op in (261, 262, 268, 269):
            at = value(s.pop()) + o[0] + (8 if op in (261, 268) else 0)
            self.write(at, 4, self.read(at, 4) + (1 if op < 263 else -1))
        elif op == 377:
            at, size = value(s.pop()), u16(o)
            if not is_variable(at):
                self.event("clear", at, size)
            for k in range(size):
                low = at + k & ~7
                self.memory[low] = self.slot(low) & ~(0xFF << 8 * (at + k & 7))
        elif op in (124, 449, 450):
            values = [value(v) for v in self.take(s, 1)]
            at = o[1] if op == 124 else u32(o, 1)
            if o[0] or self.code.keeps_static(at):
                self.event("static", self.code.static_place(o[0], at), values[0])
                self.write_slots(self.code.static_place(o[0], at), 8 if op != 450 else u16(o, 5), values)
        else:
            return False
        return True

    def sums(self, op, o, s):
        two = {201: lambda a, b: signed(a) == signed(b), 202: lambda a, b: a == b, 205: lambda a, b: signed(a) > signed(b),
               206: lambda a, b: a & MASK32 > b & MASK32, 211: lambda a, b: signed(a) < signed(b), 217: lambda a, b: signed(a) != signed(b),
               221: lambda a, b: signed(a) >= signed(b), 227: lambda a, b: signed(a) <= signed(b), 250: lambda a, b: a + b,
               254: lambda a, b: a - b, 272: lambda a, b: a * b, 222: lambda a, b: a & MASK32 >= b & MASK32, 276: lambda a, b: int(signed(a) / signed(b)) if signed(b) else 0, 288: lambda a, b: a & b, 209: lambda a, b: single(a) > single(b),
               215: lambda a, b: single(a) < single(b)}
        if op in two:
            a, b = map(value, self.take(s, 2))
            s.append(int(two[op](a, b)) & MASK32)
        elif op in (258, 265):
            s[-1] = value(s[-1]) + (1 if op == 258 else -1) & MASK32
        elif op in (199, 200):
            v = value(s[-1])
            s[-1] = int((v if op == 200 else v & MASK32) != 0)
        elif op == 197:
            s[-1] = int(value(s[-1]) & MASK32 == 0)
        elif op in (234, 235):
            no, yes = (o[0], o[1]) if op == 234 else (u32(o), u32(o, 4))
            s[-1] = yes if value(s[-1]) & MASK32 else no
        elif op == 304:
            s[-1] = value(s[-1]) & MASK32 ^ 1 << 31
        elif op == 366:
            s[-1] = u64(struct.pack("<d", single(value(s[-1]))))
        elif op == 378:
            a, b = map(value, self.take(s, 2))
            s.append(int(all(self.read(a + k, 1) == self.read(b + k, 1) for k in range(u16(o)))))
        else:
            return False
        return True

    def calls(self, op, o, s):
        if op in (133, 134):
            page, at = o[0], u32(o, 1) if op == 133 else u16(o, 1)
            nargs, nret = self.code.signature(page, at)
            args = [value(v) for v in self.take(s, nargs)]
            s += self.direct(page, at, args, nret)
        elif op == 139:
            args = [value(v) for v in self.take(s, o[4])]
            s += self.answer(("native", u32(o)), args, o[5])
        elif op in (135, 136, 399):
            cid, slot = u32(o, 1) if op != 136 else u16(o, 1), o[3] if op == 136 else o[5] if op == 135 else u16(o, 5)
            signature = self.code.method_signature(cid, slot)
            args = [value(v) for v in self.take(s, o[0])]
            s += self.answer(("method", self.code.class_number(cid), slot), args, signature[1] if signature else self.code.open_returns(cid, slot))
        elif op == 137:
            args = [value(v) for v in self.take(s, o[0])]
            s += self.answer(("engine method", o[1], o[2]), args, self.code.names.engine_returns(o[1], o[2]))
        elif op == 138:
            argc, retc = self.engine[o[1], o[0]]
            args = [value(v) for v in self.take(s, argc)]
            s += self.answer(("engine", o[1], o[0]), args, retc)
        elif op == 140:
            args = [value(v) for v in self.take(s, u16(o))]
            s += self.answer(("delegate",), args, u16(o, 2))
        elif op in (367, 369):
            args = [value(v) for v in self.take(s, self.engine[o[1], o[0]][0] - 1)]
            if op == 369:
                s += self.answer(("value", o[1], o[0]), args, 2)
            else:
                s.append(self.make("engine new", o[1], o[0], tuple(self.plain(a) for a in args)))
        else:
            return False
        return True

    def direct(self, page, at, args, nret):
        """A function that gets the address of a variable is really run, as only it knows what it does there"""
        if self.depth < DEEPEST and any(is_variable(a) for a in args):
            kept = self.a, self.l, self.code, self.depth, self.next, self.stack
            code, start = self.code.other(page), at
            out = self.call(code, start, args, self.depth + 1)
            self.a, self.l, self.code, self.depth, self.next, self.stack = kept
            return [value(v) for v in out]
        return self.answer(("call", self.code.function_number(page, at)), args, nret)

    def objects(self, op, o, s):
        cid = u32(o) if len(o) >= 4 else 0
        if op == 151:
            kept = self.take(s, o[4] - 1 if o[4] else 0)
            at = self.make("new", self.code.class_number(cid))
            s += [at, at] + kept
        elif op == 141:
            v = value(s.pop())
            self.event("cast", self.code.class_number(cid), v)
            s.append(v if self.number("cast", len(self.events)) else 0)
        elif op in (147, 379):
            n = value(s.pop())
            at = self.make("array", o[0] if op == 147 else self.code.class_number(cid), n)
            self.memory[at + 8] = n & 0xFF
            s.append(at)
        elif op in (149, 150, 374):
            n = 1 if op == 149 else max(self.code.class_slots(cid), 1)
            if op == 374:
                s[-o[4]] = self.make("copy", self.code.class_number(cid), self.plain(value(s[-o[4]])))
                return True
            args = [value(v) for v in self.take(s, n)]
            s.append(self.make("box", o[0] if op == 149 else self.code.class_number(cid), tuple(self.plain(a) for a in args)))
        elif op == 375:
            values = [value(v) for v in self.take(s, max(self.code.class_slots(cid), 1))]
            self.write_slots(value(s.pop()), 8 * len(values), values)
        elif op == 380:
            array, number = map(value, self.take(s, 2))
            for k, v in enumerate(self.code.blob(number)):
                self.write(self.element(array, k), 4, v)
        elif op == 371:
            at = value(s.pop())
            s += [self.read(at + 8 + 8 * k, 8) for k in range(self.code.class_slots(cid))]
        elif op == 471:
            at, i = map(value, self.take(s, 2))
            s.append(at + (i & 0xFFF) * o[0])
        elif op in (154, 155, 387):
            array, i = map(value, self.take(s, 2))
            at = self.element(array, i)
            if op == 387:
                s += [self.read(at + 8 * k, 8) for k in range(self.code.element_slots(self.next))]
            else:
                s.append(at if op == 155 else self.read(at, 8))
        elif op in (148, 390, 391, 392):
            values = [value(v) for v in self.take(s, o[0] if op == 392 else 1)]
            array, i = map(value, self.take(s, 2))
            at = self.element(array, i)
            if op == 392:
                self.write_slots(at, 8 * o[0], values)
            else:
                self.write(at, 4 if op == 390 else 8, values[0], op == 148)
        else:
            return False
        return True

    @staticmethod
    def element(array, i):
        return array + ELEMENT * (1 + (i & 0xFFF))


class Place:
    """A value on the stack that is part of a struct: it is what the struct holds when it is taken"""
    def __init__(self, machine, at):
        self.m, self.at = machine, at

    def read(self):
        return self.m.slot(self.at)


def value(v):
    return v.read() if isinstance(v, Place) else v
