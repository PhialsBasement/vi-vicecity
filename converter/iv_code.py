"""Writes the code of a GTA IV script as code of ours (scrcc's language).

Everything between two waits runs in one frame, so the whole mission is one function, run_mission(step): a wait returns a number, and the next call goes on behind it.
A function that waits is written out where it is called; any other becomes a function of ours. The script's registers are one list, and an address is a place in it.
"""
import re
import struct
from collections import Counter
from dataclasses import dataclass, field

from iv_flow import (ENTER, FIRST_LOCAL, JUMP, JUMP_FALSE, JUMP_TRUE, LAST_LOCAL, LEAVE, LOAD, LOCAL, NATIVE, STATIC, STORE, CALL, SWITCH, Flow, frame_of, loops_without, number_at)
from iv_script import BINARY, TEXT
from rpf9_rename import joaat

REAL, NOT, NEGATIVE, NEGATIVE_REAL, TO_REAL, TO_WHOLE, DUPLICATE, DROP, SHARED = 42, 6, 7, 19, 37, 38, 43, 44, 64
FIRST_REAL_SUM, LAST_REAL_SUM = 14, 25            # of BINARY: these take real numbers
COMPARISONS = {"==", "!=", ">", ">=", "<", "<="}
WHOLE_NUMBER, REAL_NUMBER, BITS, ADDRESS = "int", "float", "bits", "address"      # kinds of values; bits: from a register, which does not say what it holds
WAIT, OVER = "WAIT", -1
LIBRARY_FUNCTION = re.compile(r"^func (\w+) iv_([A-Z][A-Z0-9_]*?)(_goes_on)?\((.*?)\)", re.M)
PLACEHOLDER = re.compile(r'\{(&?)(l|own)(\d+)\}|\{@([0-9a-f]+)\}|"(\w+)"')


class Untranslatable(Exception):
    """What a mission needs and does not have, one line for each"""


@dataclass
class Value:
    kind: str
    text: str
    constant: object = None                       # a number, or a text
    reads: frozenset = frozenset()                # registers that it is read from only when it is used
    opposite: str = None                          # the text of "it is not so"
    register: int = None                          # where it was read from


def whole(number):
    return Value(WHOLE_NUMBER, str(number) if number >= 0 else "0x%08x" % (number & 0xFFFFFFFF), number)


def bits_of(number):
    return struct.unpack("<i", struct.pack("<f", number))[0]


def real_text(number):
    """The shortest that is the same number in 32 bits"""
    for digits in range(1, 60):
        text = "%.*f" % (digits, number)
        if bits_of(float(text)) == bits_of(number):
            return text
    raise Untranslatable("a real number that cannot be written: %r" % number)


def real_of(number):
    return struct.unpack("<f", struct.pack("<i", number))[0]


@dataclass
class Library:
    """What our functions for GTA IV's natives take and give"""
    results: dict = field(default_factory=dict)
    takes: dict = field(default_factory=dict)
    waits: set = field(default_factory=set)       # those that go on for some frames
    without_effect: set = field(default_factory=set)

    @classmethod
    def read(cls, sources, table):
        self = cls()
        for source in sources:
            for result, name, goes_on, takes in LIBRARY_FUNCTION.findall(source):
                if goes_on:
                    self.waits.add(name)
                    continue
                self.results[name] = result
                self.takes[name] = [part.split()[0] for part in takes.split(",") if part.strip()]
        self.without_effect = {line.split("\t")[0] for line in table.splitlines() if line and line[0] != "#"}
        return self

    def has(self, name):
        return name == WAIT or name in self.results or name in self.without_effect


# Natives that need the same things of a mission as another one, with the same arguments first
SAME_NEEDS = {"TASK_PLAY_ANIM_SECONDARY_UPPER_BODY": "TASK_PLAY_ANIM_NON_INTERRUPTABLE", "PRELOAD_STREAM_WITH_START_OFFSET": "PRELOAD_STREAM"}


class Seen:
    """What natives are given, as far as the code says it: so the translator knows what a mission needs"""
    def __init__(self):
        self.calls, self.stored, self.first_local, self.in_order = {}, {}, 0, []

    def local(self, register):
        """The number that a local of the mission's function has in the original"""
        return register - self.first_local

    def call(self, name, given):
        self.calls.setdefault(SAME_NEEDS.get(name, name), []).append(given)
        self.in_order.append((name, given))

    def store(self, register, value):
        self.stored.setdefault(register, []).append(value)

    def given(self, name, place):
        """All that a native may get as its argument of this number; None among them if the code does not say it"""
        return set().union(*(self.may_be(given[place]) for given in self.calls.get(name, [])))

    def may_be(self, value, seen=frozenset()):
        """The constants that a value can be, also by way of other registers"""
        if value.constant is not None:
            return {value.constant}
        if value.register in seen:
            return set()
        kept = self.stored.get(value.register)
        return set().union(*(self.may_be(v, seen | {value.register}) for v in kept)) if kept else {None}


class Registers:
    """Where the script's own registers, the shared ones and each function's are in our list"""
    def __init__(self, statics):
        self.count, self.frames, self.shared = statics, {}, {}

    def frame(self, function, size):
        if function not in self.frames:
            self.frames[function], self.count = self.count, self.count + size
        return self.frames[function]

    def shared_place(self, number):
        if number not in self.shared:
            self.shared[number], self.count = self.count, self.count + 1
        return self.shared[number]


class Program:
    """What all parts of a translated script have in common"""
    def __init__(self, script, natives, library):
        self.script, self.natives, self.library = script, natives, library
        self.registers, self.seen, self.functions, self.waiting = Registers(len(script.statics)), Seen(), {}, {}

    def native_at(self, at):
        number = self.script.u32(at + 3)
        return self.natives.get(number, "native_%08x" % number)

    def is_waiting(self, function):
        """Whether a function waits, itself or in what it calls"""
        if function not in self.waiting:
            self.waiting[function] = False        # for one that calls itself
            flow = Flow(self.script, function)
            names = {self.native_at(places[0]) for places in flow.called(NATIVE).values()}
            self.waiting[function] = bool(names & ({WAIT} | self.library.waits)) or any([self.is_waiting(f) for f in flow.called(CALL)])
        return self.waiting[function]

    def gives(self, function):
        """How many values a function returns"""
        return next((self.script.code[at + 2] for at, op in Flow(self.script, function).instructions() if op == LEAVE), 0)

    def function(self, place):
        """The name of ours for a function that never waits"""
        if place not in self.functions:
            self.functions[place] = None
            takes, size = frame_of(self.script, place)
            base, lines, variables = self.registers.frame(place, size + takes), [], Variables()
            given = ", ".join("int a%d" % k for k in range(takes))
            Part(self, Flow(self.script, place), base, lines, variables).write()
            begins = ["    var r = iv_registers();", *variables.declared(), *("    aset(r, %d, a%d);" % (base + k, k) for k in range(takes))]
            head = "func %s f_%x(%s) {" % ("int" if self.gives(place) else "void", place, given)
            self.functions[place] = "\n".join([head, *begins, *lines, "}"])
        return "f_%x" % place


class Variables:
    """What one function of ours keeps between two instructions: each block uses the same few again"""
    LETTERS = {"var": "v", WHOLE_NUMBER: "n", REAL_NUMBER: "f"}

    def __init__(self):
        self.made, self.used = {}, Counter()

    def new(self, kind):
        self.used[kind] += 1
        name = "%s%d" % (self.LETTERS[kind], self.used[kind])
        self.made[name] = kind
        return name

    def declared(self):
        return ["    %s %s;" % (kind, name) for name, kind in self.made.items()]


class Steps:
    """The numbers of the places where run_mission can go on"""
    def __init__(self):
        self.labels = []

    def number(self, label):
        if label not in self.labels:
            self.labels.append(label)
        return self.labels.index(label)

    def new(self):
        label = "on_%d" % len(self.labels)
        return self.number(label), label

    def dispatch(self):
        return ["    if (step == %d) {\n        goto %s;\n    }" % pair for pair in enumerate(self.labels)]


class Part:
    """Writes one flow of instructions into lines. prefix: of its labels, as a function can be written out many times; steps: none in what never waits"""
    def __init__(self, program, flow, base, lines, variables, steps=None, prefix="at", leaves_to=None, checkpoints=None):
        self.program, self.script, self.flow, self.base, self.lines = program, program.script, flow, base, lines
        self.steps, self.prefix, self.leaves_to, self.checkpoints = steps, prefix, leaves_to, checkpoints or {}
        self.variables, self.stack, self.carried = variables, [], {}
        self.waits = {at for at, op in flow.instructions() if self.is_wait(at, op)}
        self.yields = loops_without(flow, self.waits) if steps else set()
        self.breaks = self.find_breaks()
        self.carriers = {base + n for n in flow.carriers(self.breaks)} - self.named_registers()
        self.last_reads, self.at, self.needed = flow.last_reads(self.breaks), 0, {}       # needed: until where a carried value is read

    def is_wait(self, at, op):
        if op == NATIVE:
            return self.program.native_at(at) in {WAIT} | self.program.library.waits
        return op == CALL and self.program.is_waiting(self.script.u32(at + 1))

    def find_breaks(self):
        """The places before which a value cannot be kept, as the script may wait there"""
        behind = {at + self.script.size(at) for at in self.waits} | {after for _, after in self.yields} | set(self.checkpoints)
        return behind | {place for o in self.flow.overrides.values() for place in (o.start, o.end)}

    def named_registers(self):
        """Those that the overrides use"""
        found = [PLACEHOLDER.finditer(line) for o in self.flow.overrides.values() for line in o.code]
        return {self.named(m) for matches in found for m in matches if m[2]}

    def named(self, match):
        return int(match[3]) + (self.base if match[2] == "l" else 0)

    # --- lines ---
    def say(self, text):
        self.lines.append("    " + text)

    def label(self, at):
        return "%s_%x" % (self.prefix, at)

    def put(self, kind, text):
        """In a new variable; its name"""
        name = self.variables.new(kind)
        self.say("%s = %s;" % (name, text))
        return name

    def go(self, at, target, indent=""):
        """From a place to another; a loop that would never wait does so here"""
        if (at, target) in self.yields:
            self.say("%sreturn %d;" % (indent, self.steps.number(self.label(target))))
        else:
            self.say("%sgoto %s;" % (indent, self.label(target)))

    def wait_here(self, indent=""):
        number, label = self.steps.new()
        self.say("%sreturn %d;" % (indent, number))
        self.say("%s%s:" % (indent, label))

    def write(self):
        labels = {t for t in self.flow.jumped_to if t in self.flow.reached} | {t for _, t in self.yields} | set(self.checkpoints)
        order = self.flow.order
        if order and order[0] != self.flow.start:
            self.say("goto %s;" % self.label(self.flow.start))
            labels.add(self.flow.start)
        follows = [self.following(at) for at in order]
        labels |= {after for after, coming in zip(follows, order[1:] + [None]) if after is not None and after != coming}
        for at, after, coming in zip(order, follows, order[1:] + [None]):
            self.begin(at, at in labels)
            self.one(at)
            if after is not None and (after != coming or (at, after) in self.yields):
                self.no_stack(at)
                self.go(at, after)

    def following(self, at):
        """Where an instruction goes on if it does not jump"""
        if self.flow.replaced(at):
            return self.flow.overrides[at].end
        return None if self.script.code[at] in (JUMP, LEAVE) else at + self.script.size(at)

    def begin(self, at, has_label):
        if has_label or at in self.breaks:
            self.no_stack(at)
            self.carried = {}
            self.variables.used.clear()
        if has_label:
            self.say("%s:" % self.label(at))
        if at in self.checkpoints:
            self.say("if (iv_reaches(%s)) {" % self.checkpoints[at])
            self.wait_here("    ")
            self.say("}")
        if at in self.flow.overrides:
            override = self.flow.overrides[at]
            self.say("// by hand: " + override.why)
            self.write_by_hand(override.code)

    def no_stack(self, at):
        if self.stack:
            raise Untranslatable("0x%x: a value stays on the stack from one block to the next" % at)

    def write_by_hand(self, code):
        """Lines of our own: {l4} and {own4} are registers, {&l4} the number of one, {@4f00} a place to go to, "LABEL" the number of a text, wait; one frame"""
        for line in code:
            before, waits, after = line.partition("wait;")
            if before.strip():
                self.say(PLACEHOLDER.sub(self.filled, before))
            if waits:
                self.wait_here()
            if after.strip():
                self.say(after.strip())

    def filled(self, match):
        if match[4]:
            return self.label(int(match[4], 16))
        if match[5]:
            return "0x%08x" % joaat(match[5].lower())
        return str(self.named(match)) if match[1] else "aget(r, %d)" % self.named(match)

    # --- values ---
    def pop(self):
        if not self.stack:
            raise Untranslatable("the stack is empty")
        return self.stack.pop()

    def keep(self, value):
        """The value in a variable of its own, so that nothing changes it any more"""
        if value.constant is not None or value.kind == ADDRESS:
            return value
        name = self.put("var" if value.kind == BITS else value.kind, value.text)
        return Value(value.kind, name, register=value.register)

    def settle(self, register=None):
        """Before a register changes, or any of them: what was read from it is read now"""
        changes = lambda v: bool(v.reads) and (register is None or register in v.reads)
        self.stack = [self.keep(v) if changes(v) else v for v in self.stack]
        self.carried = {k: self.keep(v) if changes(v) else v for k, v in self.carried.items() if self.needed[k] > self.at}

    def as_whole(self, value):
        if value.kind == REAL_NUMBER:
            if value.constant is not None:
                return whole(bits_of(value.constant))
            return Value(BITS, self.put("var", value.text))
        return value

    def as_real(self, value):
        if value.kind == REAL_NUMBER:
            return value
        if value.constant is not None:
            return self.real(real_of(value.constant))
        text = self.put("var", value.text) if value.kind == WHOLE_NUMBER else value.text        # its bits, not its value
        return Value(REAL_NUMBER, self.put(REAL_NUMBER, text))

    def real(self, number):
        return Value(REAL_NUMBER, real_text(number), number)

    # --- instructions ---
    def one(self, at):
        if self.flow.replaced(at):
            return
        op = self.script.code[at]
        self.at = at
        number = number_at(self.script, at)
        if number is not None:
            self.stack.append(whole(number))
        elif op == REAL:
            self.stack.append(self.real(struct.unpack_from("<f", self.script.code, at + 1)[0]))
        elif op == TEXT:
            text = self.script.code[at + 2:at + 1 + self.script.code[at + 1]].decode("latin1")
            self.stack.append(Value(WHOLE_NUMBER, "0x%08x" % joaat(text.lower()), text))
        elif op in BINARY:
            self.binary(BINARY[op], FIRST_REAL_SUM <= op <= LAST_REAL_SUM)
        elif op in (JUMP, JUMP_FALSE, JUMP_TRUE, SWITCH):
            self.jump(at, op)
        elif op == NATIVE:
            self.native(at, self.program.native_at(at), self.script.code[at + 1], self.script.code[at + 2])
        elif op == CALL:
            self.call(at, self.script.u32(at + 1))
        elif op == LEAVE:
            self.leave(self.script.code[at + 2])
        elif op != ENTER:
            self.simple(at, op)

    def simple(self, at, op):
        if FIRST_LOCAL <= op <= LAST_LOCAL:
            self.address(self.base + op - FIRST_LOCAL)
        elif op in (LOCAL, STATIC):
            self.address(self.constant_number(at) + (self.base if op == LOCAL else 0))
        elif op == SHARED:
            self.address(self.program.registers.shared_place(self.constant_number(at)))
        elif op == LOAD:
            self.load(at)
        elif op == STORE:
            self.store(at)
        elif op == NOT:
            self.stack += [whole(0)]
            self.binary("==", False)
        elif op in (NEGATIVE, NEGATIVE_REAL):
            value = self.as_real(self.pop()) if op == NEGATIVE_REAL else self.as_whole(self.pop())
            self.stack.append(Value(REAL_NUMBER if op == NEGATIVE_REAL else WHOLE_NUMBER, "(-%s)" % value.text, None, value.reads))
        elif op == TO_REAL:
            value = self.as_whole(self.pop())
            self.stack.append(Value(REAL_NUMBER, "float(int(%s))" % value.text, None, value.reads))
        elif op == TO_WHOLE:
            value = self.as_real(self.pop())
            self.stack.append(Value(WHOLE_NUMBER, "int(%s)" % value.text, None, value.reads))
        elif op == DUPLICATE:
            self.stack += [self.keep(self.pop())] * 2
        elif op == DROP:
            self.pop()
        else:
            raise Untranslatable("0x%x: instruction %d is not known here" % (at, op))

    def constant_number(self, at):
        value = self.pop()
        if not isinstance(value.constant, int):
            raise Untranslatable("0x%x: a register whose number is only known as the script runs" % at)
        return value.constant

    def address(self, register):
        self.address_at = self.at
        self.stack.append(Value(ADDRESS, str(register), register))

    def register(self, at):
        value = self.pop()
        if value.kind != ADDRESS:
            raise Untranslatable("0x%x: an address that is only known as the script runs" % at)
        return value.constant

    def load(self, at):
        register = self.register(at)
        if register in self.carried:
            self.stack.append(self.carried[register])
        else:
            self.stack.append(Value(BITS, "aget(r, %d)" % register, None, frozenset([register]), None, register))

    def store(self, at):
        register, value = self.register(at), self.pop()
        self.program.seen.store(register, value)
        self.settle(register)
        if register in self.carriers:
            self.carried[register], self.needed[register] = value, self.last_reads.get(self.address_at, at)
            return
        self.say("aset(r, %d, %s);" % (register, value.text))

    def binary(self, sign, is_real):
        b, a = self.pop(), self.pop()
        if is_real:
            b = self.as_real(b)
            a = a if a.kind == BITS else self.as_real(a)
        else:
            a, b = self.as_whole(a), self.as_whole(b)
        reads = a.reads | b.reads
        if sign == "==" and a.constant == 0 and b.opposite:                # as the compiler of GTA IV writes "not"
            self.stack.append(Value(WHOLE_NUMBER, b.opposite, None, reads, b.text))
            return
        text = "(%s %s %s)" % (a.text, sign, b.text)
        if sign in COMPARISONS:
            self.stack.append(Value(WHOLE_NUMBER, text, None, reads, "(!%s)" % text))
        else:
            self.stack.append(Value(REAL_NUMBER if is_real else WHOLE_NUMBER, text, None, reads))

    def jump(self, at, op):
        if op == JUMP:
            self.no_stack(at)
            return self.go(at, self.script.u32(at + 1))
        value = self.as_whole(self.pop())
        if op == SWITCH:
            value = self.keep(value)
            for k in range(self.script.code[at + 1]):
                self.branch(at, "int(%s) == %d" % (value.text, self.script.u32(at + 2 + 8 * k)), self.script.u32(at + 6 + 8 * k))
            return
        if op == JUMP_TRUE:
            self.branch(at, "int(%s) != 0" % value.text if not value.opposite else value.text, self.script.u32(at + 1))
        else:
            self.branch(at, value.opposite or "int(%s) == 0" % value.text, self.script.u32(at + 1))

    def branch(self, at, condition, target):
        self.no_stack(at)
        self.say("if (%s) {" % condition)
        self.go(at, target, "    ")
        self.say("}")

    # --- calls ---
    def result(self, kind, call):
        self.settle()
        self.stack.append(Value(kind, self.put(kind, call)))

    def take(self, count):
        return [self.pop() for _ in range(count)][::-1]

    def native(self, at, name, takes, gives):
        given = self.take(takes)
        library = self.program.library
        self.program.seen.call(name, given)
        if name == WAIT:
            return self.wait(at, given[0])
        if name in library.without_effect:
            return
        kinds, result = library.takes[name], library.results[name]
        if len(kinds) != takes or (result != "void") != bool(gives):
            raise Untranslatable("0x%x: %s takes %d and gives %d values; the library's takes %d and gives %s" % (at, name, takes, gives, len(kinds), result))
        given = [self.as_real(v) if kind == "float" and v.kind != BITS else self.as_whole(v) if kind != "float" else v for kind, v in zip(kinds, given)]
        call = "iv_%s(%s)" % (name, ", ".join(v.text for v in given))
        if gives:
            self.result("float" if result == "float" else "int", call)
        else:
            self.settle()
            self.say(call + ";")
        if name in library.waits:
            self.wait_while(at, "iv_%s_goes_on()" % name)

    def wait(self, at, time):
        self.no_stack(at)
        if time.constant != 0:
            self.say("iv_WAIT(%s);" % self.as_whole(time).text)
        self.wait_here()

    def wait_while(self, at, condition):
        self.no_stack(at)
        number, label = self.steps.new()
        self.say("%s:" % label)
        self.say("if (%s) {" % condition)
        self.say("    return %d;" % number)
        self.say("}")

    def call(self, at, function):
        takes, size = frame_of(self.script, function)
        given = self.take(takes)
        base = self.program.registers.frame(function, size + takes)
        for k, value in enumerate(given):
            self.program.seen.store(base + k, value)
        if self.program.is_waiting(function):
            return self.write_out(at, function, given, size + takes)
        call = "%s(%s)" % (self.program.function(function), ", ".join(self.as_whole(v).text for v in given))
        if self.program.gives(function):
            return self.result("int", call)
        self.settle()
        self.say(call + ";")

    def write_out(self, at, function, given, size):
        self.no_stack(at)
        base = self.program.registers.frame(function, size)
        for k, value in enumerate(given):
            self.say("aset(r, %d, %s);" % (base + k, value.text))
        if self.program.gives(function):
            raise Untranslatable("0x%x: a function that waits and gives a value" % at)
        prefix = "%s_%x" % (self.prefix, at)
        Part(self.program, Flow(self.script, function), base, self.lines, self.variables, self.steps, prefix, prefix + "_end").write()
        self.say("%s_end:" % prefix)

    def leave(self, gives):
        if self.leaves_to:
            self.say("goto %s;" % self.leaves_to)
        elif gives:
            self.say("return %s;" % self.as_whole(self.pop()).text)
        else:
            self.say("return;")
