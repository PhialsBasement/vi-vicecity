"""Writes a car's three models for GTA VI from nothing: its bones, its solid shapes, its materials and its meshes. No file of a car of the game's is copied.

What the game's cars have in common (which bones, their flags, how doors turn, how a car's material is laid out) is in `laws`, by majority over all of them; the car's own places, sizes, body, wheels
and textures are the original's. It has no crash simulation: the game's near models have none either.
usage: new_car.py NAME MODEL.ivmd MODEL.wft COLOUR TEXTURES LAWS TOOL OUT      LAWS: folder of laws.json, laws2.json, places.json; TOOL: convert_vehicle
"""
import json
import math
import os
import struct
import subprocess
import sys
import zlib

import numpy as np

from new_vehicles import VEHICLES
from original_car import Body
from rpf9_rename import joaat

SYSTEM, GRAPHICS, PAGE, NONE = 0x50000000, 0x60000000, 0x10000, 0xFFFF
TIERS = {"": ((9998.0,), 1), "_mid": ((30.0, 9998.0), 2), "_hi": ((15.0,), 1)}      # the distances its levels show to, and how many it has
WHEELS = ("lf", "rf", "lr", "rr")
REAR_WHEELS_HANG_ON = ("spacer_sus_lr", "spacer_sus_rr", "camber_lr", "camber_rr")
ONE_BONE_EACH, OF_A_CAR = 0x80, 0x80000000        # of a mesh's draw data: without the first the game mixes several bones by weights that are not there, and the body is drawn at half its size
POSED_BONE = 18                                   # a bone's flag: the skeleton says how many have it, and the game keeps room for so many; with too few it crashes after a while
SPARE = 0x40
LIMITS_HEAD = 0x70                                # the game reads lists at 0x20, 0x30, 0x40 and 0x50 of it, and a text at 0x58
USUAL_TEXTURE = 48.0
MARGIN = 0.04                                     # metres
# Materials of the game's vehicles, by the numbers of their names: solid, with a picture of its own; the same laid over what is there, for badges; glass; and what a turning rotor looks like.
OPAQUE, BADGE, GLASS, BLUR = "29648098", "412da645", "fa9cc069", "4dc0ac6a"
FLAT = 0xAD54F974B44DD962                         # the game's picture of a bump that has none
GLOW = "emissivemultiplier"                       # of the solid material: what lamps have; 0 for a body
# What the corners' colours are for each, where not white: for glass which of the table's 256 materials, for the others that none is.
COLOURS = {OPAQUE: {25: (255, 0, 0, 0)}, BADGE: {}, GLASS: {24: (93, 13, 255, 255), 25: (255, 255, 0, 0), 26: (50, 0, 0, 0)}, BLUR: {24: (0, 0, 0, 190), 25: (0, 128, 128, 63), 26: (255, 255, 255, 255)}}
# What is kept of each corner, one after another: (slot, bytes, form)
STREAMS = ((0, 8, 0x10), (4, 4, 0x29), (24, 4, 0x1C), (28, 8, 0x10), (33, 8, 0x10), (29, 4, 0x26), (25, 4, 0x1C), (26, 4, 0x1C), (9, 4, 0x18), (20, 2, 0x39))
MORE_COORDINATES = ((30, 4, 0x26), (31, 4, 0x26))      # of a turning rotor besides
COORDINATES, WHOLE_COORDINATES = 28, {29: 4, 30: 14, 31: 15}      # the slot of the picture's coordinates; those that have them again as whole numbers, with the word of the head that says where they are
COORDINATE_ONE, HOLDS_TWO_SHORTS = 8192, 0x28
HEAD = 0x80
ALWAYS_THERE = struct.pack("<2Q", 0x3E, 0x2007F33E40)      # of a shape: what it is and what it meets


class Block:
    """A part of the file: things are added on 16 bytes, and none lies across a page's end unless it is longer than one"""

    def __init__(self, base):
        self.data, self.base = bytearray(), base

    def add(self, content):
        self.data += bytes(-len(self.data) % 16)
        at = len(self.data)
        if len(content) <= PAGE and at // PAGE != (at + max(len(content), 1) - 1) // PAGE:
            at = (at + PAGE - 1) // PAGE * PAGE
            self.data += bytes(at - len(self.data))
        self.data += content
        return at

    def room(self, size):
        """For a structure, with zeros after it: what the game reads past the part we know is then nothing, not the next thing in the file"""
        return self.add(bytes(size + SPARE))

    def put(self, at, form, *values):
        struct.pack_into("<" + form, self.data, at, *values)

    def point(self, at, to):
        self.put(at, "Q", self.base + to)

    def text(self, content):
        return self.add(content.encode() + b"\0")

    def finish(self):
        self.data += bytes(-len(self.data) % PAGE)
        return bytes(self.data)


def quaternion_matrix(q):
    """Rows, as the game has them: a point is a row"""
    x, y, z, w = np.array(q) / np.linalg.norm(q)
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y + z * w), 2 * (x * z - y * w)], [2 * (x * y - z * w), 1 - 2 * (x * x + z * z), 2 * (y * z + x * w)],
                     [2 * (x * z + y * w), 2 * (y * z - x * w), 1 - 2 * (x * x + y * y)]])


def other_side(name, over):
    """Whether one belongs to a left wheel and the other to a right one: neither moves with the other"""
    one, other = (set(text.split("_")) & set(WHEELS) for text in (name, over))
    return bool(one and other) and one != other


class Bones:
    """The car's bones, each at its place in the original, and what the original has not where the game's four-door cars have it, measured from the wheels"""

    def __init__(self, laws, original):
        places, all_bones = laws["places"], {name: ((flags, tag), parent) for name, (flags, tag, parent, _) in laws["laws"]["bones"].items()}
        wanted = {name for name, (_, count) in places["place"].items() if count >= original.most_have * places["cars"]} | original.car_places.keys() & all_bones.keys()
        wanted |= {"chassis"}
        hangs_on = {name: self.above(name, wanted, all_bones) for name in wanted}
        children = {}
        for name in sorted(wanted):
            children.setdefault(hangs_on[name], []).append(name)
        self.names, self.last = [], {}
        self.walk(children, "")
        self.number = {name: i for i, name in enumerate(self.names)}
        self.parent = [self.number.get(hangs_on[n], -1) for n in self.names]
        self.flags = [all_bones[n][0] for n in self.names]
        # In most cars the rear wheels hang on an axle that lies across; ours hang on the car itself, and stand straight.
        self.turn = [(0, 0, 0, 1) if n in REAR_WHEELS_HANG_ON else places["turn"].get(n, (0, 0, 0, 1)) for n in self.names]
        self.place = [self.place_of(n, original, places["place"]) for n in self.names]

    @staticmethod
    def above(name, wanted, all_bones):
        """The nearest bone it hangs on that the car has too; suspensions differ from car to car, and what leads round in a ring there hangs on the car itself"""
        if name == "chassis":
            return ""
        seen, over = {name}, all_bones[name][1]
        while over and (over not in wanted or other_side(name, over)) and over not in seen:
            seen.add(over)
            over = all_bones[over][1]
        if not over or over in seen or name in Bones.chain(over, wanted, all_bones):
            return "chassis"
        return over

    @staticmethod
    def chain(name, wanted, all_bones):
        """All that a bone hangs on, up to the car itself or to one that is there already"""
        seen = []
        while name and name not in seen:
            seen.append(name)
            name = all_bones[name][1]
        return seen

    def walk(self, children, parent):
        for name in children.get(parent, []):
            self.names.append(name)
            self.walk(children, name)
            self.last[name] = len(self.names)

    def place_of(self, name, original, usual):
        if name in original.car_places:
            return np.array(original.car_places[name], dtype=float)
        if name == "chassis" or name not in usual:
            return np.zeros(3)
        return original.usual_place(name, usual[name][0], usual) if any(usual[name][0]) else np.zeros(3)


def matrix(turn, place, corner):
    m = np.zeros((4, 4), "<f4")
    m[:3, :3], m[3, :3] = turn, place
    raw = bytearray(m.tobytes())
    raw[60:64] = corner
    return bytes(raw)


def with_turn_numbers(raw, turn):
    """A bone's own matrix has in the spare places of its second and third row 1 + t and -t, t being the sum of its diagonal: 4 and -3 for a bone that is not turned"""
    out, diagonal = bytearray(raw), float(np.trace(turn))
    struct.pack_into("<f", out, 28, 1 + diagonal), struct.pack_into("<f", out, 44, -diagonal)
    return bytes(out)


def names_tree(names):
    """The names once more, as the game looks them up: u16 how many, u16 size, then for each u16 to the next, u16 to those under it, i16 to its bone's number, which follow the names, and the name"""
    size = 4 + sum(7 + len(n) for n in names)
    out, at = bytearray(struct.pack("<2H", len(names), size)), 4
    for i, name in enumerate(names):
        length = 7 + len(name)
        out += struct.pack("<2Hh", length if i + 1 < len(names) else 0, 0, size + 2 * i - at) + name.encode() + b"\0"
        at += length
    return bytes(out + struct.pack("<%dH" % len(names), *range(len(names))))


def add_skeleton(s, bones, name):
    count, world = len(bones.names), []
    at, rows = s.room(0x80), s.room(80 * count)
    own, inverse = [], []
    for i, bone in enumerate(bones.names):
        turn, parent = quaternion_matrix(bones.turn[i]), bones.parent[i]
        over = world[parent] if parent >= 0 else (np.eye(3), np.zeros(3))
        step = (bones.place[i] - over[1]) @ over[0].T
        world.append((turn @ over[0], bones.place[i]))
        number = struct.pack("<I", joaat(bone.lower()))
        own.append(with_turn_numbers(matrix(turn, step, number), turn))
        inverse.append(matrix(world[i][0].T, -bones.place[i] @ world[i][0].T, bytes(4)))
        siblings = [k for k in range(i + 1, count) if bones.parent[k] == parent]
        flags, tag = bones.flags[i]
        s.put(rows + 80 * i, "4f3fI4f", *bones.turn[i], *step, joaat(bone.lower()), 1, 1, 1, 0)
        s.point(rows + 80 * i + 0x30, s.text(bone))
        s.put(rows + 80 * i + 0x40, "IhhHHHH", flags, siblings[0] if siblings else -1, parent, i, tag, i, bones.last[bone])
    slots = 1 << (2 * count).bit_length()
    table, used = [(0xFFFFFFFF, 0)] * slots, 0
    for i, bone in enumerate(bones.names):
        for key in (joaat(bone.lower()), bones.flags[i][1]):
            slot = key & slots - 1
            while table[slot][0] not in (0xFFFFFFFF, key):
                slot = slot + 1 & slots - 1
            if table[slot][0] == key:
                raise ValueError("two bones have the number %x" % key)
            table[slot], used = (key, i), used + 1
    hashes = [zlib.crc32((name + part).encode()) for part in ("names", "tree", "places")]
    posed = sum(flags >> POSED_BONE & 1 for flags, _ in bones.flags)
    s.put(at + 0x10, "2I2I", 1, 0, slots, used)
    s.put(at + 0x60, "3I6H", *hashes, count, count, count, count, count, posed)
    for field, to in ((0x20, s.add(b"".join(struct.pack("<2I", *t) for t in table))), (0x28, rows), (0x30, s.add(b"".join(inverse))), (0x38, s.add(b"".join(own))),
                      (0x40, s.add(struct.pack("<%dh" % count, *bones.parent))), (0x48, s.add(names_tree(bones.names)))):
        s.point(at + field, to)
    return at


class Shapes:
    """The solid parts: a box for each part of the car, and a wheel for each wheel. A part has a group, and a group one shape here, but for the chassis, which has two"""

    def __init__(self, laws, bones, original):
        self.laws, self.bones, self.kilos, self.radii, self.weight_middle, self.rows = laws, bones, original.kilos, original.radii, original.weight_middle, []
        original.add_solids(self)
        names = {row[0] for row in self.rows}
        self.groups = ["chassis"]                 # then those on it, then those on them: the parts on one part follow each other
        for group in self.groups:
            self.groups += sorted((n for n in names if self.over(n) == group), key=bones.number.get)
        self.rows.sort(key=lambda row: self.groups.index(row[0]))

    def over(self, name):
        """The group that a group hangs on: the nearest bone above it that is one"""
        i = self.bones.parent[self.bones.number[name]]
        while i >= 0 and self.bones.names[i] not in {row[0] for row in self.rows}:
            i = self.bones.parent[i]
        return self.bones.names[i] if i >= 0 else None

    def as_hard_to_turn(self, inertia):
        """Of one kilogram; what is flown by a larger one's forces is as hard to turn as that"""
        return np.array([radius ** 2 if radius else own for radius, own in zip(self.radii, inertia)])

    def mark(self, name):
        """What the part is and what it meets, in the list of shapes and in its own row: a propeller's differs from a body's"""
        marks = self.laws["laws2"].get("marks", {})
        return tuple(bytes.fromhex(m) for m in marks[name]) if name in marks else (ALWAYS_THERE, ALWAYS_THERE)

    def box(self, name, low, high, share):
        if name in self.bones.number:
            low, high = np.minimum(low, high).astype(float), np.maximum(low, high).astype(float)
            grown = np.maximum(high - low, 0.03)
            self.rows.append((name, (low + high) / 2 - grown / 2, (low + high) / 2 + grown / 2, share, None))

    def wheel(self, name, radius, width, share):
        place = self.bones.place[self.bones.number[name]]
        half = np.array([width / 2, radius, radius])
        self.rows.append((name, place - half, place + half, share, radius))

    def frames(self):
        """Each shape's place in the car, and how its bone is turned: a shape lies in its bone's own axes, and those of all solid parts here are the car's or half a turn from them"""
        result = []
        for name, low, high, _, radius in self.rows:
            i = self.bones.number[name]
            result.append((self.world(i), self.bones.place[i], low, high))
        return result

    def world(self, i):
        turn = np.eye(3)
        while i >= 0:
            turn, i = turn @ quaternion_matrix(self.bones.turn[i]), self.bones.parent[i]
        return turn

    def add(self, s):
        count = len(self.rows)
        total = sum(row[3] for row in self.rows)
        shapes, matrices, boxes, masses = [], [], [], []
        for (name, low, high, share, radius), (turn, place, _, _) in zip(self.rows, self.frames()):
            corners = (np.array([[x, y, z] for x in (low[0], high[0]) for y in (low[1], high[1]) for z in (low[2], high[2])]) - place) @ turn.T
            its_low, its_high = corners.min(axis=0), corners.max(axis=0)
            middle, half = (its_low + its_high) / 2, (its_high - its_low) / 2
            known = self.laws["laws2"]["shapes"].get(name, ("", "0" * 16, "0" * 8))
            at = s.room(0x80 if radius else 0x70)
            if radius:                            # a wheel's shape is round its own middle, with its axle along x
                middle = np.zeros(3)
            matrices.append(matrix(turn, place + (0 if radius else middle @ turn), struct.pack("<I", joaat(name.lower()))))
            inertia = (np.sum(half ** 2) - half ** 2) / 3
            volume = math.pi * radius * radius * 2 * half[0] if radius else 8 * float(np.prod(half))
            s.put(at + 0x10, "If", 0x108 if radius else 0x103, float(np.linalg.norm(half)))
            s.data[at + 0x18:at + 0x20] = struct.pack("<2I", joaat(name.lower()), 0) if not known[1].strip("0") else bytes.fromhex(known[1])
            margin = float(min(0.25 * half.min(), MARGIN))
            s.put(at + 0x20, "4f3fI", *half, margin, *-half, 2)
            s.data[at + 0x4C:at + 0x50] = bytes.fromhex(self.laws["laws2"]["shapes"]["wheel_lf"][2]) if radius else bytes(4)
            s.put(at + 0x60, "4f", *inertia, volume)
            mass = self.kilos * share / total
            shapes.append(at), boxes.append((low, high)), masses.append((mass, self.as_hard_to_turn(inertia) * mass))
        low, high = np.min([b[0] for b in boxes], axis=0), np.max([b[1] for b in boxes], axis=0)
        middle, half = (low + high) / 2, (high - low) / 2
        self.low, self.high, self.mass_middle = low, high, middle * [1, 1, 0] + [0, 0, low[2] + 0.35 * (high[2] - low[2])]
        if self.weight_middle:
            self.mass_middle = np.array(self.weight_middle)
        root = s.room(0xB0)
        lists = s.room(8 * count)
        for i, shape in enumerate(shapes):
            s.point(lists + 8 * i, shape)
        inertia = self.as_hard_to_turn((np.sum(half ** 2) - half ** 2) / 3)
        s.put(root + 0x10, "If", 0x106, float(np.linalg.norm(half)))
        s.put(root + 0x20, "4f3fI", *high, MARGIN, *low, 2), s.put(root + 0x40, "4f4f4f", *middle, 0, *self.mass_middle, 0, *inertia, 8 * float(np.prod(half)) * 0.4)
        frames = s.add(b"".join(matrices))
        s.point(root + 0x70, lists), s.point(root + 0x78, frames), s.point(root + 0x80, frames), s.point(root + 0x88, s.add(b"".join(self.mark(row[0])[0] for row in self.rows)))
        s.put(root + 0x98, "3H", count, count, 7), s.point(root + 0xA0, self.add_tree(s, boxes, low, high))
        self.add_groups(s, shapes, masses)
        return root, self.kilos * inertia

    @staticmethod
    def add_tree(s, boxes, low, high):
        """Boxes in boxes: each holds two halves, down to one shape"""
        nodes = []

        def build(members):
            at = len(nodes)
            box = np.min([boxes[i][0] for i in members], axis=0), np.max([boxes[i][1] for i in members], axis=0)
            nodes.append([box, members[0], 1])
            if len(members) > 1:
                axis = int(np.argmax(np.ptp([(boxes[i][0] + boxes[i][1]) / 2 for i in members], axis=0)))
                members = sorted(members, key=lambda i: boxes[i][0][axis] + boxes[i][1][axis])
                build(members[:(len(members) + 1) // 2]), build(members[(len(members) + 1) // 2:])
                nodes[at][1:] = [len(nodes) - at, 0]
        build(list(range(len(boxes))))
        middle, step = (low + high) / 2, (high - low) / 2 / 32767
        rows = b"".join(struct.pack("<6h2H", *(int(v) for v in np.clip(np.concatenate([np.floor((b[0] - middle) / step), np.ceil((b[1] - middle) / step)]), -32767, 32767)), first, size) for b, first, size in nodes)
        at, list_at = s.room(0x70), s.add(rows)
        s.put(at, "3fI4f4f4f4f", *low, 1, *high, 0.005, *middle, 0.0025, *(1 / step), 1.3e7, *step, 7.6e-8)
        s.point(at + 0x50, list_at), s.put(at + 0x58, "2I", len(nodes), len(nodes))
        return at

    def add_groups(self, s, shapes, masses):
        names = [row[0] for row in self.rows]
        usual = self.laws["laws"]["groups"]
        self.groups_at, self.children_at = s.room(112 * len(self.groups)), s.room(80 * len(shapes))
        for g, name in enumerate(self.groups):
            under = [i for i, other in enumerate(self.groups) if self.over(other) == name]
            if under and under != list(range(under[0], under[0] + len(under))):
                raise ValueError("the parts on %s do not follow each other" % name)
            first, end = names.index(name), names.index(name) + names.count(name)
            parent = self.groups.index(self.over(name)) if self.over(name) else NONE
            at, rest = self.groups_at + 112 * g, bytes.fromhex(usual[name][0])
            s.put(at + 8, "2I", joaat(name.lower()), 0)
            s.put(at + 0x10, "12H", self.bones.number[name], 0, under[0] if under else NONE, parent, len(under), first, end, end, end, NONE, NONE, NONE)
            s.data[at + 0x28:at + 0x64], s.data[at + 0x68:at + 0x70] = rest[:60], rest[60:68]
            s.put(at + 0x64, "I", 0x56400000), s.put(at + 0x68, "H", g)
        for i, (shape, (mass, inertia)) in enumerate(zip(shapes, masses)):
            at = self.children_at + 80 * i
            s.put(at, "4f4f3ff", 0, 0, 0, 1, 0, 0, 0, 0, *inertia, mass)
            s.point(at + 0x30, shape)
            s.data[at + 0x38:at + 0x48] = self.mark(names[i])[1]
            s.put(at + 0x48, "2H", self.groups.index(names[i]), i)


def add_texture(s, number):
    at, node = s.room(0x70), s.add(struct.pack("<4Q", 6, number & 0xFFFFFFFF, 0, number))
    s.put(node + 0x10, "Q", SYSTEM + node | 5)
    s.point(at + 0x30, node + 0x10)
    s.put(at + 0x10, "I", 0x980), s.put(at + 0x3C, "4I", 0x00010001, 0x000100FF, 0x00010000, 0)
    return at


def add_material(s, laws, kind, own):
    """`own`: {parameter's name, or its number: a texture's number}; the others are the game's plain ones for cars"""
    layout, values, ends, _, at_18, at_30, textures = laws["laws2"]["materials"][kind]
    layout, values = bytes.fromhex(layout), bytearray.fromhex(values)
    textures = list(textures)
    for number, word in struct.iter_unpack("<2I", layout[8:]):
        if number == joaat(GLOW):
            struct.pack_into("<f", values, (word >> 10 & 0xFFF) * 4, 0)
        for name, texture in own.items():
            if word & 3 == 0 and number == (name if isinstance(name, int) else joaat(name)):
                textures[word >> 2] = texture
    at, slots, settings = s.room(0x40), s.room(8 * len(textures)), s.room(8 + len(values) + 16)
    s.point(settings, settings + 8)
    s.data[settings + 8:settings + 8 + len(values)] = values
    s.put(settings + 8 + len(values), "2I", 0xE4E4E4E4, 0xFFAA5500)
    for i, texture in enumerate(textures):
        if texture:
            s.point(slots + 8 * i, add_texture(s, texture))
    s.put(at, "2I", int(kind, 16), 0x6D657461)
    s.point(at + 8, settings), s.point(at + 0x10, slots), s.point(at + 0x20, s.add(layout))
    s.data[at + 0x18:at + 0x20], s.data[at + 0x30:at + 0x38], s.data[at + 0x38:at + 0x40] = bytes.fromhex(at_18), bytes.fromhex(at_30), bytes.fromhex(ends)
    return at, bytes.fromhex(ends)[1]


def add_buffer(s, g, data, unit, use):
    at, view = s.room(0x50), s.room(0x20)
    s.put(view + 0x10, "Q", 0xFFFFFFFFFFFF0214)
    s.put(at + 8, "3I", len(data) // 4, unit, use), s.put(at + 0x18, "Q", GRAPHICS + g.add(data)), s.point(at + 0x28, view)
    return at


def offsets(streams, count):
    """{slot: where its numbers start}"""
    result, at = {}, HEAD
    for slot, size, _ in streams:
        at += -at % min(size, 4)
        result[slot] = at
        at += size * count
    return result


def add_layout(s, count, streams):
    at, starts = s.room(0x140), offsets(streams, count)
    for slot in range(52):
        s.put(at + 4 * slot, "I", HEAD)
    for slot, size, form in streams:
        s.put(at + 4 * slot, "I", starts[slot])
        s.data[at + 0xD0 + slot], s.data[at + 0x104 + slot] = size, form
    s.put(at + 0x138, "Q", count << 10 | sum(size for _, size, _ in streams) << 2 | 1)
    return at


class Mesh:
    def __init__(self, material, bone, head, low, high, vertices, clusters, streams):
        self.material, self.bone, self.low, self.high, self.vertices, self.clusters, self.streams = material, bone, low, high, vertices, clusters, streams
        self.vertex_count, self.cluster_count, self.triangle_count, self.reference_count = head[:4]


def add_level(s, g, meshes, bone_count, level):
    count = len(meshes)
    low, high = np.min([m.low for m in meshes], axis=0), np.max([m.high for m in meshes], axis=0)
    model, pointers = s.room(0x40), s.room(8 * count)
    boxes = b"".join(struct.pack("<8f", *a, a[0], *b, b[0]) for a, b in [(low, high), *((m.low, m.high) for m in meshes)])
    used = bytearray(144 * count)
    for i, mesh in enumerate(meshes):
        used[144 * i] |= 1
        used[144 * i + mesh.bone // 8] |= 1 << mesh.bone % 8
        at, clusters = s.room(0x50), s.room(0x20)
        vertices = add_buffer(s, g, mesh.vertices, 0x00090004, 0x1601)
        s.point(vertices + 0x40, add_layout(s, mesh.vertex_count, mesh.streams))
        s.point(clusters, add_buffer(s, g, mesh.clusters, 0x00080004, 0x1380))
        s.put(clusters + 8, "2HI", mesh.cluster_count, mesh.triangle_count, mesh.reference_count << 8 | ONE_BONE_EACH | OF_A_CAR)
        s.point(at + 8, vertices), s.point(at + 0x40, clusters)
        s.put(at + 0x2C, "IQ", bone_count, zlib.crc32(mesh.vertices + bytes([level, i % 256])) << 24 | (i + 1) << 8)
        s.point(pointers + 8 * i, at)
    s.point(model + 8, pointers), s.put(model + 0x10, "2HI", count, count, bone_count)
    s.point(model + 0x18, s.add(boxes)), s.point(model + 0x20, s.add(struct.pack("<%dH" % count, *(m.material for m in meshes)))), s.point(model + 0x28, s.add(bytes(used)))
    s.put(model + 0x30, "8B", bone_count & 255, 0x31, 0, 0, 0xFF, 1, count & 255, count >> 8)
    models = s.room(8)
    s.point(models, model)
    entry = s.room(0x10)
    s.point(entry, models), s.put(entry + 8, "2H", 1, 1)
    return entry


def add_table(s, meshes, levels):
    """Which part of the next list belongs to each level, model and mesh, a box for each mesh, and sixteen numbers of its textures"""
    count, all_of = len(meshes), len(meshes) * levels
    ranges = lambda pairs: b"".join(struct.pack("<2H", *p) for p in pairs)
    box = lambda m: struct.pack("<4f4f12f", *m.low, 0, *m.high, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0)
    lists = ((struct.pack("<4f", *[USUAL_TEXTURE] * 4) * 4 * all_of, 4 * all_of), (ranges((i, i + 1) for i in range(levels)), levels), (ranges((i * count, (i + 1) * count) for i in range(levels)), levels),
             (ranges((i, i + 1) for i in range(all_of)), all_of), (b"".join(box(m) for m in meshes) * levels, all_of))
    at = s.room(0x70)
    for i, (content, length) in enumerate(lists):
        s.point(at + 16 * i, s.add(content)), s.put(at + 16 * i + 8, "2H", length, length)
    return at


def add_limits(s, laws, bones):
    """How far the parts that open turn"""
    rows = b""
    exact = {3.14: math.pi, 1.26: 0.4 * math.pi, 0.17: math.radians(10)}      # the laws have them rounded
    for name in ("door_dside_f", "door_pside_f", "door_dside_r", "door_pside_r", "bonnet", "boot", "ROTOR_MAIN_CYCLIC"):
        if name in bones.number:
            limit = [math.copysign(exact.get(abs(v), abs(v)), v) for v in laws["laws2"]["limits"][name][:8]]
            rows += struct.pack("<8f4I", *limit, joaat(name.lower()), 0, 0, 0)
    at = s.room(LIMITS_HEAD)
    s.put(at + 0x10, "I", 1), s.put(at + 0x28, "2I", len(rows) // 48, len(rows) // 48), s.point(at + 0x30, s.add(rows))
    return at


def write_model(name, tier, laws, original, body, meshes):
    s, g, title = Block(SYSTEM), Block(GRAPHICS), name + tier
    distances, levels = TIERS[tier]
    head, drawable, bones = s.room(0x130), s.room(0x110), body.bones
    shapes = Shapes(laws, bones, original)
    root, inertia = shapes.add(s)
    label = s.text(title)

    archetype = s.room(0xD0)
    s.put(archetype + 0x10, "I", 2), s.point(archetype + 0x18, label), s.point(archetype + 0x20, root)
    s.put(archetype + 0x28, "6I", 0x3F, 0, 0xFFFFFFFF, 0xFFFFFFFF, 0x10000, 0xFFFF)
    s.put(archetype + 0x40, "12f", *inertia, original.kilos, *(1 / inertia), 1 / original.kilos, 1, 150, 2 * math.pi, 1)
    for at, value in ((0x70, 0.02), (0x80, 0.02), (0x90, 0.01), (0xA0, 0.02), (0xB0, 0.02), (0xC0, 0.01)):
        s.put(archetype + at, "3f", value, value, value)

    group, made = s.room(0x40), [add_material(s, laws, *m) for m in body.materials]
    pointers = s.room(8 * len(made))
    for i, (at, _) in enumerate(made):
        s.point(pointers + 8 * i, at)
    s.point(group + 0x10, pointers), s.put(group + 0x18, "2H", len(made), len(made))

    low, high = np.min([m.low for m in meshes], axis=0), np.max([m.high for m in meshes], axis=0)
    ball = (*((low + high) / 2), float(np.linalg.norm(high - low) / 2))
    s.point(drawable + 0x10, group), s.point(drawable + 0x18, add_skeleton(s, bones, title))
    s.put(drawable + 0x20, "4f4f4f", *ball, *low, 0, *high, 0)
    passes = 0xFF00 | sum({1 << made[m.material][1] for m in meshes})
    for level in range(levels):
        s.point(drawable + 0x50 + 8 * level, add_level(s, g, meshes, len(bones.names), level)), s.put(drawable + 0x80 + 4 * level, "I", passes)
    s.put(drawable + 0x70, "4f", *(distances + (9998.0,) * (4 - len(distances))))
    s.point(drawable + 0x90, add_limits(s, laws, bones)), s.point(drawable + 0xA8, s.text(title + ".#ft")), s.point(drawable + 0xB0, add_table(s, meshes, levels))
    s.put(drawable + 0xB8, "I", 3), s.put(drawable + 0xC8, "I", 1)

    for field, to in ((0x10, archetype), (0x18, drawable), (0x20, shapes.groups_at), (0x28, shapes.children_at), (0xA8, label)):
        s.point(head + field, to)
    s.put(head + 0x30, "4H", 1, 1, len(shapes.groups), len(shapes.rows))
    s.put(head + 0x60, "3f", *shapes.mass_middle), s.put(head + 0x80, "4f", *ball)
    s.put(head + 0xB8, "I", 0x41010421), s.put(head + 0xC0, "5f", -1, -1, -1, 1, 0.7), s.put(head + 0xD8, "I", NONE)
    s.put(head + 0x100, "I", len(bones.names)), s.put(head + 0x11C, "f", 1), s.put(head + 0x12C, "I", joaat("chassis"))
    pages = s.room(0x30)
    s.data[pages + 8:pages + 10] = b"\1\1"          # both parts are whole pages
    s.point(head + 8, pages)
    system, graphics = s.finish(), g.finish()
    return struct.pack("<I", len(system)) + system + graphics


def coloured(vertices, count, colours):
    """The corners' bytes with other colours. `colours`: {slot: four bytes}"""
    out, starts = bytearray(vertices), offsets(STREAMS, count)
    for slot, colour in colours.items():
        out[starts[slot]:starts[slot] + 4 * count] = bytes(colour) * count
    return bytes(out)


def with_coordinates(vertices, count):
    """The corners' bytes with the picture's coordinates in all four places where a layered material may look for them"""
    streams = STREAMS + MORE_COORDINATES
    starts = offsets(streams, count)
    out = bytearray(vertices).ljust(starts[MORE_COORDINATES[-1][0]] + 4 * count, b"\0")
    given = np.frombuffer(vertices, "<f4", 2 * count, starts[COORDINATES])
    whole = np.clip(np.round(given * COORDINATE_ONE), -32768, 32767).astype("<i2").tobytes()
    for slot, word in WHOLE_COORDINATES.items():
        out[starts[slot]:starts[slot] + len(whole)] = whole
        struct.pack_into("<I", out, 4 * word, starts[slot] << 7 | HOLDS_TWO_SHORTS)
    return bytes(out), streams


def textures_of(laws, materials):
    """The numbers of all pictures that the materials take, the game's own too: the car's row in the archive lists them, and the game has them ready by it"""
    own = {t for _, textures in materials for t in textures.values()}
    return sorted(own | {t for kind, _ in materials for t in laws["laws2"]["materials"][kind][6] if t})


def pack_meshes(tool, out, body):
    """The meshes as the game takes them"""
    given, made = os.path.join(out, "body.tmp"), os.path.join(out, "meshes.tmp")
    with open(given, "wb") as f:
        f.write(b"VIVB" + struct.pack("<I", len(body.meshes)))
        for _, bone, vertices, indices in body.meshes:
            f.write(struct.pack("<3I", bone, len(vertices), len(indices)) + vertices.tobytes() + indices.tobytes())
    subprocess.run([tool, given, made], check=True)
    with open(made, "rb") as f:
        data = f.read()
    os.remove(given), os.remove(made)
    meshes, at = [], 0
    for material, bone, _, _ in body.meshes:
        head, box = struct.unpack_from("<6I", data, at), struct.unpack_from("<6f", data, at + 24)
        at += 48
        vertices, clusters = data[at:at + head[4]], data[at + head[4]:at + head[4] + head[5]]
        at += head[4] + head[5]
        pad = lambda b: b + bytes(-len(b) % 4)
        kind, streams = body.materials[material][0], STREAMS
        vertices = coloured(vertices, head[0], COLOURS[kind])
        if kind == BLUR:
            vertices, streams = with_coordinates(vertices, head[0])
        meshes.append(Mesh(material, bone, head, np.array(box[:3]), np.array(box[3:]), pad(vertices), pad(clusters), streams))
    return meshes


def read_laws(folder):
    result = {}
    for name in ("laws", "laws2", "places"):
        with open(os.path.join(folder, name + ".json"), encoding="utf-8") as f:
            result[name] = json.load(f)
    return result


def main(name, dump, wft, colour, textures, laws, tool, out):
    laws, original = read_laws(laws), VEHICLES[name].open(dump, wft)
    os.makedirs(out, exist_ok=True)
    bones = Bones(laws, original)
    body = Body(original, os.path.splitext(os.path.basename(wft))[0], textures, colour, bones, {"blur": BLUR, "glass": GLASS, "badges": BADGE}, OPAQUE, FLAT)
    meshes = pack_meshes(tool, out, body)
    for tier in TIERS:
        with open(os.path.join(out, name + tier + ".zft"), "wb") as f:
            f.write(write_model(name, tier, laws, original, body, meshes))
    with open(os.path.join(out, name + ".tsv"), "w", encoding="utf-8") as f:
        f.writelines(body.texture_rows())
    with open(os.path.join(out, name + ".textures"), "w", encoding="utf-8") as f:
        f.writelines("%016x\n" % number for number in textures_of(laws, body.materials))
    print("%s: %d bones, %d meshes, %d triangles, %d textures, all written anew" % (name, len(bones.names), len(meshes), sum(m.triangle_count for m in meshes), len(body.used)))


if __name__ == "__main__":
    if len(sys.argv) != 9:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
