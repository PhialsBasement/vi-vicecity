"""Runs script code with the libraries' real classes: objects have a class, methods are looked up in it, delegates, dictionaries and finished tasks work.
What belongs to the game itself is answered by natives(); an engine function that is missing here stops the run by its name.
machine.py runs one function with made-up answers instead, to compare it with Rockstar's. usage: see test_story.py"""
import os
import re
import struct
import sys

import check as K
import machine as M
from check import (ARCHIVE, CFG, LISTING, PAGE_NAMES, STORY, Code, Libraries, LibraryClass, Names, Program, Script, VmConfig, natives_by_address)
from classes import u32 as _u32, u64 as _u64
from machine import *
from machine import bits, double, is_variable, signed, single, value

B, S = os.environ["STORY_BIN"], os.environ["STORY_ASM"]            # our script, and its listing
ELEMENT, STACK = M.ELEMENT, M.STACK
M.MOST_STEPS, M.DEEPEST = 10**9, 10**6
sys.setrecursionlimit(100000)
CLASS, FUNCTION, ROOT = K.CLASS, K.FUNCTION, 0x80000000
OBJECTS = 1 << 44

def load():
    cfg=VmConfig(CFG); libraries,names=Libraries(ARCHIVE,cfg),Names(); data,ours=open(STORY,'rb').read(),open(B,'rb').read()
    program=Program(STORY,LISTING,cfg,Script(data,cfg),libraries,PAGE_NAMES,natives_by_address(),names); program.implementers(program.pages[1][3],0)
    every={h:Code(l.script.data,cfg,libraries,h) for h,l in libraries.libs.items() if l.script}; every['program']=program
    c=Code(ours,cfg,libraries,0)
    for x in [c]+list(every.values()):
        if x is not program: x.all,x.names,x.engine=every,names,names.engine_table
    P,at={},0
    for line in open(S):
        if line.startswith('F_'): P[line.strip()[2:-1]]=at
        elif re.match(r'    op\d+',line): at+=c.script.insn(at)[2]
    return c,P,names


import operator as _o
def s64(v): v &= MASK; return v - (1 << 64) if v >> 63 else v
def as_kind(k, a, b):
    f = {'i': signed, 'u': lambda v: v & MASK32, 'l': s64, 'm': lambda v: v & MASK, 'f': single, 'd': M.double}[k]; return f(a), f(b)
COMPARE = {'==': _o.eq, '!=': _o.ne, '>': _o.gt, '>=': _o.ge, '<': _o.lt, '<=': _o.le}
def two_values(op, a, b):
    if op <= 232:
        which, sub = (('==', op - 201) if op < 205 else ('>', op - 205) if op < 211 else ('<', op - 211) if op < 217 else ('!=', op - 217) if op < 221 else ('>=', op - 221) if op < 227 else ('<=', op - 227))
        return int(COMPARE[which](*as_kind(('ilfd' if which in ('==', '!=') else 'iulmfd')[sub], a, b)))
    if 288 <= op <= 293:
        v = (_o.and_, _o.or_, _o.xor)[(op - 288) // 2](a, b); return v & (MASK32 if op % 2 == 0 else MASK)
    if op >= 321:
        kinds = 'iulmf'; f = max if op < 326 else min; k = kinds[(op - 321) % 5]; v = f(*as_kind(k, a, b))
        return bits(v) if k == 'f' else v & (MASK32 if k in 'iu' else MASK)
    if op >= 296:
        n = b & (31 if op in (296, 298, 299) else 63)
        return {296: a << n & MASK32, 297: a << n & MASK, 298: signed(a) >> n & MASK32, 299: (a & MASK32) >> n, 300: s64(a) >> n & MASK, 301: (a & MASK) >> n}[op]
    if op < 276:
        f = _o.add if op < 254 else _o.sub if op < 258 else _o.mul; k = 'ilfd'[(op - 250) % 4 if op < 258 else op - 272]
    else:
        k = 'iulmfd'[(op - 276) % 6]; x, y = as_kind(k, a, b)
        def f(x, y):
            if k in 'fd': return 0.0 if y == 0 else x / y if op < 282 else M_fmod(x, y)
            if y == 0: raise Unknown('division by 0')
            q = abs(x) // abs(y) * (1 if (x < 0) == (y < 0) else -1); return q if op < 282 else x - q * y
    v = f(*as_kind(k, a, b))
    return bits(v) if k == 'f' else u64(struct.pack('<d', v)) if k == 'd' else v & (MASK32 if k in 'iu' else MASK)
from math import fmod as M_fmod

class Alive(Machine):
    lenient = True                                       # while the libraries fill their statics, some ask the game's interface, which is not here
    def __init__(self, code, engine):
        Machine.__init__(self, code, 1, engine, 0)
        self.top, self.records, self.natives_seen, self.sizes = OBJECTS, {}, {}, {}
        self.program = code
    def number(self, *k): return 0
    def event(self, *w): pass
    def slot(self, at): return self.memory.get(at, 0)
    def allocate(self, slots, kind):
        at = self.top; self.top += 8 * slots + 64; self.memory[at] = kind; return at
    def make(self, *what):
        if what[0] == 'array':
            at = self.allocate(ELEMENT // 8 * (what[2] + 2), what[1]); self.memory[at + 8] = what[2]; self.sizes[at] = what[2]; return at
        if what[0] in ('box', 'copy'):
            at = self.allocate(80, what[1])
            if what[0] == 'copy': 
                for k in range(64): self.memory[at + 8 + 8 * k] = self.slot(what[2] + 8 * k) if isinstance(what[2], int) else 0
            else:
                for k, v in enumerate(what[2]): self.memory[at + 8 + 8 * k] = v
            return at
        if what[0] == 'engine new':
            at = self.allocate(16, ROOT | what[1])
            for k, v in enumerate(what[3]): self.memory[at + 8 + 8 * k] = v
            return at
        return self.allocate(96, what[1])
    def plain(self, v): return v
    # --- classes ---
    def code_of(self, owner): return self.program if owner == 0 else self.program.all[owner]
    def record(self, kind):
        if kind not in self.records:
            n = kind - CLASS; owner, index = n >> 24, n & 0xFFFFFF
            code = self.code_of(owner); c = LibraryClass(code.data, index)
            pairs = {}
            for x, at in c.pairs: pairs.setdefault(code.class_number(x), at)
            self.records[kind] = code, c, pairs
        return self.records[kind]
    def handed(self, c, slot, args):
        table = _u64(c.data, c.rec + 0x58) - K.PAGE_BASE                    # a struct's own method gets what is behind the box's header
        return [args[0] + 8] + args[1:] if _u64(c.data, table + 8 * slot) >> 40 & 1 else args
    def is_a(self, at, kind):
        have = self.slot(at)
        if have == kind: return True
        if have & ROOT and have < 1 << 33: return False
        return kind in self.record(have)[2]
    def method(self, at, kind, slot, args, count):
        if at == 0 and self.lenient: return self.outside(('no object', kind, slot), args, count)
        if at == 0: raise Unknown('method %s.%d of no object, from %s' % (hex(kind), slot, self.where()))
        have = self.slot(at)
        if not have or have < 1 << 33: return self.outside(('method', kind, slot, have), args, count)
        code, c, pairs = self.record(have)
        if have != kind and kind not in pairs: raise Unknown('%s is no %s (method %d) from %s' % (hex(have), hex(kind), slot, self.where()))
        slot += 0 if have == kind else pairs[kind]
        page, start = c.methods[slot]
        if page == 0xFF: return self.engine_method(start, args, count)
        return self.run(code.other(page), start, self.handed(c, slot, args))
    def where(self): return '%s:%05x' % (self.code.name if isinstance(self.code.name, str) else hex(self.code.name), self.next)
    def engine_method(self, start, args, count):
        if start in (1, 2, 4, 6): return self.engine_function(0, start, args, count)
        if start < 0xFFFF: return self.engine_function(start >> 8, start & 0xFF, args, count)
        raise Unknown('engine method %x from %s' % (start, self.where()))
    def run(self, code, start, args):
        kept = self.a, self.l, self.code, self.depth, self.next, self.stack, self.frame
        self.frame += 0x10000
        out = [value(v) for v in self.call(code, start, args, self.depth + 1)]
        self.a, self.l, self.code, self.depth, self.next, self.stack, self.frame = kept
        return out
    def direct(self, page, at, args, nret):
        return self.run(self.code.other(page), at, args)
    # --- delegates: {object, function}, or a list of delegates ---
    def invoke(self, d, args, count):
        if d == 0: raise Unknown('no delegate, from ' + self.where())
        if self.slot(d) == 'many':
            for x in self.memory[d + 8]: out = self.invoke(x, args, count)
            return out
        target, f = self.slot(d + 8), self.slot(d + 16)
        n = f - FUNCTION; code = self.code_of(n >> 24); start = n & 0xFFFFFF
        wants = code.signature(0, start)[0]
        given = args if len(args) == wants else [target] + args
        if len(given) != wants: raise Unknown('delegate wants %d, given %d (%s)' % (wants, len(given), hex(f)))
        return self.run(code, start, given)[:count]
    def parts(self, d): return [] if d == 0 else list(self.memory[d + 8]) if self.slot(d) == 'many' else [d]
    def joined(self, L):
        if len(L) < 2: return L[0] if L else 0
        at = self.allocate(8, 'many'); self.memory[at + 8] = L; return at
    def same_delegate(self, a, b): return all(self.slot(a + k) == self.slot(b + k) for k in (8, 16))
    # --- tasks: +0x20 is over, +0x28 the result ---
    def task(self, result=0):
        at = self.allocate(16, ROOT | 0x2e); self.memory[at + 0x20] = 1; self.memory[at + 0x28] = result; return at
    def engine_function(self, kind, m, args, count):
        if (kind, m) == (0x2e, 0): return [1]
        if (kind, m) == (0x2e, 12): return [self.task()]
        if (kind, m) == (0x2e, 8): return [self.task()]                            # a list of tasks: here all are over at once
        if (kind, m) == (0x2c, 1): return [1]
        if (kind, m) == (0x2c, 2): return [self.slot(args[0] + 8)]                  # what a weak reference points to
        if (kind, m) == (0x2e, 13): return [self.task(self.slot(args[0]))]
        if (kind, m) == (0x2e, 2): self.memory[args[0] + 0x20] = 1; return []
        if (kind, m) == (0x47, 25):
            old = self.slot(args[0]); 
            if old == args[2]: self.memory[args[0]] = args[1]
            return [old]
        if (kind, m) == (2, 2): return [self.joined(self.parts(args[0]) + self.parts(args[1]))]
        if (kind, m) == (2, 3):
            L = self.parts(args[0])
            for x in self.parts(args[1]):
                for k in range(len(L) - 1, -1, -1):
                    if self.same_delegate(L[k], x): del L[k]; break
            return [self.joined(L)]
        if (kind, m) == (5, 4): return [int(args[0] == args[1])]                    # the same type
        if kind == 0x4a: return self.dictionary(m, args)
        if (kind, m) == (1, 2): return [sum(self.slot(args[0] + 8 + 8 * k) * (31 + k) for k in range(3)) & 0x7FFFFFFF]      # of a boxed struct
        if (kind, m) == (11, 1): return [self.read(args[0], 4)]
        if kind == 0 and m in (5, 6):
            a, b = args[0], args[1]
            return [int(a == b or bool(a and b and self.slot(a) == self.slot(b) and isinstance(self.slot(a), int) and self.slot(a) & ROOT and self.slot(a) < 1 << 33 and self.slot(a + 8) == self.slot(b + 8)))]
        if (kind, m) == (0, 2): return [(self.slot(args[0] + 8) if self.slot(args[0]) & ROOT else args[0] >> 4) & 0x7FFFFFFF]
        if (kind, m) == (0, 3): return [self.slot(args[0])]
        if (kind, m) == (5, 1): return [args[0] if args[0] >= CLASS else self.code.class_number(args[0])]
        if (kind, m) == (0x3b, 0): return [0]                    # has it been called off
        if (kind, m) == (0x14, 5): kind, m, args = 0x14, 0, [args[0], 0, args[1], args[2], self.slot(args[0] + 8)]      # all of a list, into another
        if (kind, m) == (0x14, 0) and (args[0] not in self.sizes or args[2] not in self.sizes): raise Unknown('a copy of what is no list, from ' + self.where())
        if (kind, m) == (0x14, 0):
            src, si, dst, di, n = args[:5]
            rows = [[self.slot(self.element(src, si + i) + 8 * k) for k in range(ELEMENT // 8)] for i in range(n)]
            for i, r in enumerate(rows):
                for k, v in enumerate(r): self.memory[self.element(dst, di + i) + 8 * k] = v
            return []
        return self.outside(('engine', kind, m), args, count)
    # --- the engine's dictionary: +0x10 rows {hash, next, key, value}, +0x18 rows used, +0x1c version, +0x24 of them free ---
    ENGINE_SIZES = {0x5: 8, 0x6: 8, 0x7: 1, 0x8: 1, 0x9: 2, 0xa: 2, 0xb: 4, 0xc: 4, 0xd: 8, 0xe: 8, 0xf: 4, 0x10: 8, 0x11: 1, 0x15: 16}
    def size_of(self, kind):
        kind = kind if kind >= CLASS else self.code.class_number(kind)
        if kind == 0: raise Unknown('a list whose kind is not known, from ' + self.where())
        if kind < CLASS: return self.ENGINE_SIZES.get(kind & 0xFFFF, 8)
        code, c, pairs = self.record(kind)
        return c.size if ROOT | 1 in pairs or _u32(c.data, c.rec + 0x20) == ROOT | 1 else 8
    def dictionary(self, m, args):
        d = args[0]
        if m == 0:
            if self.slot(d + 0x10) == 0 or args[1]: self.memory[d + 0x10] = self.make('array', 0, 4096)
            self.memory[d + 0x10] = self.make('array', 0, 4096); return []
        if m == 8:                                        # emptied
            for k in (0x18, 0x24): self.write(d + k, 4, 0)
            return []
        if m not in (1, 2, 3): raise Unknown('dictionary method %d from %s' % (m, self.where()))
        key, value_type = self.size_of(args[-2]), self.size_of(args[-1])
        at = 8 + key; step = min(8, max(value_type, 1)); at = (at + step - 1) // step * step
        rows, used, wanted = self.slot(d + 0x10), self.read(d + 0x18, 4), self.read(args[1], key)
        found = next((i for i in range(used) if signed(self.read(self.element(rows, i), 4)) >= 0 and self.read(self.element(rows, i) + 8, key) == wanted), -1)
        if m == 1: return [found & MASK32]
        if m == 3:
            if found < 0: return [0]
            self.write(self.element(rows, found), 4, MASK32); self.write(d + 0x24, 4, self.read(d + 0x24, 4) + 1); self.write(d + 0x1c, 4, self.read(d + 0x1c, 4) + 1); return [1]
        if found >= 0 and args[4]: raise Unknown('the key %x is there already, from %s' % (wanted, self.where()))
        if found < 0:
            found = used
            if rows == 0 or used >= self.slot(rows + 8):                        # no rows yet, or full
                more = self.make('array', 0, max(4096, 2 * used)); self.engine_function(0x14, 0, [rows, 0, more, 0, used], 0) if used else None
                self.memory[d + 0x10] = rows = more
            self.write(d + 0x18, 4, used + 1)
        row = self.element(rows, found)
        self.write(row, 4, args[3] & 0x7FFFFFFF); self.write(row + 8, key, wanted)
        for k in range(0, value_type, 8): self.write(row + at + k, min(8, value_type - k), self.read(args[2] + k, min(8, value_type - k)))
        self.write(d + 0x1c, 4, self.read(d + 0x1c, 4) + 1); return []
    @staticmethod
    def element(array, i): return array + ELEMENT * (1 + (i & 0xFFFFF))
    def answer(self, what, args, count):
        if what[0] == 'method': return self.method(args[0], what[1], what[2], args, count)
        if what[0] == 'engine method':
            have = self.slot(args[0])
            if isinstance(have, int) and have >= 1 << 33:
                code, c, pairs = self.record(have)
                if ROOT | what[1] in pairs:
                    slot = pairs[ROOT | what[1]] + what[2]; page, start = c.methods[slot]
                    if page != 0xFF: return self.run(code.other(page), start, self.handed(c, slot, args))
            if what[1] == 0: return self.engine_function(0, (1, 2, 4, 6)[what[2]], args, count)
            return self.engine_function(what[1], what[2], args, count)
        if what[0] == 'engine': return self.engine_function(what[1], what[2], args, count)
        if what[0] == 'delegate':
            d = next(k for k in (0, len(args) - 1) if self.slot(args[k]) in (ROOT | 2, 'many') or args[k] == 0)
            return self.invoke(args[d], args[:d] + args[d + 1:], count)
        if what[0] == 'native': return self.natives(what[1], args, count)
        if what[0] == 'value': return self.outside(what, args, count)
        raise Unknown(what)
    def natives(self, at, args, count): return self.outside(('native', hex(at)), args, count)
    def outside(self, what, args, count):
        self.natives_seen[what] = self.natives_seen.get(what, 0) + 1
        return [0] * count
    def shuffle(self, op, o, s):
        if op == 55: s.append(value(s[-struct.unpack('b', bytes(o[:1]))[0]])); return True
        if op == 152:
            if not hasattr(self, 'one_task'): self.one_task = self.task()
            s.append(self.one_task); return True
        if op in (43, 44): s.append(0xFFFFFFFF if op == 43 else 0x3F800000); return True
        if op == 52: s.append(0); return True
        if 473 <= op <= 487:
            n = 4 if op in (*range(473, 479), 483, 486) else 6 if op in (479, 480, 482) else 3 if op == 481 else 2 if op in (484, 487) else 1
            self.take(s, n); s += [0] if op in (483, 486) else [0, 0]; return True
        if 461 <= op <= 469 or 507 <= op <= 529: return True
        return Machine.shuffle(self, op, o, s)
    def calls(self, op, o, s):
        if op == 137:
            args = [value(v) for v in self.take(s, o[0])]
            try: count = self.code.names.engine_returns(o[1], o[2])
            except ValueError: count = {(0, 3): 1, (0, 4): 1, (0, 5): 1, (0, 6): 1}.get((o[1], o[2]), 1)
            s += self.answer(('engine method', o[1], o[2]), args, count); return True
        return Machine.calls(self, op, o, s)
    def objects(self, op, o, s):
        if op in (141, 142) and o[4 if op == 141 else 1]:                      # as a list of them
            v = value(s.pop()); kind = self.code.class_number(u32(o)) if op == 141 else ROOT | o[0]
            s.append(v if v in self.sizes and (self.slot(v) == kind or kind == ROOT) else 0); return True
        if op in (141, 142) and value(s[-1]) in self.sizes: s[-1] = value(s[-1]) if op == 142 and o[0] in (0, 0x14) else 0; return True
        if op == 141:
            v = value(s.pop()); kind = self.code.class_number(u32(o)); s.append(v if v and self.is_a(v, kind) else 0); return True
        if op == 142:
            v = value(s.pop()); have = self.slot(v)
            s.append(v if v and (have == ROOT | o[0] or isinstance(have, int) and have >= 1 << 33 and ROOT | o[0] in self.record(have)[2]) else 0); return True
        if op == 387:                                     # a row of several slots: as many as its class has
            array, i = map(value, self.take(s, 2)); at = self.element(array, i)
            s += [self.read(at + 8 * k, 8) for k in range(max(1, M.slots_of(self.size_of(self.slot(array)))))]; return True
        if op in (147, 379):
            n = value(s.pop()); s.append(self.make('array', ROOT | o[0] if op == 147 else self.code.class_number(u32(o)), n)); return True
        if op == 370:                                     # the value in a box of an engine type
            v = value(s.pop()); s.append(self.read(v + 8, self.ENGINE_SIZES.get(o[0], 8)) if v else 0); return True
        if op in (127, 400):                              # a method of an object, for a delegate
            v = value(s.pop()); kind, slot = self.code.class_number(u32(o)), o[4] if op == 127 else u16(o, 4)
            code, c, pairs = self.record(self.slot(v)); page, start = c.methods[slot + (0 if self.slot(v) == kind else pairs[kind])]
            s.append(FUNCTION + (code.owner(page) << 24) + start); return True
        if 382 <= op <= 386 or 388 <= op <= 389:
            size = (1, 1, 2, 2, 4)[op - 382] if op < 387 else (1, 2)[op - 388]
            v = value(s.pop()) if op > 387 else 0
            array, i = map(value, self.take(s, 2))
            if op > 387: self.write(self.element(array, i), size, v)
            else: s.append(self.read(self.element(array, i), size))
            return True
        if op == 374:
            n = o[4]; at = self.make('copy', self.code.class_number(u32(o)), value(s[-n])); s[-n] = at; return True
        return Machine.objects(self, op, o, s)
    def stores(self, op, o, s):
        sizes = {121: 1, 122: 2, 123: 4, 124: 8, 446: 1, 447: 2, 448: 4, 449: 8}
        if op in sizes or op in (125, 450, 502):
            at = u32(o, 1) if op > 400 else o[1]
            size = sizes.get(op) or (o[2] if op == 125 else 16 if op == 502 else u16(o, 5))
            self.write_slots(self.code.static_place(o[0], at), size, self.take(s, M.slots_of(size))); return True
        if op in (106, 120):                              # whole slots
            values = self.take(s, o[1]); at = value(s.pop()) + o[0] + (8 if op == 106 else 0)
            for k, v in enumerate(values): self.write(at + 8 * k, 8, v)
            return True
        if op == 459:                                     # the program's tables: a place beside its statics
            size = u16(o, 5); self.write_slots(self.table_place(o[0], u32(o, 1)), size or 8, self.take(s, max(1, M.slots_of(size)))); return True
        return Machine.stores(self, op, o, s)
    def table_place(self, page, at): return self.code.static_place(page, 0) + STATIC_SPAN // 2 + at
    def loads(self, op, o, s):
        if 451 <= op <= 456:
            size = (1, 1, 2, 2, 4, 8)[op - 451]; v = self.read(self.table_place(o[0], u32(o, 1)), size)
            s.append(v - (1 << 8 * size) & MASK32 if op in (451, 453) and v >> 8 * size - 1 else v); return True
        if op in (457, 504):
            at, size = self.table_place(o[0], u32(o, 1)), 16 if op == 504 else u16(o, 5)
            s += [self.read(at + 8 * k, min(8, size - 8 * k)) for k in range(M.slots_of(size))]; return True
        if op in (495, 497, 499):
            at = value(s.pop()) + o[0] + {495: 8, 497: 24, 499: 0}[op]; s += [self.read(at, 8), self.read(at + 8, 8)]; return True
        if op in (417, 503):
            n, off, size = (u16(o), u16(o, 2), u16(o, 4)) if op == 417 else (o[0], o[1], 16)
            values = b"".join(struct.pack("<Q", value(v) & MASK) for v in self.take(s, n)); part = values[off:off + size]
            s += [int.from_bytes(part[k:k + 8], "little") for k in range(0, size, 8)]; return True
        if op == 458: s.append(self.table_place(o[0], u32(o, 1))); return True
        if op in (97, 433): s.append(self.code.static_place(o[0], o[1] if op == 97 else u32(o, 1))); return True
        if op == 501:
            at = self.code.static_place(o[0], u32(o, 1)); s += [self.read(at, 8), self.read(at + 8, 8)]; return True
        if 411 <= op <= 416:
            values = b"".join(struct.pack("<Q", value(v)) for v in self.take(s, u16(o)))
            size = (1, 1, 2, 2, 4, 8)[op - 411]; at = u16(o, 2); v = int.from_bytes(values[at:at + size], "little", signed=op in (411, 413))
            s.append(v & MASK32 if v < 0 else v); return True
        return Machine.loads(self, op, o, s)
    def variables(self, op, o, s):
        if op in (263, 264, 270, 271):
            base = self.a if op in (263, 270) else self.l; v = self.get(base, o[0])[0]; s.append(v); self.put(base, o[0], [v + (1 if op < 266 else -1) & MASK32]); return True
        if op == 491: self.put(self.a, o[0], self.take(s, 2)); return True
        if op == 494: self.put(self.l, o[0], self.take(s, 2)); return True
        if op in (259, 266): self.put(self.a, o[0], [self.get(self.a, o[0])[0] + (1 if op == 259 else -1) & MASK32]); return True
        return Machine.variables(self, op, o, s)
    def jump(self, op, o, pos, length, stack):
        if 165 <= op <= 196:
            compare = ('==', '!=', '>', '>=', '<', '<='); group = (0, 4, 8, 14, 20, 26)
            at = op - 165
            which = next(k for k in range(5, -1, -1) if at >= group[k]); sub = at - group[which]
            b, a = value(stack.pop()), value(stack.pop())
            kinds = 'ilfd' if which < 2 else 'iulmfd'
            return self.code.targets[pos][0] if COMPARE[compare[which]](*as_kind(kinds[sub], a, b)) else pos + length
        return Machine.jump(self, op, o, pos, length, stack)
    def sums(self, op, o, s):
        out = None
        if 201 <= op <= 232 or 250 <= op <= 257 or 272 <= op <= 293 or 296 <= op <= 301 or 321 <= op <= 330:
            b, a = value(s.pop()), value(s.pop()); s.append(two_values(op, a, b)); return True
        if op == 233:
            b, a, c = value(s.pop()), value(s.pop()), value(s.pop()); s.append(b if c & MASK32 else a); return True
        one = {294: lambda v: ~v & MASK32, 295: lambda v: ~v & MASK, 302: lambda v: -v & MASK32, 303: lambda v: -v & MASK, 304: lambda v: v & MASK32 ^ 1 << 31,
               306: lambda v: abs(signed(v)), 341: lambda v: v & 0xFF if v & 0x80 == 0 else v | 0xFFFFFF00, 342: lambda v: v & 0xFF if v & 0x80 == 0 else v | 0xFFFFFF00,
               343: lambda v: v & 0xFF, 344: lambda v: v & 0xFF, 345: lambda v: v & 0xFFFF | (0xFFFF0000 if v & 0x8000 else 0), 346: lambda v: v & 0xFFFF | (0xFFFF0000 if v & 0x8000 else 0),
               347: lambda v: v & 0xFFFF, 348: lambda v: v & 0xFFFF, 349: lambda v: v & MASK32, 350: lambda v: int(single(v)) & MASK32, 352: lambda v: v & MASK32,
               353: lambda v: signed(v) & MASK, 356: lambda v: v & MASK32, 357: lambda v: bits(float(signed(v))), 358: lambda v: bits(float(s64(v))),
               351: lambda v: int(struct.unpack('<d', struct.pack('<Q', v))[0]) & MASK32, 362: lambda v: u64(struct.pack('<d', signed(v)))}
        import math as _m
        real = {305: lambda x: -x, 308: abs, 309: lambda x: x ** .5 if x >= 0 else 0.0, 310: lambda x: x * x, 314: _m.sin, 315: lambda x: _m.asin(max(-1, min(1, x))), 316: _m.cos, 317: lambda x: _m.acos(max(-1, min(1, x))), 318: _m.tan, 319: _m.atan, 331: round, 332: _m.floor, 333: _m.ceil}
        if op in real: s.append(bits(float(real[op](single(value(s.pop())))))); return True
        if op in (313, 320):
            b, a = single(value(s.pop())), single(value(s.pop())); s.append(bits(float(a ** b if op == 313 else _m.atan2(a, b)))); return True
        if op in (334, 335, 336, 337):
            c, b, a = value(s.pop()), value(s.pop()), value(s.pop()); k = 'iuff'[op - 334]
            a, b = as_kind(k, a, b); c = as_kind(k, c, 0)[0]
            v = max(b, min(c, a)) if op < 337 else a + (b - a) * c
            s.append(bits(float(v)) if k == 'f' else v & MASK32); return True
        if op in (359, 360): s.append(bits(float(value(s.pop())))); return True
        if op == 354: s.append(int(single(value(s.pop()))) & MASK); return True
        if op in one: s.append(one[op](value(s.pop()))); return True
        if op == 236: s.append(u64(o, 8) if value(s.pop()) & MASK32 else u64(o)); return True
        return Machine.sums(self, op, o, s)
    def step(self, op, o, s):
        try: Machine.step(self, op, o, s)
        except Unknown as e:
            t = str(e)
            raise Unknown('op %d (%s) at %s, stack %s' % (op, bytes(o).hex(), self.where(), [hex(value(v)) for v in s[-3:]])) if t == str(op) else e

def classes_of(path):
    """Our classes in the order the compiler numbers them"""
    found = []
    for line in open(path):
        included, named = re.match(r'include "(.*)";', line), re.match(r'class (\w+) :', line)
        if included: found += classes_of(os.path.join('..', included[1]))
        elif named: found.append(named[1])
    return found

STATIC_SPAN = 1 << 24
def static_place(self, page, at):
    owner = self.owner(page); places = Code.places
    return M.STATIC + places.setdefault(owner, len(places)) * STATIC_SPAN + at
Code.places = {}; Code.static_place = static_place
def alive(kind=Alive):
    """The script's code with all libraries, their statics filled"""
    c, P, names = load(); m = kind(c, names.engine_table)
    done = set()
    def fill(name):
        if name in done: return
        done.add(name); code = m.code_of(name)
        for p in code.pages[1:]: fill(p[1])
        start = _u32(code.data, 0xBC)
        if start == 0xFFFFFFFF: return
        try: m.frame = STACK; m.call(code, start, [])
        except Unknown as e: raise Unknown('statics of %s: %s' % (nm(name), e))
    fill(0); m.lenient = False
    return m, c, P
def nm(h): return h if h == 0 else K.PAGE_NAMES.get(h, hex(h))

def statics(code, script):
    """Where each static of a script is kept, by name; script: the path of its source"""
    order = []
    def collect(path):
        with open(path) as f:
            for line in f:
                included, static = re.match(r'include "(.*)";', line), re.match(r'static (?!init)(\w+) (\w+);', line)
                if included: collect(os.path.join(os.path.dirname(script), included[1]))
                elif static: order.append(static[2])
    collect(script)
    return {name: code.static_place(0, 8 * i) for i, name in enumerate(order)}
