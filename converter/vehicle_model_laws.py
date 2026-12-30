"""What the models of GTA VI's vehicles have in common, by majority: for new_car.py, which takes nothing from any one of them.

  laws.json     bones {name: [flags, tag, parent, how many have it]}, groups {name: [bytes of a solid part's group]}
  laws2.json    shapes, limits and marks of the solid parts by their bones' names, and materials {kind: layout, values, ends, _, two numbers, pictures}
  places.json   place {bone: [where, how many have it]}, turn {bone: its rotation}
For cars, a place is measured from the wheels: in parts of the track, of the wheelbase, and in metres over the rear axle. For what flies, in parts of its length.
usage: vehicle_model_laws.py cars OUT | vehicle_model_laws.py flyers CARS OUT NAME...      CARS: the OUT of the cars, whose materials and wheels the others take
"""
import collections
import json
import os
import struct
import sys

import numpy as np

import rpf9_fs
from rpf9_namehash import name_hash
from vi_fragment import SYSTEM, Fragment

VEHICLES, FLYERS = "levels/levels/americas/vehicles", "vehicles_flyers"
MODEL_VERSION, LEAST_BYTES, LEAST_BONES = 3, 400000, 100      # of a car's far model: smaller ones are its parts
CAR_CLASSES, SIMILAR_CLASSES = "vehicles_cars_", ("vans", "ambulance", "police", "security")
WHEELS = ("wheel_lf", "wheel_rf", "wheel_lr", "wheel_rr")
PAINTS = (0x412DA645, 0xFA9CC069, 0x5A693BBE, 0x4AA38282, 0x476AC73A, 0x4D2B05E7)      # a car's materials: one car's values go together
SOLID, ROTOR = 0x29648098, 0x4DC0AC6A             # with a picture of its own; a spinning rotor's: each value by itself
ONE_OF_THREE = 0xA0                               # a pointer that only one of a car's three models has: so each car counts once
BONE_ROWS, BONE_BYTES, GROUP_BYTES, CHILD_BYTES, LIMIT_BYTES = 0x28, 80, 112, 80, 48
END_OF_VALUES = struct.pack("<2I", 0xE4E4E4E4, 0xFFAA5500)      # stands behind a material's own
Votes = lambda: collections.defaultdict(collections.Counter)


def best(votes):
    return {key: seen.most_common(1)[0][0] for key, seen in votes.items()}


def rounded(values, places):
    return tuple(round(v, places) for v in values)


def fragments(browser, archive):
    """The far models in one of the game's archives of vehicles"""
    folder = browser.resolve(VEHICLES + "/" + archive)
    for _, entry in browser.children(folder):
        if entry is None or entry.resource_version != MODEL_VERSION or entry.decoded < LEAST_BYTES:
            continue
        data = folder.archive.read(entry)
        try:
            yield Fragment(data[:entry.system_size], b"")
        except ValueError:                        # no skeleton: a part of a vehicle
            continue


class SolidParts:
    """The solid parts of a model, with the bones that they are on"""

    def __init__(self, fragment, names):
        self.f, self.names = fragment, names
        self.root, self.groups, self.children = fragment.ptr(fragment.ptr(0x10) + 0x20), fragment.ptr(0x20), fragment.ptr(0x28)

    def group_rows(self):
        """(bone, what its group is like)"""
        for i in range(self.f.read("H", 0x34)[0]):
            at = self.groups + GROUP_BYTES * i
            yield self.names[self.f.read("H", at + 0x10)[0]], (self.f.v[at + 0x28:at + 0x64] + self.f.v[at + 0x68:at + 0x70]).hex()

    def shape_rows(self):
        """(bone, its shape's kind and numbers, what it is and what it meets)"""
        f = self.f
        for i in range(f.read("H", self.root + 0x98)[0]):
            shape, child = f.ptr(f.ptr(self.root + 0x70) + 8 * i), self.children + CHILD_BYTES * i
            bone = self.names[f.read("H", self.groups + GROUP_BYTES * f.read("H", child + 0x48)[0] + 0x10)[0]]
            mark = f.ptr(self.root + 0x88) + 16 * i
            yield bone, (hex(f.read("H", shape + 0x10)[0]), f.v[shape + 0x18:shape + 0x20].hex(), f.v[shape + 0x4C:shape + 0x50].hex()), (f.v[mark:mark + 16].hex(), f.v[child + 0x38:child + 0x48].hex())


def limit_rows(f, names):
    """(bone, how far it turns)"""
    if not f.read("Q", f.draw + 0x90)[0]:
        return
    rows, head = f.ptr(f.skeleton + BONE_ROWS), f.ptr(f.draw + 0x90)
    by_number = {f.read("I", rows + BONE_BYTES * i + 0x1C)[0]: name for i, name in enumerate(names)}
    for i in range(f.read("H", head + 0x28)[0]):
        at = f.ptr(head + 0x30) + LIMIT_BYTES * i
        yield by_number.get(f.read("I", at + 32)[0], "?"), rounded(f.read("8f", at), 2)


class Material:
    """One material of a model, as it lies in the file"""

    def __init__(self, f, at):
        layout, own = f.ptr(at + 0x20), f.ptr(f.ptr(at + 8))
        textures, count = f.v[layout + 1], f.v[layout + 4]
        words = [f.read("I", layout + 12 + 8 * k)[0] for k in range(count)]
        size = max([(word >> 8 & 0x3FFF) + 4 * (word >> 22) for word in words if word & 3 == 3] or [0])      # where its last value ends
        self.layout, self.values = f.v[layout:layout + 8 + 8 * count].hex(), bytes(f.v[own:own + size]).split(END_OF_VALUES)[0]
        self.ends = tuple(f.v[at + k:at + k + 8].hex() for k in (0x38, 0x18, 0x30))
        self.pictures = tuple(self.picture(f, f.read("Q", f.ptr(at + 0x10) + 8 * k)[0]) for k in range(textures))

    @staticmethod
    def picture(f, slot):
        return f.read("Q", (f.read("Q", slot - SYSTEM + 0x30)[0] & ~7) - SYSTEM + 8)[0] if slot else 0


def materials_of(f, wanted):
    """(kind, material) of a model"""
    if f.read("Q", f.draw + 0x10)[0] >> 28 != SYSTEM >> 28:
        return
    group = f.ptr(f.draw + 0x10)
    for i in range(f.read("H", group + 0x18)[0]):
        at = f.ptr(f.ptr(group + 0x10) + 8 * i)
        kind, = f.read("I", at)
        if kind in wanted:
            yield kind, Material(f, at)


def material_row(layout, values, ends, pictures):
    return [layout, values, ends[0], 0, ends[1], ends[2], list(pictures)]


def common_materials(found):
    """{kind: the row that most have}, of `found`: [(kind, material)]"""
    rows, by_kind = {}, collections.defaultdict(list)
    for kind, material in found:
        by_kind[kind].append(material)
    for kind, materials in by_kind.items():
        if kind in PAINTS:
            whole = collections.Counter((m.layout, m.values.hex(), m.ends, m.pictures) for m in materials).most_common(1)[0][0]
            rows["%08x" % kind] = material_row(*whole)
            continue
        layout = collections.Counter((m.layout, len(m.values)) for m in materials).most_common(1)[0][0][0]
        same = [m for m in materials if m.layout == layout]
        vote = lambda items: collections.Counter(items).most_common(1)[0][0]
        words = [vote(m.values[at:at + 4] for m in same) for at in range(0, len(same[0].values), 4)]
        rows["%08x" % kind] = material_row(layout, b"".join(words).hex(), vote(m.ends for m in same), [vote(column) for column in zip(*(m.pictures for m in same))])
    return rows


class Laws:
    def __init__(self):
        self.vehicles = self.placed = 0
        self.bones, self.parents, self.groups, self.shapes, self.marks, self.limits, self.turns = (Votes() for _ in range(7))
        self.places = collections.defaultdict(list)

    def add_skeleton(self, f, bones):
        self.vehicles += 1
        rows = f.ptr(f.skeleton + BONE_ROWS)
        for i, bone in enumerate(bones):
            at = rows + BONE_BYTES * i
            self.bones[bone["name"]][f.read("I", at + 0x40)[0], f.read("H", at + 0x4A)[0]] += 1
            self.parents[bone["name"]]["" if bone["parent"] is None else bones[bone["parent"]]["name"]] += 1

    def add_groups(self, solid):
        for bone, row in solid.group_rows():
            self.groups[bone][row] += 1

    def add_shapes(self, f, names, solid):
        for bone, row in limit_rows(f, names):
            self.limits[bone][row] += 1
        for bone, shape, mark in solid.shape_rows():
            self.shapes[bone][shape] += 1
            self.marks[bone][mark] += 1

    def add_places(self, f, bones, place_of):
        self.placed += 1
        rows = f.ptr(f.skeleton + BONE_ROWS)
        for i, bone in enumerate(bones):
            self.places[bone["name"]].append(place_of(bone["pivot"]))
            self.turns[bone["name"]][rounded(f.read("4f", rows + BONE_BYTES * i), 3)] += 1

    def write(self, out, laws2, digits):
        bones, parents = best(self.bones), best(self.parents)
        os.makedirs(out, exist_ok=True)
        write_json(out, "laws", {"cars": self.vehicles, "bones": {name: [*bones[name], parents[name], sum(self.bones[name].values())] for name in bones},
                                 "groups": {name: [row] for name, row in best(self.groups).items()}})
        write_json(out, "laws2", laws2)
        write_json(out, "places", {"cars": self.placed, "place": {name: [np.median(places, axis=0).round(digits).tolist(), len(places)] for name, places in self.places.items()}, "turn": best(self.turns)})


def write_json(out, name, content):
    with open(os.path.join(out, name + ".json"), "w", encoding="utf-8") as f:
        json.dump(content, f)


def read_json(folder, name):
    with open(os.path.join(folder, name + ".json"), encoding="utf-8") as f:
        return json.load(f)


def from_the_wheels(bones):
    """How a place in this car is measured"""
    at = {bone["name"]: np.array(bone["pivot"]) for bone in bones}
    front, rear, half_track = (at["wheel_lf"] + at["wheel_rf"]) / 2, (at["wheel_lr"] + at["wheel_rr"]) / 2, at["wheel_rf"][0]
    return lambda p: [p[0] / half_track, (p[1] - rear[1]) / (front[1] - rear[1]), p[2] - rear[2]]


def is_car_class(archive):
    return archive.startswith("vehicles_") and ("cars" in archive or archive.split("_")[1] in SIMILAR_CLASSES)


def add_car(laws, materials, f, is_of_car_class):
    bones = f.bones()
    names = {bone["name"] for bone in bones}
    if len(bones) < LEAST_BONES:
        return
    solid = SolidParts(f, [bone["name"] for bone in bones])
    has_wheels = names.issuperset(WHEELS)
    if has_wheels and "door_dside_f" in names:
        laws.add_skeleton(f, bones)
        laws.add_groups(solid)
    if not is_of_car_class:
        return
    laws.add_shapes(f, solid.names, solid)
    materials.extend(materials_of(f, (*PAINTS, SOLID)))
    if has_wheels and "door_dside_r" in names and f.read("Q", ONE_OF_THREE)[0]:
        laws.add_places(f, bones, from_the_wheels(bones))


def cars(out):
    browser, laws, materials = rpf9_fs.Browser(), Laws(), []
    for archive in [name for name, _ in browser.children(browser.resolve(VEHICLES)) if is_car_class(name)]:
        for f in fragments(browser, archive):
            add_car(laws, materials, f, archive.startswith(CAR_CLASSES))
    rotors = [found for f in fragments(browser, FLYERS) for found in materials_of(f, (ROTOR,))]
    laws.write(out, {"shapes": best(laws.shapes), "limits": best(laws.limits), "materials": common_materials(materials + rotors)}, 4)
    print("%d cars, %d of them with four doors; %d materials" % (laws.vehicles, laws.placed, len(materials) + len(rotors)))


def flyers(of_cars, out, *names):
    browser, laws = rpf9_fs.Browser(), Laws()
    folder = browser.resolve(VEHICLES + "/" + FLYERS)
    entries = {bytes(entry.name_hash): entry for _, entry in browser.children(folder) if entry is not None}
    for name in names:
        entry = entries[name_hash(name)]
        f = Fragment(folder.archive.read(entry)[:entry.system_size], b"")
        bones = f.bones()
        solid = SolidParts(f, [bone["name"] for bone in bones])
        length = f.read("f", f.draw + 0x44)[0] - f.read("f", f.draw + 0x34)[0]
        laws.add_skeleton(f, bones), laws.add_groups(solid), laws.add_shapes(f, solid.names, solid)
        laws.add_places(f, bones, lambda p: [v / length for v in p])
    cars_own = read_json(of_cars, "laws2")
    shapes = {**cars_own["shapes"], **{name: shape for name, shape in best(laws.shapes).items() if not name.startswith("wheel")}}
    laws.write(out, {"shapes": shapes, "limits": best(laws.limits), "marks": best(laws.marks), "materials": cars_own["materials"]}, 5)
    print("%d vehicles that fly: %s" % (laws.vehicles, " ".join(names)))


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "cars":
        cars(sys.argv[2])
    elif len(sys.argv) > 4 and sys.argv[1] == "flyers":
        flyers(*sys.argv[2:])
    else:
        raise SystemExit(__doc__)
