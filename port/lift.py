"""Reads functions of Rockstar's main script and writes them as source of ours (scrcc), so that they can be read, changed and built.

A value on the machine's stack is an E: its text, how tightly it binds, and whether it must be read before the next statement."""
import collections
import re
import struct
import os
import sys

sys.path.insert(0, os.path.join(os.environ["OPENVI"], "tools", "scrcc"))
from classes import ENGINE_ROOT, LibraryClass
from vmdecode import PAGE_BASE

ATOM, POSTFIX, UNARY, MUL, ADD, REL, EQ, BAND = 0, 1, 2, 3, 4, 5, 6, 7
JUMPS, CONDITIONAL, TABLE_JUMP, RETURNS = (156, 157), range(159, 197), 158, (144, 145, 146)
TYPES = ["s8", "u8", "s16", "u16", "u32", "u64"]
STORES = ["u8", "u16", "u32", "u64", "ref"]
FRAME_EXTRA = 4           # a function has this many more local slots than its first instruction says
VALUE_ENGINE_SLOTS = {0x15: 2}
u16 = lambda o, at=0: struct.unpack_from("<H", o, at)[0]
u32 = lambda o, at=0: struct.unpack_from("<I", o, at)[0]
u64 = lambda o, at=0: struct.unpack_from("<Q", o, at)[0]
slots_of = lambda size: (size + 7) // 8


class E:
    def __init__(self, s, prec=ATOM, impure=False, t="", group=None, tmp=None, const=None):
        self.s, self.prec, self.impure, self.t = s, prec, impure, t
        self.group, self.tmp, self.const = group, tmp, const        # group: (Group, index); tmp: (name, slot)


class Group:
    """What a call or a load of several slots leaves on the stack"""
    def __init__(self, s, n, impure=True):
        self.s, self.n, self.impure = s, n, impure


class Insn:
    def __init__(self, pos, op, o, targets):
        self.pos, self.op, self.o, self.targets = pos, op, o, targets


class Program:
    """The script that is read: its instructions, classes, data and libraries"""
    def __init__(self, path, listing, cfg, script, libraries, aliases, natives, names):
        self.data, self.cfg, self.script = open(path, "rb").read(), cfg, script
        self.libraries, self.aliases, self.natives, self.names = libraries, aliases, natives, names
        n, table = u32(self.data, 0x144), u64(self.data, 0x148) - PAGE_BASE
        self.pages = [struct.unpack_from("<QIIII", self.data, table + 24 * k) for k in range(n)]
        self.own_classes = u32(self.data, 0x2C)
        self.targets, self.starts = {}, []
        for line in open(listing):
            start = re.match(r"F_([0-9a-f]+):", line)
            if start:
                self.starts.append(int(start[1], 16))
            m = re.match(r"\s+(\S+) (.*?)\s*; ([0-9a-f]+)$", line)
            if m and "L_" in m[2]:
                self.targets[int(m[3], 16)] = [int(x, 16) for x in re.findall(r"L_([0-9a-f]+)", m[2])]
        self.starts = sorted(set(self.starts))
        self.used_statics = {}
        self.used_natives, self.used_functions, self.used_classes = {}, set(), set()

    def body(self, start):
        later = [s for s in self.starts if s > start]
        end = later[0] if later else u32(self.data, 0xF8)
        pos, out = start, []
        while pos < end:
            op, o, length = self.script.insn(pos)
            out.append(Insn(pos, op, o, self.targets.get(pos, [])))
            pos += length
        return out

    def own_static(self, at, size):
        name = "static_%x" % at
        bitmap = u64(self.data, 0xF0) - PAGE_BASE + u32(self.data, 0x124)
        is_reference = self.data[bitmap + at // 64] >> (at // 8 % 8) & 1
        self.used_statics[name] = "var" if is_reference else "int"
        return name

    def alias(self, page):
        return self.aliases[self.pages[page][1]]

    def library(self, page):
        return self.libraries.libs[self.pages[page][1]]

    def class_name(self, cid):
        if cid & ENGINE_ROOT:
            return "engine[0x%x]" % (cid & 0xFFFF)
        if cid < self.own_classes:
            self.used_classes.add(cid)
            return self.names.cls(cid)
        page = self.page_of_class(cid)
        return "%s[0x%x]" % (self.alias(page), cid - self.pages[page][3])

    def page_of_class(self, cid):
        return next(k for k in range(1, len(self.pages)) if self.pages[k][3] <= cid < self.pages[k][4])

    def cls(self, cid):
        if cid < self.own_classes:
            return LibraryClass(self.data, cid), 0
        page = self.page_of_class(cid)
        return LibraryClass(self.library(page).script.data, cid - self.pages[page][3]), page

    def class_slots(self, cid):
        return slots_of(self.cls(cid)[0].size)

    def method_signature(self, cid, slot):
        """(argument slots, returned slots), or None for one of the engine or without code"""
        cls, page = self.cls(cid)
        target_page, at = cls.methods[slot]
        if target_page == 0xFF or at == 0xFFFFFFFF:
            return None
        if page == 0:
            return self.signature(target_page, at)
        library = self.library(page)
        if target_page == 0:
            return library.script.signature(at)
        table = u64(library.script.data, 0x148) - PAGE_BASE
        name = struct.unpack_from("<QIIII", library.script.data, table + 24 * target_page)[1]
        return self.libraries.libs[name].script.signature(at)

    def implementers(self, cid, slot):
        """What a method without code returns, from the classes that have code for it: the set of their returned slots"""
        page = self.page_of_class(cid)
        own = self.pages[page][1], cid - self.pages[page][3]
        if not hasattr(self, "implemented"):
            self.implemented = collections.defaultdict(set)
            for name in {p[1] for p in self.pages[1:]}:
                self.note_implemented(self.libraries.libs[name].script, name)
            self.note_implemented(self.script, 0)
        return self.implemented[own + (slot,)]

    def note_implemented(self, script, name):
        data = script.data
        count, table = u32(data, 0x2C), u64(data, 0x148) - PAGE_BASE
        pages = [struct.unpack_from("<QIIII", data, table + 24 * k) for k in range(u32(data, 0x144))]
        for index in range(count):
            c = LibraryClass(data, index)
            for cid, first in c.pairs:
                if cid & ENGINE_ROOT:
                    continue
                k = 0 if cid < count else next((k for k in range(1, len(pages)) if pages[k][3] <= cid < pages[k][4]), None)
                if k is None:
                    continue
                owner = (name if k == 0 else pages[k][1], cid if k == 0 else cid - pages[k][3])
                for slot in range(first, len(c.methods)):
                    page, at = c.methods[slot]
                    if page == 0xFF or at == 0xFFFFFFFF:
                        continue
                    where = script if page == 0 else self.libraries.libs[pages[page][1]].script
                    got = where.signature(at) if where else None
                    if got:
                        self.implemented[owner + (slot - first,)].add(got[1])

    def signature(self, page, at):
        return (self.script if page == 0 else self.library(page).script).signature(at)

    def wanted(self, starts, story):
        """All functions that these need, by calls, by their address and by the classes they make, without the story's"""
        seen, todo = [], list(starts)
        while todo:
            at = todo.pop()
            if at in seen or at in story:
                continue
            seen.append(at)
            for i in self.body(at):
                if i.op == 133 and i.o[0] == 0 or i.op == 126 and i.o[0] == 0:
                    todo.append(u32(i.o, 1))
                elif i.op == 134 and i.o[0] == 0:
                    todo.append(u16(i.o, 1))
                elif i.op in (151, 150, 141, 374, 375, 379) and u32(i.o) < self.own_classes:
                    todo += [at for page, at in self.cls(u32(i.o))[0].methods if page == 0]
        return sorted(seen)

    def blob(self, number):
        """The 4-byte values of a data array: {28 bits offset in the data block, 4 bits kind, bytes - 1}"""
        at, last = struct.unpack_from("<II", self.data, u64(self.data, 0x98) - PAGE_BASE + 8 * number)
        block = u64(self.data, 0xF0) - PAGE_BASE
        return struct.unpack_from("<%dI" % ((last + 1) // 4), self.data, block + (at & 0xFFFFFFF))


class Block:
    def __init__(self, insns):
        self.insns, self.succ, self.pred = insns, [], []
        self.entry, self.out, self.end = None, [], None


BINARY_OPS = {201: ("==", EQ), 202: ("same", 0), 205: (">", REL), 206: ("ugt", 0), 211: ("<", REL), 217: ("!=", EQ), 221: (">=", REL),
              227: ("<=", REL), 250: ("+", ADD), 254: ("-", ADD), 272: ("*", MUL), 288: ("&", BAND)}
COMPARE_JUMPS = {165: ("==", "!="), 169: ("!=", "=="), 173: (">", "<="), 179: (">=", "<"), 185: ("<", ">="), 191: ("<=", ">")}


class Lifter:
    def __init__(self, program, start):
        self.p, self.start = program, start
        self.nargs, self.nret = program.script.signature(start)
        self.lines, self.count = [], 0
        enter = program.script.insn(start)
        self.nlocals = 0 if enter[0] not in (131, 132, 398) else u16(enter[1], 1) if enter[0] == 398 else enter[1][0] & 15
        self.nlocals += FRAME_EXTRA
        self.arrays = {}                 # name of a struct variable -> its slots
        self.tests32, self.tests64 = set(), set()
        self.blocks = self.split(self.forget_caches(program.body(start)))
        self.kinds = {}
        self.structs = self.find_structs()
        self.arrays.update({"l%d" % first: n for first, n in self.structs.items() if n > 1})
        self.copied = set()              # blocks that get their structs as copies, as they differ by the way that leads there

    # --- blocks ---
    def forget_caches(self, body):
        """A delegate that is made once and kept in a static: we make it where it is needed instead.

        It keeps its object, also one without fields: with none the engine calls the function without a first argument."""
        out, k = [], 0
        while k < len(body):
            i = body[k]
            ops = [x.op for x in body[k:k + 9]]
            if ops[:2] == [431, 53] and len(ops) == 9 and ops[2] in (162, 163, 164) and ops[3:] == [128, 431, 126, 367, 53, 449] \
                    and i.o == body[k + 8].o:
                out += [Insn(i.pos, body[k + 4].op, body[k + 4].o, []), body[k + 5], body[k + 6]]
                k += 9
                continue
            out.append(i)
            k += 1
        return out

    def split(self, body):
        heads = {body[0].pos} | {t for i in body for t in i.targets}
        blocks, current = {}, None
        for i in body:
            if i.pos in heads or current is None:
                previous, current = current, Block([])
                blocks[i.pos] = current
                if previous and not previous.end:
                    previous.end, previous.succ = Insn(i.pos, 157, b"", [i.pos]), [i.pos]
            if i.op in JUMPS or i.op in CONDITIONAL or i.op in RETURNS or i.op == TABLE_JUMP:
                current.end, current.succ = i, list(i.targets)
                current.next = None
                last, current = current, None
                last.after = i
            else:
                current.insns.append(i)
        order = sorted(blocks)
        for n, at in enumerate(order):
            b = blocks[at]
            if b.end and (b.end.op in CONDITIONAL or b.end.op == TABLE_JUMP):
                b.succ = b.succ + [order[n + 1]]                     # the last one is where it falls through
        keep, todo = set(), [order[0]]
        while todo:
            at = todo.pop()
            if at not in keep:
                keep.add(at)
                todo += blocks[at].succ
        blocks = {at: blocks[at] for at in order if at in keep}
        for at, b in blocks.items():
            for s in dict.fromkeys(b.succ):
                blocks[s].pred.append(at)
        return blocks

    # --- structs in local variables ---
    def find_structs(self):
        """{first local: slots} of what is used by its address. Such a struct reaches up to the next local that is written by itself."""
        addressed, starts, spans = set(), set(), {}
        for b in self.blocks.values():
            for i in b.insns:
                if i.op in (22, 395):
                    addressed.add(i.o[0] if i.op == 22 else u16(i.o))
                elif 24 <= i.op <= 30 or i.op in (23, 32, 396, 260, 267):
                    starts.add(i.op - 24 if 24 <= i.op <= 30 else u16(i.o) if i.op == 396 else i.o[0])
                elif i.op in (31, 397, 493):
                    first, n = (u16(i.o), u16(i.o, 2)) if i.op == 397 else (i.o[0], 2 if i.op == 493 else i.o[1])
                    starts.add(first)
                    spans[first] = max(n, spans.get(first, 0))
        ends = sorted(addressed | starts | {self.nlocals})
        out = {}
        for first in addressed:
            after = [x for x in ends if x > first]
            out[first] = max((after[0] if after else first + 1) - first, spans.get(first, 1))
        return out

    def struct_of(self, n):
        return next(((first, n - first) for first, size in self.structs.items() if first <= n < first + size and size > 1), None)

    def local_text(self, n):
        found = self.struct_of(n)
        return "l%d.u64_%x" % (found[0], 8 * found[1]) if found else "l%d" % n

    def local(self, n):
        text = self.local_text(n)
        return E(text, POSTFIX if "." in text else ATOM, "." in text)

    # --- the stack ---
    def push(self, e):
        self.stack.append(e)

    def push_group(self, text, n, impure=True, t=""):
        if n == 1:
            self.push(E(text, POSTFIX, impure, t))
            return
        g = Group(text, n, impure)
        self.stack += [E("", group=(g, k), impure=impure) for k in range(n)]

    def temp(self, n=1):
        self.count += 1
        name = "t%d" % self.count
        if n > 1:
            self.arrays[name] = n
        return name

    def emit(self, text):
        self.out.append(("s", text))

    def slot_text(self, name, k):
        return name if name not in self.arrays else "%s.u64_%x" % (name, 8 * k)

    def spill_at(self, k):
        """Reads the stack's value k into a variable now, and everything that was to be read before it"""
        for j in range(k):
            if self.stack[j].impure and not (self.stack[j].group and self.stack[j].group[0] is (self.stack[k].group or [0])[0]):
                self.spill_at(j)
        e = self.stack[k]
        if e.tmp:
            name = self.temp()
            self.emit("%s = %s;" % (name, self.slot_text(*e.tmp)))
            self.stack[k] = E(name)
            return
        if e.group:
            g = e.group[0]
            name = self.temp(g.n)
            self.emit("%s = %s;" % (name, g.s))
            for j, x in enumerate(self.stack):
                if x.group and x.group[0] is g:
                    self.stack[j] = E(self.slot_text(name, x.group[1]), POSTFIX)
            return
        name = self.temp()
        if e.t:
            self.kinds[name] = e.t
        self.emit("%s = %s;" % (name, e.s))
        self.stack[k] = E(name, t=e.t)

    def spill(self, name=None):
        """Before a statement: what waits on the stack and could change by it is read first"""
        for k in range(len(self.stack)):
            e = self.stack[k]
            if e.impure or name and not e.tmp and re.search(r"\b%s\b" % name, e.s):
                self.spill_at(k)

    def pop(self):
        e = self.stack.pop()
        if e.group:
            self.stack.append(e)
            self.spill_at(len(self.stack) - 1)
            e = self.stack.pop()
        if e.tmp:
            return E(self.slot_text(*e.tmp), POSTFIX, True)
        return e

    def pop_many(self, n):
        """n values as arguments: a value of several slots stays in one piece when all of it is there"""
        if n == 0:
            return []
        for k in range(len(self.stack) - n, len(self.stack)):
            if self.stack[k].group and not self.whole(self.stack[len(self.stack) - n:], self.stack[k]):
                self.spill_at(k)
        taken = self.stack[len(self.stack) - n:]
        del self.stack[len(self.stack) - n:]
        out, k = [], 0
        while k < n:
            e = taken[k]
            if e.group:
                g = e.group[0]
                out.append(E(g.s, POSTFIX, g.impure))
                out[-1].slots = g.n
                k += g.n
                continue
            field = re.match(r"(l\d+)\.u64_0$", e.s) if not e.tmp else None
            if field:
                size = self.arrays[field[1]]
                if [x.s for x in taken[k:k + size]] == ["%s.u64_%x" % (field[1], 8 * j) for j in range(size)]:
                    out.append(E(field[1], ATOM, True))
                    out[-1].slots = size
                    k += size
                    continue
            if e.tmp and e.tmp[0] in self.arrays and e.tmp[1] == 0:
                size = self.arrays[e.tmp[0]]
                if [x.tmp for x in taken[k:k + size]] == [(e.tmp[0], j) for j in range(size)]:
                    out.append(E(e.tmp[0], ATOM, True))
                    out[-1].slots = size
                    k += size
                    continue
            out.append(E(self.slot_text(*e.tmp), POSTFIX, True) if e.tmp else e)
            out[-1].slots = 1
            k += 1
        return out

    @staticmethod
    def whole(taken, e):
        g = e.group[0]
        return [x.group[1] for x in taken if x.group and x.group[0] is g] == list(range(g.n))

    @staticmethod
    def at(e, prec):
        return "(%s)" % e.s if e.prec > prec else e.s

    def args(self, n):
        return ", ".join(e.s for e in self.pop_many(n))

    def value(self, n):
        """n slots as one expression, for a store or a return: a struct is put together in a variable first"""
        parts = self.pop_many(n)
        if len(parts) == 1:
            return parts[0].s
        self.spill()
        name = self.temp(n)
        at = 0
        for e in parts:
            size = e.slots
            self.emit("%s.%s_%x = %s;" % (name, "u64" if size == 1 else "blk%d" % (8 * size), 8 * at, e.s))
            at += size
        return name

    def finish(self, text, nret, t=""):
        if nret == 0:
            self.spill()
            self.emit(text + ";")
            return
        self.push_group(text, nret, True, t)

    # --- memory ---
    def base(self, e, offset):
        """What a field is read from: the variable itself for its own address"""
        if e.s.startswith("&") and re.match(r"&\w+$", e.s):
            name = e.s[1:]
            return name if name in self.arrays else "(%s)" % e.s
        return self.at(e, POSTFIX)

    def load(self, offset, kind):
        e = self.pop()
        if kind == "u64" and e.s.startswith("&") and offset == 0 and e.s[1:] not in self.arrays and re.match(r"&\w+$", e.s):
            self.push(E(e.s[1:], ATOM, True))
            return
        self.push(E("%s.%s_%x" % (self.base(e, offset), kind, offset), POSTFIX, True, "" if kind in ("u64", "ref") else "int"))

    def load_block(self, offset, size):
        e = self.pop()
        self.push_group("%s.blk%d_%x" % (self.base(e, offset), size, offset), slots_of(size))

    def store(self, offset, kind):
        v, p = self.pop_two()
        self.spill()
        self.emit("%s.%s_%x = %s;" % (self.base(p, offset), kind, offset, v.s))

    def pop_two(self):
        """The top value and the one below it, without changing the order in which they are read"""
        b, a = None, None
        got = self.pop_many(2)
        if len(got) != 2:
            raise ValueError("a value of two slots where two values are wanted")
        a, b = got
        return b, a

    def store_block(self, offset, size):
        n = slots_of(size)
        v = self.value(n) if n > 1 else self.pop().s
        p = self.pop()
        self.spill()
        self.emit("%s.blk%d_%x = %s;" % (self.base(p, offset), size, offset, v))

    def stack_field(self, n, offset, kind, size):
        parts = self.pop_many(n)
        at = 0
        for e in parts:
            if e.slots > 1 or 8 * at <= offset < 8 * (at + 1):
                if 8 * at <= offset and offset + size <= 8 * (at + e.slots):
                    break
            at += e.slots
        else:
            self.spill()
            name = self.temp(n)
            at = 0
            for e in parts:
                self.emit("%s.%s_%x = %s;" % (name, "u64" if e.slots == 1 else "blk%d" % (8 * e.slots), 8 * at, e.s))
                at += e.slots
            self.push_field(name, offset, kind, size)
            return
        offset -= 8 * at
        for other in parts:
            if other is not e and other.impure and "(" in other.s:
                raise ValueError("a call's value is thrown away")
        if e.slots == 1 and kind == "u64":
            self.push(e)
            return
        name = e.s
        if name not in self.arrays:
            self.spill()
            name = self.temp(e.slots)
            self.emit("%s = %s;" % (name, e.s))
        self.push_field(name, offset, kind, size)

    def push_field(self, name, offset, kind, size):
        base = name if name in self.arrays else "(&%s)" % name
        if kind == "blk":
            self.push_group("%s.blk%d_%x" % (base, size, offset), slots_of(size))
            return
        self.push(E("%s.%s_%x" % (base, kind, offset), POSTFIX, True, "" if kind == "u64" else "int"))

    # --- variables ---
    def pop_local(self, name):
        e = self.pop()
        self.spill(name.split(".")[0])
        if "." in name:
            self.emit("%s = %s;" % (name, e.s))
            return
        if e.t and self.kinds.get(name, e.t) == e.t:
            self.kinds[name] = e.t
        elif not e.t and e.const is None:
            self.kinds[name] = ""
        if name != e.s:
            self.emit("%s = %s;" % (name, e.s))

    def pop_locals(self, first, n):
        top = self.stack[-n:]
        g = top[0].group
        if g and g[1] == 0 and g[0].n == n and self.whole(top, top[0]):
            del self.stack[-n:]
            for k in range(n):
                self.spill(self.local_text(first + k).split(".")[0])
            found = self.struct_of(first)
            if found and found[1] + n <= self.structs[found[0]]:
                whole = n == self.structs[found[0]]
                self.emit("l%d%s = %s;" % (found[0], "" if whole else ".blk%d_%x" % (8 * n, 8 * found[1]), g[0].s))
                return
            t = self.temp(n)
            self.emit("%s = %s;" % (t, g[0].s))
            for k in range(n):
                self.emit("%s = %s.u64_%x;" % (self.local_text(first + k), t, 8 * k))
            return
        for k in reversed(range(n)):
            if self.stack[-1].group:
                self.spill_at(len(self.stack) - 1)
            self.pop_local(self.local_text(first + k))

    def constant(self, value, bits=32):
        name = self.p.names.constant(value)
        text = str(value) if value < 100000 else "-1" if value == 0xFFFFFFFF else name or "0x%08x" % value
        prec = ATOM
        if value == 0xFFFFFFFF:
            text = "0xffffffff"
        self.push(E(text, prec, False, "int" if bits == 32 else "", const=value))

    # --- instructions ---
    def step(self, i):
        op, o = i.op, i.o
        for part in (self.step_variables, self.step_constants, self.step_stack, self.step_memory, self.step_statics, self.step_arithmetic,
                     self.step_calls, self.step_objects, self.step_arrays):
            if part(op, o):
                return
        raise ValueError("instruction %d at %x is not handled" % (op, i.pos))

    def step_variables(self, op, o):
        if 2 <= op <= 6 or op == 1:
            self.push(E("a%d" % (op - 2 if op > 1 else o[0])))
        elif 13 <= op <= 19 or op in (12, 393):
            self.push(self.local(op - 13 if 13 <= op <= 19 else o[0] if op == 12 else u16(o)))
        elif op in (7, 8, 490):
            self.stack += [E("a%d" % (o[0] + k)) for k in range(2 if op == 490 else o[1])]
        elif op in (20, 21, 492, 394):
            first, n = (u16(o), u16(o, 2)) if op == 394 else (o[0], 2 if op == 492 else o[1])
            self.stack += [self.local(first + k) for k in range(n)]
        elif 24 <= op <= 30 or op in (23, 396):
            self.pop_local(self.local_text(op - 24 if 24 <= op <= 30 else o[0] if op == 23 else u16(o)))
        elif op == 9:
            self.pop_local("a%d" % o[0])
        elif op in (31, 397, 493):
            self.pop_locals(*((u16(o), u16(o, 2)) if op == 397 else (o[0], 2 if op == 493 else o[1])))
        elif op == 11:
            self.push(E("&a%d" % o[0], UNARY))
        elif op in (22, 395):
            self.push(E("&l%d" % (o[0] if op == 22 else u16(o)), UNARY))
        elif op == 32:
            self.pop_local(self.local_text(o[0]))
            self.push(self.local(o[0]))
        elif op in (260, 267):
            name = self.local_text(o[0])
            if "." in name:
                self.spill()
                self.emit("%s = %s %s 1;" % (name, name, "+" if op == 260 else "-"))
                return True
            self.spill(name)
            self.kinds.setdefault(name, "int")
            self.emit("%s %s 1;" % (name, "+=" if op == 260 else "-="))
        else:
            return False
        return True

    def step_constants(self, op, o):
        if 33 <= op <= 42:
            self.constant(op - 33)
        elif op == 45:
            self.constant(o[0])
        elif op == 46:
            self.constant(u32(o))
        elif op == 47:                             # a class by its number in the program: ours are others
            self.push(E("class_id(%s)" % self.p.class_name(u32(o)), POSTFIX, False, "int"))
        elif op == 48:
            self.constant(u64(o), 64)
        elif op == 49:
            for k in range(4):
                self.constant(o[k])
        elif op == 50:
            for k in range(4):
                self.constant(u32(o, 4 * k))
        elif op == 51:
            self.constant(1 << o[0], 32 if o[0] < 32 else 64)
        elif op == 126:
            self.push(E("&" + self.function(o[0], u32(o, 1)), UNARY))
        elif op == 153:
            self.push(E("typeof(%s)" % self.p.class_name(u32(o)), POSTFIX))
        elif op == 489:
            for k in range(1):
                x, y, z = (struct.unpack_from("<f", o, 4 * n)[0] for n in range(3))
                self.push_group("vec3(%s)" % ", ".join(self.p.names.real(v) for v in (x, y, z)), 2, False)
        else:
            return False
        return True

    def function(self, page, at):
        if page == 0:
            self.p.used_functions.add(at)
            return self.p.names.func(at)
        return "%s::func_%05x" % (self.p.alias(page), at)

    def new_struct(self, n, below):
        kept = self.stack[len(self.stack) - below:] if below else []
        del self.stack[len(self.stack) - below:]
        name = self.temp(n)
        self.spill_all_calls()
        self.emit("clear %s %d" % (name, n))
        self.stack += [E("", tmp=(name, k)) for k in range(n)]
        self.push(E("&" + name, UNARY))
        self.stack += kept

    def spill_all_calls(self):
        pass                             # a cleared variable changes nothing that waits

    def step_stack(self, op, o):
        if op in (0, 131, 132, 398):
            return True
        if op in (53, 54):
            n = 1 if op == 53 else o[0]
            for k in range(len(self.stack) - n, len(self.stack)):
                e = self.stack[k]
                if e.prec > ATOM and not (e.s.startswith("&") and e.prec == UNARY) or e.impure or e.group or e.tmp:
                    self.spill_at(k)
            self.stack += [E(e.s, e.prec, e.impure, e.t, const=e.const) for e in self.stack[len(self.stack) - n:]]
        elif op == 128:
            e = self.stack.pop()
            if e.group and any(x.group and x.group[0] is e.group[0] for x in self.stack):
                return True                          # the rest of the group is thrown away as well, or read by itself
            text = e.group[0].s if e.group else e.s
            if (e.impure or e.group) and not e.tmp and "(" in text:
                self.spill()
                self.emit(text + ";")
        elif op == 129:
            for _ in range(o[0]):
                self.step_stack(128, b"")
        elif op == 130:
            n = o[0]
            for k in range(len(self.stack) - n, len(self.stack)):
                if self.stack[k].impure and not self.stack[k].tmp:
                    self.spill_at(k)
            self.stack.insert(len(self.stack) - n, self.stack.pop())
        elif op in (143, 249):
            k = len(self.stack) - o[0]
            if self.stack[k].impure or self.stack[k].group:
                self.spill_at(k)
            e = self.stack[k]
            if op == 143:
                self.stack[k] = E("ptradd(%s, 8)" % e.s, POSTFIX)
            else:
                rest, self.stack = self.stack[k + 1:], self.stack[:k + 1]
                self.load(0, "u64")
                self.stack += rest
        elif op == 368:
            self.new_struct(o[0], o[1] - 1 if o[1] else 0)
        elif op == 472:
            n = o[0]
            parts = self.pop_many(n)
            self.spill()
            name = self.temp(n)
            at = 0
            for e in parts:
                if n == 1:
                    self.emit("%s = %s;" % (name, e.s))
                else:
                    self.emit("%s.%s_%x = %s;" % (name, "u64" if e.slots == 1 else "blk%d" % (8 * e.slots), 8 * at, e.s))
                at += e.slots
            self.stack += [E("", tmp=(name, k)) for k in range(n)]
            self.push(E("&" + name, UNARY))
        else:
            return False
        return True

    def step_memory(self, op, o):
        for first, extra, wide in ((56, 8, 0), (66, 24, 0), (80, 0, 0), (403, 8, 1), (418, 0, 1), (237, 0, 2)):
            if first <= op < first + (5 if first in (56, 80) else 6):
                self.load(extra + (0 if wide == 2 else u16(o) if wide else o[0]), TYPES[op - first])
                return True
        for first, extra, wide in ((99, 8, 0), (107, 24, 0), (113, 0, 0), (434, 8, 1), (440, 0, 1), (244, 0, 2)):
            if first <= op < first + 5:
                self.store(extra + (0 if wide == 2 else u16(o) if wide else o[0]), STORES[op - first])
                return True
        blocks = {64: (8, 0), 72: (24, 0), 88: (0, 0), 409: (8, 1), 424: (0, 1)}
        puts = {104: (8, 0), 112: (24, 0), 118: (0, 0), 439: (8, 1), 445: (0, 1)}
        if op in (62, 86):
            self.load(o[0] + (8 if op == 62 else 0), "u64")
        elif op in (381, 460):
            self.load(8, "u32")
        elif op in (61, 63, 85, 87):
            self.push(E("a0"))
            self.load(o[0] + (8 if op < 64 else 0), "u32" if op in (61, 85) else "u64")
        elif op in (65, 89, 372, 410, 425):
            offset = {65: 8, 89: 0, 372: 8, 410: 8, 425: 0}[op] + (0 if op == 372 else u16(o) if op > 400 else o[0])
            e = self.pop()
            self.push(e if offset == 0 else E("ptradd(%s, %d)" % (e.s, offset), POSTFIX, e.impure))
        elif op in blocks:
            extra, wide = blocks[op]
            self.load_block(extra + (u16(o) if wide else o[0]), u16(o, 2) if wide else o[1])
        elif op in puts:
            extra, wide = puts[op]
            self.store_block(extra + (u16(o) if wide else o[0]), u16(o, 2) if wide else o[1])
        elif op == 243:
            self.load_block(0, u16(o))
        elif op in (496, 498, 500):
            self.store_block(o[0] + {496: 8, 498: 24, 500: 0}[op], 16)
        elif 73 <= op <= 78:
            kind = TYPES[op - 73]
            self.stack_field(o[0], o[1], kind, int(kind[1:]) // 8)
        elif op == 79:
            self.stack_field(o[0], o[1], "blk", o[2])
        elif op == 268:
            p = self.pop()
            self.spill()
            place = "%s.u32_%x" % (self.base(p, 0), o[0] + 8)
            self.emit("%s = %s - 1;" % (place, place))
        elif op == 98:
            self.push_group("builtin_data(%d)" % o[0], 2, False)
        elif op == 377:
            p = self.pop()
            self.spill()
            self.emit("memset(%s, 0, %d);" % (p.s, u16(o)))
        elif op == 378:
            self.push(E("memeq(%d, %s)" % (u16(o), self.args(2)), POSTFIX, True, "int"))
        else:
            return False
        return True

    def step_statics(self, op, o):
        if op == 427:
            self.push(E("%s::static1_%x" % (self.p.alias(o[0]), u32(o, 1)), POSTFIX, True, "int"))
        elif op in (95, 431, 96, 432):
            page = o[0]
            at = o[1] if op in (95, 96) else u32(o, 1)
            size = 8 if op in (95, 431) else o[2] if op == 96 else u16(o, 5)
            if page == 0:
                self.push(E(self.p.own_static(at, size), ATOM, True, "int" if size == 4 else ""))
                return True
            self.push_group("%s::static%s_%x" % (self.p.alias(page), "" if size == 8 else size, at), slots_of(size), True,
                            "int" if size == 4 else "")
        elif op in (124, 449, 450) and o[0] == 0:
            at = o[1] if op == 124 else u32(o, 1)
            v = self.pop()
            self.spill()
            self.emit("%s = %s;" % (self.p.own_static(at, 8 if op != 450 else u16(o, 5)), v.s))
        elif op == 449:
            v = self.pop()
            self.spill()
            self.emit("%s::static_%x = %s;" % (self.p.alias(o[0]), u32(o, 1), v.s))
        else:
            return False
        return True

    def step_arithmetic(self, op, o):
        if op in BINARY_OPS:
            text, prec = BINARY_OPS[op]
            b, a = self.pop_two()
            if prec == 0:
                self.push(E("%s(%s, %s)" % (text, a.s, b.s), POSTFIX, a.impure or b.impure, "int"))
            else:
                self.push(E("%s %s %s" % (self.at(a, prec), text, self.at(b, prec - 1)), prec, a.impure or b.impure, "int"))
        elif op == 366:
            self.stack[-1].double = True             # compared with a number that has more digits: a float is close enough
        elif op in (209, 215, 216):
            b, a = self.pop_two()
            sides = [self.real(e, op == 216) for e in (a, b)]
            self.push(E("%s %s %s" % (sides[0], ">" if op == 209 else "<", sides[1]), REL, a.impure or b.impure, "int"))
        elif op in (258, 265):
            a = self.pop()
            self.push(E("%s %s 1" % (self.at(a, ADD), "+" if op == 258 else "-"), ADD, a.impure, "int"))
        elif op in (199, 200):
            a = self.pop()
            self.push(E("%s != 0" % self.at(a, EQ - 1), EQ, a.impure, "int"))
        elif op in (197, 198):
            a = self.pop()
            self.push(E("!%s" % self.at(a, UNARY), UNARY, a.impure, "int"))
        elif op in (234, 235):
            c = self.pop()
            no, yes = (o[0], o[1]) if op == 234 else (u32(o), u32(o, 4))
            self.spill()
            name = self.temp()
            self.kinds[name] = "int"
            text = lambda v: self.p.names.constant(v) or (str(v) if v < 100000 else "0x%08x" % v)
            self.out.append(("if", self.test(c, True), [("s", "%s = %s;" % (name, text(yes)))], [("s", "%s = %s;" % (name, text(no)))]))
            self.push(E(name, t="int"))
        elif op == 488:
            self.push_group("vec3(%s)" % self.args(3), 2, True)
        else:
            return False
        return True

    def real(self, e, double):
        """One side of a comparison of floats: a number is written as the float that its bits are"""
        if e.const is None:
            return self.at(e, REL - 1)
        number = struct.unpack("<d", struct.pack("<Q", e.const))[0] if double else struct.unpack("<f", struct.pack("<I", e.const))[0]
        return self.p.names.real(struct.unpack("<f", struct.pack("<f", number))[0])

    def test(self, e, narrow):
        """A value as a condition: 32 bits of it (narrow), or all 64"""
        if re.match(r"\w+$", e.s) and e.const is None:
            (self.tests32 if narrow else self.tests64).add(e.s)
            return e.s
        if narrow and e.t != "int":
            return "int(%s)" % e.s
        return e.s

    def step_calls(self, op, o):
        if op in (133, 134):
            page, at = o[0], u32(o, 1) if op == 133 else u16(o, 1)
            nargs, nret = self.p.signature(page, at)
            self.finish("%s(%s)" % (self.function(page, at), self.args(nargs)), nret)
        elif op == 139:
            rva, nargs, nret = u32(o), o[4], o[5]
            name = self.p.natives.get(rva) or "native_%08x" % rva
            self.p.used_natives[rva] = (name, nargs, nret)
            self.finish("%s(%s)" % (name, self.args(nargs)), nret)
        elif op in (135, 136, 399):
            nargs, cid, slot = o[0], u32(o, 1) if op != 136 else u16(o, 1), o[3] if op == 136 else o[5] if op == 135 else u16(o, 5)
            signature = self.p.method_signature(cid, slot)
            nret = signature[1] if signature else self.p.names.returns(cid, slot, self.p)
            parts = self.pop_many(nargs)
            what = "vcall(" if signature else "vcall_open(%d, " % nret
            self.finish("%s%s)" % (what, ", ".join([parts[0].s, self.p.class_name(cid), str(slot)] + [x.s for x in parts[1:]])), nret)
        elif op == 137:
            nret = self.p.names.engine_returns(o[1], o[2])
            self.finish("engine_vcall(%d, 0x%x, %d, %s)" % (nret, o[1], o[2], self.args(o[0])), nret)
        elif op == 138:
            argc, retc = self.p.names.engine(o[1], o[0])
            values = self.args(argc)
            self.finish("engine_call(0x%x, %d%s)" % (o[1], o[0], ", " + values if values else ""), retc)
        elif op == 140:
            nargs, nret = u16(o), u16(o, 2)
            self.finish("call_delegate(%d, %s)" % (nret, self.args(nargs)), nret)
        elif op in (367, 369):
            argc, _ = self.p.names.engine(o[1], o[0])
            values = self.args(argc - 1)
            if op == 369 and o[1] == 0x15 and o[0] == 1:
                self.push_group("guid(%s)" % values, 2)
                return True
            n = 1 if op == 367 else VALUE_ENGINE_SLOTS[o[1]]
            self.push_group("engine_new(0x%x, %d%s)" % (o[1], o[0], ", " + values if values else ""), n)
        else:
            return False
        return True

    def step_objects(self, op, o):
        cid = u32(o) if len(o) >= 4 else 0
        if op == 151:
            below = o[4] - 1 if o[4] else 0
            kept = self.stack[len(self.stack) - below:] if below else []
            for k in range(len(self.stack) - below, len(self.stack)):
                if self.stack[k].impure:
                    self.spill_at(k)
            kept = self.stack[len(self.stack) - below:] if below else []
            del self.stack[len(self.stack) - below:]
            self.spill()
            name = self.temp()
            self.emit("%s = new %s();" % (name, self.p.class_name(cid)))
            self.stack += [E(name), E(name)] + kept
        elif op == 374:
            k = len(self.stack) - max(o[4], 1)
            self.spill_at(k)
            self.stack[k] = E("box_copy(%s, %s)" % (self.p.class_name(cid), self.stack[k].s), POSTFIX, True)
        elif op == 375:
            self.store_block(0, 8 * self.p.class_slots(cid)) if self.p.class_slots(cid) > 1 else self.store(0, "u64")
        elif op == 141:
            self.push(E("cast(%s, %s)" % (self.p.class_name(cid), self.pop().s), POSTFIX, True))
        elif op == 147:
            self.push(E("box_engine(%d, %s)" % (o[0], self.pop().s), POSTFIX, True))
        elif op == 149:
            self.push(E("box_value(%d, %s)" % (o[0], self.pop().s), POSTFIX, True))
        elif op == 379:
            self.push(E("box(%s, %s)" % (self.p.class_name(cid), self.pop().s), POSTFIX, True))
        elif op == 150:
            n = max(self.p.class_slots(cid), 1)
            self.push(E("new_with(%s, %s)" % (self.p.class_name(cid), self.args(n)), POSTFIX, True))
        elif op == 380:
            number = self.stack.pop().const
            self.spill_at(len(self.stack) - 1)
            array = self.pop()
            for k, v in enumerate(self.p.blob(number)):
                self.constant(v)
                self.emit("aset(%s, %d, %s);" % (array.s, k, self.stack.pop().s))
        else:
            return False
        return True

    def element_slots(self):
        """An array of structs does not say how large they are: what is done with the element next does"""
        after = self.following
        if after.op in (104, 112, 118):
            return slots_of(after.o[1])
        if after.op in (31, 493):
            return 2 if after.op == 493 else after.o[1]
        if after.op == 397:
            return u16(after.o, 2)
        if 73 <= after.op <= 79:
            return after.o[0]
        raise ValueError("how large the elements are is not clear at %x (then %d)" % (after.pos, after.op))

    def step_arrays(self, op, o):
        if op in (154, 155):
            i, a = self.pop_two()
            self.push(E("%s(%s, %s)" % ("aget" if op == 154 else "aref", a.s, i.s), POSTFIX, True))
        elif op in (148, 390, 391, 392):
            v = self.value(o[0] if op == 392 else 1)
            i, a = self.pop_two()
            self.spill()
            self.emit("%s(%s, %s, %s);" % ({148: "aset_ref", 390: "aset", 391: "aset64", 392: "asetblk"}[op], a.s, i.s, v))
        elif op == 387:
            i, a = self.pop_two()
            n = self.element_slots()
            self.push_group("agetblk(%d, %s, %s)" % (n, a.s, i.s), n)
        else:
            return False
        return True

    # --- the order of the blocks: a tree of the blocks that every way to a block goes through ---
    def order(self):
        done, out = set(), []

        def visit(at):
            stack = [(at, iter(self.blocks[at].succ))]
            done.add(at)
            while stack:
                here, rest = stack[-1]
                step = next((s for s in rest if s not in done), None)
                if step is None:
                    out.append(here)
                    stack.pop()
                    continue
                done.add(step)
                stack.append((step, iter(self.blocks[step].succ)))

        visit(next(iter(self.blocks)))
        out.reverse()
        self.rank = {at: k for k, at in enumerate(out)}
        self.parent = {out[0]: None}
        changed = True
        while changed:
            changed = False
            for at in out[1:]:
                known = [q for q in self.blocks[at].pred if q in self.parent]
                best = known[0]
                for q in known[1:]:
                    a = best
                    while a != q:
                        while self.rank[a] > self.rank[q]:
                            a = self.parent[a]
                        while self.rank[q] > self.rank[a]:
                            q = self.parent[q]
                    best = a
                if self.parent.get(at, -1) != best:
                    self.parent[at], changed = best, True
        return out

    def above(self, a, b):
        while b is not None and b != a:
            b = self.parent[b]
        return b == a

    def find_loops(self, order):
        self.loops = {}
        for at in order:
            for s in self.blocks[at].succ:
                if self.above(s, at):
                    members, todo = self.loops.setdefault(s, {s}), [at]
                    while todo:
                        m = todo.pop()
                        if m not in members:
                            members.add(m)
                            todo += self.blocks[m].pred
        self.children = {at: [] for at in order}
        for at in order[1:]:
            self.children[self.parent[at]].append(at)

    # --- one block ---
    def lift_block(self, at):
        b = self.blocks[at]
        self.out, self.stack = [], list(b.entry or [])
        for i, self.following in zip(b.insns, b.insns[1:] + [b.end]):
            self.step(i)
        end = b.end
        b.cond = None
        if end.op in RETURNS:
            if end.op == 144:
                self.spill()
                self.emit("return;")
            else:
                self.emit("return %s;" % self.value(1 if end.op == 145 else end.o[0]))
        elif end.op in CONDITIONAL:
            b.cond = self.condition(end)
        elif end.op == TABLE_JUMP:
            self.spill_at(len(self.stack) - 1) if not re.match(r"\w+$", self.stack[-1].s) else None
            b.cond = self.pop().s
            self.tests32.add(b.cond)
        for k, e in enumerate(self.stack):
            if e.impure and not e.tmp or e.group:
                kept = self.out_condition_guard(b)
                self.spill_at(k)
                self.restore(b, kept)
        b.out, b.exit = self.out, self.stack

    def out_condition_guard(self, b):
        """A condition that reads something must be read after what waits on the stack: true as long as the stack is read first"""
        return b.cond

    def restore(self, b, kept):
        b.cond = kept

    def condition(self, end):
        """(the text if it falls through, the text if it jumps)"""
        op = end.op
        if op <= 164:
            e = self.pop()
            jump_if_zero, narrow = op <= 161, op not in (161, 164)
            if e.prec in (EQ, REL) and e.t == "int":
                yes, no = e.s, self.negated(e.s)
            else:
                yes = self.test(e, narrow)
                no = yes[1:] if yes.startswith("!") else "!" + (yes if e.prec <= POSTFIX or yes.startswith("int(") else "(%s)" % yes)
            return (yes, no) if jump_if_zero else (no, yes)
        b, a = self.pop_two()
        if op in COMPARE_JUMPS:
            jump, fall = COMPARE_JUMPS[op]
            pair = [self.at(a, REL - 1 if x not in ("==", "!=") else REL) + " %s " % x + self.at(b, REL - 1) for x in (fall, jump)]
            return tuple(pair)
        if op == 184:
            x, y = self.real(a, True), self.real(b, True)
            return "%s < %s" % (x, y), "%s >= %s" % (x, y)
        name = {166: "same", 170: "!same", 174: "ugt", 180: "uge"}[op]
        text = "%s(%s, %s)" % (name, a.s, b.s)
        return ("!" + text if not text.startswith("!") else text[1:], text)

    @staticmethod
    def negated(text):
        """The opposite of one comparison"""
        depth = 0
        for k, c in enumerate(text):
            depth += (c == "(") - (c == ")")
            if depth == 0:
                m = re.match(r" (==|!=|<=|>=|<|>) ", text[k:])
                if m:
                    other = {"==": "!=", "!=": "==", "<": ">=", ">=": "<", ">": "<=", "<=": ">"}[m[1]]
                    return "%s %s %s" % (text[:k], other, text[k + len(m[0]):])
        return "!(%s)" % text

    def hand_over(self, at, to):
        """What the stack holds at the end of a block, for the next: in the block's own variables where several ways lead there"""
        b, n = self.blocks[at], self.blocks[to]
        if len(n.pred) == 1 and to not in self.loops:
            n.entry = list(b.exit)
            return []
        if n.entry is None:
            copied = to in self.copied
            n.entry = [E("", tmp=e.tmp) if e.tmp and not copied else e if re.match(r"&t\d+$", e.s) and not copied else E("p%x_%d" % (to, k))
                       for k, e in enumerate(b.exit)]
        if len(n.entry) != len(b.exit):
            raise ValueError("%x hands %d values to %x, which wants %d" % (at, len(b.exit), to, len(n.entry)))
        moves = []
        for mine, theirs in zip(b.exit, n.entry):
            if theirs.tmp or theirs.s.startswith("&"):
                if mine.tmp != theirs.tmp or mine.s != theirs.s:
                    self.copied.add(to)
                    raise Differs(to)
                continue
            text = self.slot_text(*mine.tmp) if mine.tmp else mine.s
            if text != theirs.s:
                moves.append((theirs.s, text))
                if mine.t:
                    self.kinds.setdefault(theirs.s, mine.t)
                    if self.kinds[theirs.s] != mine.t:
                        self.kinds[theirs.s] = ""
                else:
                    self.kinds[theirs.s] = ""
        names = [t for t, _ in moves]
        if any(re.search(r"\b%s\b" % t, text) for k, (_, text) in enumerate(moves) for t in names[:k]):
            raise ValueError("the values handed to %x swap places" % to)
        return [("s", "%s = %s;" % m) for m in moves]

    # --- blocks as statements ---
    def is_merge(self, at):
        forward = [q for q in self.blocks[at].pred if not self.above(at, q)]
        return len(forward) > 1 or at in self.after_loop

    def tree(self, at, fall, loop):
        """The statements of a block and of all below it. fall: where the text goes on by itself; loop: (its first block, what follows it)"""
        b = self.blocks[at]
        merges = [c for c in self.children[at] if self.is_merge(c)]
        if at in self.loops and at not in self.open:
            members = self.loops[at]
            outside = [c for c in self.below(at) if c not in members and any(q in members for q in self.blocks[c].pred)]
            outside = sorted(set(outside), key=self.rank.get)
            keep = []
            for c in outside:
                self.after_loop.add(c)
                parent = self.parent[c]
                if c in self.children[parent]:
                    self.children[parent].remove(c)
                keep.append(c)
            extra = [c for c in self.children[at] if c not in members]
            for c in extra:
                self.children[at].remove(c)
            keep = sorted(set(keep + extra), key=self.rank.get)
            self.open.add(at)
            follow = keep[0] if keep else fall
            body = self.tree(at, at, (at, follow))
            if body and body[-1] == ("s", "continue;"):
                body.pop()
            out = [("label", at), ("while", "1", body)]
            return out + self.sequence(keep, fall, loop)
        out = list(self.lifted(at))
        after = merges[0] if merges else fall
        out += self.leave(at, after, loop)
        return out + self.sequence(merges, fall, loop)

    def sequence(self, blocks, fall, loop):
        out = []
        for k, c in enumerate(blocks):
            out.append(("label", c))
            out += self.tree(c, blocks[k + 1] if k + 1 < len(blocks) else fall, loop)
        return out

    def below(self, at):
        out, todo = [], [at]
        while todo:
            here = todo.pop()
            out.append(here)
            todo += self.children[here]
        return out

    def lifted(self, at):
        self.lift_block(at)
        return self.blocks[at].out

    def go(self, at, to, fall, loop):
        moves = self.hand_over(at, to)
        if to in self.children[at] and not self.is_merge(to) and to not in self.after_loop:
            return moves + self.tree(to, fall, loop)
        if to == fall:
            if loop and to == loop[0]:
                return moves + [("s", "continue;")]
            return moves
        if loop and to == loop[0]:
            return moves + [("s", "continue;")]
        if loop and to == loop[1]:
            return moves + [("s", "break;")]
        self.gotos.add(to)
        return moves + [("goto", to)]

    def leave(self, at, fall, loop):
        b = self.blocks[at]
        if b.end.op in RETURNS:
            return []
        if b.end.op in JUMPS:
            return self.go(at, b.succ[0], fall, loop)
        if b.end.op == TABLE_JUMP:
            return self.table(at, fall, loop)
        jump, through = b.succ
        if jump == through:
            return self.go(at, jump, fall, loop)
        first = self.go(at, through, fall, loop)
        second = self.go(at, jump, fall, loop)
        if not first:
            return [("if", b.cond[1], second, [])] if second else []
        return [("if", b.cond[0], first, second)]

    def table(self, at, fall, loop):
        b, cases = self.blocks[at], {}
        for value, to in enumerate(b.succ[:-1]):
            cases.setdefault(to, []).append(value)
        default = b.succ[-1]
        out = self.go(at, default, fall, loop) if default not in cases else []
        for to, values in reversed(list(cases.items())):
            if to == default:
                continue
            test = " || ".join("%s == %d" % (b.cond, v) for v in values)
            out = [("if", test, self.go(at, to, fall, loop), out)]
        return out

    # --- the whole function ---
    def lift(self):
        while True:
            try:
                return self.lift_once()
            except Differs:
                self.count, self.kinds, self.tests32, self.tests64 = 0, {}, set(), set()
                self.arrays = {"l%d" % first: n for first, n in self.structs.items() if n > 1}
                for b in self.blocks.values():
                    b.entry = None

    def lift_once(self):
        order = self.order()
        self.find_loops(order)
        self.after_loop, self.open, self.gotos = set(), set(), set()
        body = self.tree(order[0], None, None)
        return Function(self, body)


class Differs(Exception):
    """The ways that lead to a block bring different structs: it needs copies"""


class Function:
    def __init__(self, lifter, body):
        self.l, self.body = lifter, body
        self.fix_labels(body)

    def fix_labels(self, items):
        items[:] = [i for i in items if i[0] != "label" or i[1] in self.l.gotos]
        for i in items:
            if i[0] == "if":
                self.fix_labels(i[2])
                self.fix_labels(i[3])
            if i[0] == "while":
                self.fix_labels(i[2])
