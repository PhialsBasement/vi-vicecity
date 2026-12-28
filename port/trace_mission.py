"""Writes down what a mission does while a test plays it: scenes, texts, the black screen, cameras, orders, weapons, blips, the clock. With two such lists it says what both
versions of a mission do, and what only one does.

usage: MISSION=vc_NAME MISSION_NODE=0x5ec7.... MISSION_TITLE=S_... (and what the test needs) python3 trace_mission.py TEST.py OUT.tsv
       python3 trace_mission.py compare FIRST.tsv SECOND.tsv

The times are milliseconds since the last scene or text, as the two versions load for different times.
"""
import difflib
import math
import os
import runpy
import sys

ANCHORS = ("scene", "text")                       # what times are counted from
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "converter"))
NEAR = 0.35                                       # metres or degrees: numbers this close are the same


def degrees(radians):
    turned = math.degrees(radians) % 360
    return round(turned - 360 if turned > 180 else turned, 1)


class Trace:
    """Notes the calls of natives, by what they do for the player"""
    def __init__(self, world):
        self.w, self.rows, self.names, self.black = world, [], {}, None

    def who(self, number):
        from cast import CAST
        from rpf9_namehash import name_hash
        if number == self.w.World.PLAYER:
            return "player"
        if number not in self.names:
            known = {int.from_bytes(name_hash(model), "little"): model for model, _ in CAST.values()}
            thing = self.w.G.world.things.get(number)
            model = known.get(thing["model"], "car") if thing else "nobody"
            self.names[number] = "%s %d" % (model, 1 + sum(n.rsplit(" ", 1)[0] == model for n in self.names.values()))
        return self.names[number]

    def at(self, lo, hi):
        return "%.2f, %.2f, %.2f" % self.w.place(lo, hi)

    def note(self, kind, text):
        self.rows.append((self.w.G.now, kind, text))

    def native(self, at, a):
        real, whole = self.w.floating, self.w.whole
        label = lambda v: self.w.LABELS.get(v & 0xFFFFFFFF, hex(v & 0xFFFFFFFF))
        ways = {
            0x037589B0: lambda: ("text", label(a[1])), 0x03CD69A0: lambda: ("clock", "%d:%02d" % (a[0], a[1])),
            0x03E920D0: lambda: ("weather", hex(a[0] & 0xFFFFFFFF)), 0x03E83470: lambda: ("weather", "as it was"),
            0x03CCFEE0: lambda: ("camera", "%s, up %.1f, to %.1f" % (self.at(a[1], a[2]), degrees(real(a[3])), degrees(real(a[4])))),
            0x03CD5EE0: lambda: None if a[0] else ("camera", "the player's"),
            0x044C5BE0: lambda: ("order", "%s goes to %s" % (self.who(a[0]), self.at(a[2], a[3]))),
            0x044C56C0: lambda: ("order", "%s goes to %s" % (self.who(a[0]), self.at(self.w.m.read(a[2] + 8, 8), self.w.m.read(a[2] + 16, 8)))),
            0x044C4990: lambda: ("order", "%s fights %s" % (self.who(a[0]), self.who(a[2]))), 0x04BFA020: lambda: ("order", "%s gets into %s" % (self.who(a[0]), self.who(a[2]))),
            0x04BFA240: lambda: ("order", "%s sits in %s at once" % (self.who(a[0]), self.who(a[2]))), 0x044C7440: lambda: ("order", "%s leaves the car" % self.who(a[0])),
            0x044C8410: lambda: ("order", "%s slides over" % self.who(a[0])), 0x04A87F20: lambda: ("weapon", "%s gets %s" % (self.who(a[0]), hex(a[4] & 0xFFFFFFFF))),
            0x04A8ECA0: lambda: ("weapon", "%s draws %s" % (self.who(a[0]), hex(a[2] & 0xFFFFFFFF))), 0x044BBFE0: lambda: ("blip", "at " + self.at(a[1], a[2])),
            0x044BC040: lambda: ("blip", "on " + self.who(a[1])), 0x044C2080: lambda: ("blip", "one less"), 0x044C29C0: lambda: ("blip", "picture " + hex(a[1] & 0xFFFFFFFF)),
            0x045043D0: lambda: ("route", "to the blip"), 0x044FCF20: lambda: ("route", "none"), 0x04A92EF0: lambda: ("car", "locked" if a[2] else "open"),
            0x04A7E390: lambda: ("car", "painted"), 0x04A93040: lambda: ("car", "doors shut"), 0x03E82F40: lambda: ("car", "others cleared away"),
            0x03C135B0: lambda: ("place", "%s at %s" % (self.who(a[0]), self.at(a[2], a[3]))), 0x04BC9280: lambda: ("place", "%s is gone" % self.who(self.w.m.read(a[0], 8)))}
        found = ways[at]() if at in ways else None
        if found:
            self.note(*found)
        if at in (0x03CD38F0, 0x03CD6350) and self.black != (at == 0x03CD38F0):
            self.black = at == 0x03CD38F0
            self.note("screen", "black in %d ms" % a[1] if self.black else "bright in %d ms" % a[1])

    def listen(self):
        natives, scene_method = self.w.G.natives, self.w.scene_method

        def heard(machine, at, args, count):
            if self.w.THREAD[0]:
                self.native(at, args)
            return natives(machine, at, args, count)

        def played(at, slot, args):
            result = scene_method(at, slot, args)
            if slot == 26:
                self.note("scene", self.w.G.world.played[-1])
            return result
        self.w.G.natives, self.w.scene_method = heard, played


def record(test, out):
    import mission_world                          # it goes to its own folder, port
    trace = Trace(mission_world)
    trace.listen()
    try:
        runpy.run_path(test, run_name="__main__")
    finally:
        with open(out, "w") as f:
            f.writelines("%d\t%s\t%s\n" % row for row in trace.rows)


def read(path):
    """[(milliseconds since the last scene or text, kind, text)], and when each was"""
    rows, anchor = [], 0
    with open(path) as f:
        for line in f:
            time, kind, text = line.rstrip("\n").split("\t")
            rows.append((int(time), int(time) - anchor, kind, text))
            anchor = int(time) if kind in ANCHORS else anchor
    return rows


def words(text):
    """A text's parts, with numbers as such"""
    parts = []
    for word in text.replace(",", " ").split():
        try:
            parts.append(float(word))
        except ValueError:
            parts.append(word)
    return parts


def is_same(one, other):
    a, b = words(one), words(other)
    return len(a) == len(b) and all(abs(x - y) < NEAR if isinstance(x, float) and isinstance(y, float) else x == y for x, y in zip(a, b))


def known_as(texts, others):
    """Each text by the other version's, where only its numbers are a little different"""
    return [next((o for o in others if is_same(t, o)), t) for t in texts]


def compare(first, second):
    """[(when in the first, when in the second, kind, text)]; None: this version does not do it"""
    a, b, found = read(first), read(second), []
    for kind in sorted({row[2] for row in a + b}):
        ours, theirs = [row for row in a if row[2] == kind], [row for row in b if row[2] == kind]
        texts = [row[3] for row in ours]
        matcher = difflib.SequenceMatcher(None, texts, known_as([row[3] for row in theirs], texts), False)
        for what, i, i_end, j, j_end in matcher.get_opcodes():
            if what == "equal":
                found += [(one, other, kind, one[3]) for one, other in zip(ours[i:i_end], theirs[j:j_end])]
                continue
            found += [(row, None, kind, row[3]) for row in ours[i:i_end]] + [(None, row, kind, row[3]) for row in theirs[j:j_end]]
    return a, b, found


def show(first, second):
    a, b, found = compare(first, second)
    both = [row for row in found if row[0] and row[1]]
    late = max((abs(one[1] - other[1]) for one, other, _, _ in both), default=0)
    print("%d things in the first, %d in the second; %d in both, at most %d ms apart after the scene or text before them" % (len(a), len(b), len(both), late))
    print("%9s %9s  %-8s %s" % ("first", "second", "", "+ms after the last scene or text; - where it does not happen"))
    for one, other, kind, text in sorted(found, key=lambda row: (row[0] or row[1])[0]):
        print("%9s %9s  %-8s %s" % ("+%d" % one[1] if one else "-", "+%d" % other[1] if other else "-", kind, text))


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "compare":
        show(*sys.argv[2:])
    elif len(sys.argv) == 3:
        record(os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]))
    else:
        raise SystemExit(__doc__)
