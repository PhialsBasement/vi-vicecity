"""The way through the code of a GTA IV script: which instructions are reached from a place, where its blocks begin, and which registers only carry a value from one
instruction to the next within a block."""
import struct
from collections import namedtuple

from iv_script import CALL, ENTER, JUMP, JUMP_FALSE, JUMP_TRUE, LEAVE, NATIVE, SMALL_NUMBERS, SMALL_ZERO, SWITCH

SHORT, WHOLE = 40, 41                             # instructions with a number
LOAD, STORE, FIRST_LOCAL, LAST_LOCAL, LOCAL, STATIC = 49, 50, 54, 61, 62, 63

Override = namedtuple("Override", "start end code goes why")     # a stretch of the original, what is there instead, and the places that jumps to


def number_at(script, at):
    """The whole number that an instruction puts on the stack, or None"""
    op = script.code[at]
    if op >= SMALL_NUMBERS:
        return op - SMALL_ZERO
    if op == SHORT:
        return struct.unpack_from("<h", script.code, at + 1)[0]
    return struct.unpack_from("<i", script.code, at + 1)[0] if op == WHOLE else None


def frame_of(script, function):
    """(arguments, locals with the arguments) of a function"""
    if script.code[function] != ENTER:
        raise ValueError("no function begins at 0x%x" % function)
    return script.code[function + 1], struct.unpack_from("<H", script.code, function + 2)[0]


class Flow:
    """All that is reached from start until stop (left out), LEAVE or nothing more"""
    def __init__(self, script, start, stops=(), overrides=()):
        self.script, self.start, self.stops = script, start, set(stops)
        self.overrides = {o.start: o for o in overrides}
        self.jumped_to, self.reached, waiting = set(), set(), [start]
        while waiting:
            at = waiting.pop()
            if at in self.reached or at in self.stops:
                continue
            self.reached.add(at)
            waiting += self.after(at)
        self.order = sorted(self.reached)

    def jumps(self, at):
        op = self.script.code[at]
        if op in (JUMP, JUMP_FALSE, JUMP_TRUE):
            return [self.script.u32(at + 1)]
        if op == SWITCH:
            return [self.script.u32(at + 6 + 8 * k) for k in range(self.script.code[at + 1])]
        return []

    def after(self, at):
        override = self.overrides.get(at)
        goes = list(override.goes) if override else []
        if override and override.end != at:
            self.jumped_to |= set(goes)
            return goes + [override.end]
        op = self.script.code[at]
        goes += self.jumps(at)
        self.jumped_to |= set(goes)
        return goes if op in (JUMP, LEAVE) else goes + [at + self.script.size(at)]

    def replaced(self, at):
        """Whether the original's instruction here is not used"""
        return at in self.overrides and self.overrides[at].end != at

    def instructions(self):
        """(place, opcode) of all of the original's that are used"""
        return [(at, self.script.code[at]) for at in self.order if not self.replaced(at)]

    def called(self, kind):
        """{native's hash or function: [places]}"""
        found = {}
        for at, op in self.instructions():
            if op == kind:
                found.setdefault(self.script.u32(at + (3 if kind == NATIVE else 1)), []).append(at)
        return found

    def locals_used(self):
        """[(place, local, instruction after its address)]"""
        found, before = [], None
        for at, op in self.instructions():
            after = at + self.script.size(at)
            use = self.script.code[after] if after < len(self.script.code) else None
            if FIRST_LOCAL <= op <= LAST_LOCAL:
                found.append((at, op - FIRST_LOCAL, use))
            elif op == LOCAL and before is not None:
                found.append((at, before, use))
            before = number_at(self.script, at)
        return found

    def carriers(self, breaks):
        """The locals that are always written before they are read in the same block, and whose address goes nowhere. breaks: places that end a block as well"""
        starts = self.jumped_to | set(breaks) | {self.start}
        uses, written, bad, carriers = {at: (local, use) for at, local, use in self.locals_used()}, set(), set(), set()
        for before, at in zip([None] + self.order, self.order):
            if at in starts or before is None or before + self.script.size(before) != at:
                written = set()
            if at not in uses:
                continue
            local, use = uses[at]
            carriers.add(local)
            if use == STORE:
                written.add(local)
            elif use != LOAD or local not in written:
                bad.add(local)
        return carriers - bad


    def last_reads(self, breaks):
        """{where a value is put in a local: where it is read for the last time before the next value or the end of the block}"""
        starts, uses, last, put_at = self.jumped_to | set(breaks) | {self.start}, {at: (local, use) for at, local, use in self.locals_used()}, {}, {}
        for before, at in zip([None] + self.order, self.order):
            if at in starts or before is None or before + self.script.size(before) != at:
                put_at = {}
            if at not in uses:
                continue
            local, use = uses[at]
            if use == STORE:
                put_at[local] = at
                last[at] = at
            elif local in put_at:
                last[put_at[local]] = at
        return last


def loops_without(flow, breaks):
    """The steps back that close a loop in which none of `breaks` lies: {(place, the place after it)}"""
    closing, done = set(), set()

    def goes_on(at):
        return iter([] if at in breaks else [n for n in flow.after(at) if n in flow.reached])

    for root in [flow.start] + flow.order:
        if root in done:
            continue
        path, on_path = [(root, goes_on(root))], {root}
        while path:
            at, rest = path[-1]
            following = next(rest, None)
            if following is None:
                path.pop()
                done.add(at)
                on_path.discard(at)
            elif following in on_path:
                closing.add((at, following))
            elif following not in done:
                path.append((following, goes_on(following)))
                on_path.add(following)
    return closing
