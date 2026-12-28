"""Checks a car of new_car.py and new_car_records.py as OpenVI reads it, against the original: seats, doors, hood, trunk, wheels, sizes, lists, and the names by which its files find each other.

usage: check_vehicle.py NAME MODEL.ivmd MODEL.wft MADE      MADE: with NAME.zft, NAME_mid.zft, NAME_hi.zft, NAME.records, NAME.surfaces and NAME.volume
"""
import os
import struct
import sys

import numpy as np

import new_car_records as made_by
import rpf9_model
from new_car import quaternion_matrix
from new_vehicles import VEHICLES
from psolib_path import ParsedResource
from rpf9_namehash import name_hash
from rpf9_rename import joaat
from vi_fragment import Fragment

TIERS, WHEELS = ("", "_mid", "_hi"), ("lf", "rf", "lr", "rr")
CLOSE = 0.005                                     # metres, between a part of ours and the original's
SOLID_PAST = 0.05                                 # what the solid shapes may go past what is seen
GRAPHICS, BONE_SLOT, RANGE_AT, RANGE, STRAIGHT = 0x60000000, 20, 0x7C, 4.0, 0.1      # of a mesh's data: which bone, and how many metres its second places go
ONE_POINT = 0.001                                 # metres
POSED_BONE = 18                                   # a bone's flag, counted at +0x76 of the skeleton in all ten cars looked at
WEIGHT_SLOT, CAR_FLAG, ONE_BONE_FLAG = 16, 0x80000000, 0x80      # so in all 371 meshes of four of the game's cars, but for 24 without the first
SEAT_DEPTH, CLOSE_SEAT = 0.45, 0.05               # metres: a seat's back is behind where one sits, by less than this, and in line with it
LIST, KINDS = "0xb411fa7e", ["0x6b510a2", "0x35113883", "0xe59aa857", "0x78814510", "0x51019114", "0xfc1c7000", "0xcaef606", "0x77f2b89e"]
SURFACES, VOLUME = "0xf14244fd", "0x9db7742e"


def read_model(path):
    with open(path, "rb") as f:
        data = f.read()
    system, = struct.unpack_from("<I", data)
    return Fragment(data[4:4 + system], data[4 + system:]), rpf9_model.Resource(data[4:], system)


def lists(f):
    """What is wrong with the lists of a car's meshes, which the game walks as it loads"""
    drawable, levels, problems = f.draw, [], []
    for level in range(4):
        if f.read("Q", drawable + 0x50 + 8 * level)[0]:
            entry = f.ptr(drawable + 0x50 + 8 * level)
            models = [f.ptr(f.ptr(entry) + 8 * i) for i in range(f.read("H", entry + 8)[0])]
            levels.append([[f.ptr(f.ptr(m + 8) + 8 * i) for i in range(f.read("H", m + 0x36)[0])] for m in models])
    meshes = [g for level in levels for model in level for g in model]
    if len(set(meshes)) != len(meshes):
        problems.append("two levels share a mesh")
    if len({f.read("Q", g + 0x30)[0] for g in meshes}) != len(meshes):
        problems.append("two meshes have one number")
    table = f.ptr(drawable + 0xB0)
    counts = [f.read("H", table + 16 * i + 8)[0] for i in range(5)]
    want = [4 * len(meshes), len(levels), sum(map(len, levels)), len(meshes), len(meshes)]
    if counts != want:
        problems.append("the table is for %s, and there are %s" % (counts, want))
    for i in (1, 2, 3):                           # each says which part of the next list is its own, without a gap
        pairs = [f.read("2H", f.ptr(table + 16 * i) + 4 * k) for k in range(counts[i])]
        if [p[0] for p in pairs] + [counts[i + 1]] != [0] + [p[1] for p in pairs]:
            problems.append("list %d of the table does not cover the next" % i)
    return problems, len(meshes)


MOST_FROM_BONE = 1.0                              # metres: what is solid moves as its bone does


def solid_parts(f, its_kilos):
    """[(the bone's number, low, high)] of the composite's shapes in the car, and what is wrong with their order"""
    root, problems = f.ptr(f.ptr(0x10) + 0x20), []
    count, groups, children = f.read("H", root + 0x98)[0], f.ptr(0x20), f.ptr(0x28)
    result, group_count = [], f.read("H", 0x34)[0]
    for i in range(count):
        shape, m = f.ptr(f.ptr(root + 0x70) + 8 * i), np.array(f.read("16f", f.ptr(root + 0x78) + 64 * i)).reshape(4, 4)
        high, low = np.array(f.read("3f", shape + 0x20)), np.array(f.read("3f", shape + 0x30))
        corners = np.array([[x, y, z] for x in (low[0], high[0]) for y in (low[1], high[1]) for z in (low[2], high[2])]) @ m[:3, :3] + m[3, :3]
        group, _ = f.read("2H", children + 80 * i + 0x48)
        if group >= group_count or f.ptr(children + 80 * i + 0x30) != shape:
            problems.append("solid part %d is not its group's" % i)
        bone, low, high = f.read("H", groups + 112 * group + 0x10)[0], corners.min(axis=0), corners.max(axis=0)
        place = np.array(f.bones()[bone]["pivot"])
        away = np.linalg.norm(np.maximum(0, np.maximum(low - place, place - high)))
        if away > MOST_FROM_BONE:
            problems.append("%s is solid %.1f m from its bone, which carries it off" % (f.bones()[bone]["name"], away))
        result.append((bone, low, high))
    kilos = sum(f.read("f", children + 80 * i + 0x2C)[0] for i in range(count))
    if abs(kilos - its_kilos) > 0.01 * its_kilos:
        problems.append("it weighs %.0f kg" % kilos)
    return result, problems


def check_model(model, path, original, check):
    f, resource = read_model(path)
    bones = f.bones()
    check((f.text(f.ptr(0xA8)), f.text(f.ptr(f.draw + 0xA8))) == (model, model + ".#ft"), "%s has another's name" % model)
    limits = f.ptr(f.draw + 0x90)                 # the game takes each of these for a pointer or nothing
    check(all(f.read("Q", limits + at)[0] == 0 for at in (0x20, 0x40, 0x50, 0x58)), "%s: other data stands in the head of its limits" % model)
    wrong, count = lists(f)
    check(not wrong, "%s: %s" % (model, "; ".join(wrong)))
    place = {b["name"]: np.array(b["pivot"]) for b in bones}
    for part, want in original.car_places.items():
        check(part in place and np.abs(place[part] - want).max() < CLOSE, "%s: %s is at %s, the original's at %s" % (model, part, place.get(part), want))
    world, rows, used = [], f.ptr(f.skeleton + 0x28), set()
    for b in bones:
        turn = quaternion_matrix(f.read("4f", rows + 80 * b["index"]))
        world.append(turn @ world[b["parent"]] if b["parent"] is not None and b["parent"] >= 0 else turn)
    posed = sum(f.read("I", rows + 80 * i + 0x40)[0] >> POSED_BONE & 1 for i in range(len(bones)))
    check(f.read("H", f.skeleton + 0x76)[0] == posed, "%s: the game keeps room for %d posed bones, and %d are" % (model, f.read("H", f.skeleton + 0x76)[0], posed))
    own = f.ptr(f.skeleton + 0x38)
    for i in range(len(bones)):
        m = f.read("16f", own + 64 * i)
        diagonal = m[0] + m[5] + m[10]
        check(abs(m[7] - 1 - diagonal) < CLOSE and abs(m[11] + diagonal) < CLOSE, "%s: %s has not the two numbers of its turn" % (model, bones[i]["name"]))
    geometries = f.ptr(f.ptr(f.ptr(f.ptr(f.draw + 0x50))) + 8)
    in_one = count // len([level for level in range(4) if f.read("Q", f.draw + 0x50 + 8 * level)[0]])
    still = set()                                 # the meshes that do not turn: a rotor is wider than what is solid
    for i in range(in_one):
        buffer = f.ptr(f.ptr(geometries + 8 * i) + 8)
        start = f.read("Q", buffer + 0x18)[0] - GRAPHICS
        clusters = f.ptr(f.ptr(geometries + 8 * i) + 0x40)
        flags, has_weights = f.read("I", clusters + 0xC)[0] & 0xFF0000FF, bool(f.v[f.ptr(buffer + 0x40) + 0xD0 + WEIGHT_SLOT])
        check(flags == CAR_FLAG | (0 if has_weights else ONE_BONE_FLAG), "%s: mesh %d does not say that its corners have one bone each" % (model, i))
        head = struct.unpack_from("<I", f.p, f.read("Q", f.ptr(clusters) + 0x18)[0] - GRAPHICS)[0]
        check(head >> 30 == 3, "%s: the draw data of mesh %d is not a car's" % (model, i))
        check((head >> 17 & 1) + 1 == f.v[f.ptr(buffer + 0x40) + 0xD0 + BONE_SLOT], "%s: mesh %d says another size of its bone numbers than they have" % (model, i))
        bone, = struct.unpack_from("<H", f.p, start + f.read("I", f.ptr(buffer + 0x40) + 4 * BONE_SLOT)[0])
        used.add(bone)
        if not any(word in bones[bone]["name"] for word in ("rotor", "slow_", "prop")):
            still.add(i)
        check(struct.unpack_from("<f", f.p, start + RANGE_AT)[0] == RANGE, "%s: mesh %d has no range for its second places, and would be drawn at half its size" % (model, i))
    number = {b["name"]: b["index"] for b in bones}
    for name, (hub, way) in original.turns_with.items():
        at = number[name]
        while bones[at]["name"] != hub and bones[at]["parent"] is not None and bones[at]["parent"] >= 0:
            from_hub = np.subtract(bones[at]["pivot"], place[hub])
            beside = from_hub - np.array(way) * max(from_hub @ np.array(way), 0)
            check(np.abs(beside).max() < ONE_POINT, "%s: %s hangs on %s, which is %s beside its hub, so it would swing round it" % (model, name, bones[at]["name"], beside.round(3)))
            at = bones[at]["parent"]
        check(bones[at]["name"] == hub, "%s: %s does not hang on %s" % (model, name, hub))
    for b in bones:
        if b["name"] in ["%s_%s" % (part, w) for part in ("wheel", "hub", "brakedisc") for w in WHEELS]:
            check(np.abs(world[b["index"]] - np.eye(3)).max() < STRAIGHT, "%s: %s does not stand straight, so it would spin round another axis" % (model, b["name"]))
        if b["name"] in original.turning_parts:
            check(b["index"] in used, "%s: nothing is seen on %s" % (model, b["name"]))
        if b["name"] in ["wheel_" + w for w in WHEELS]:
            above = b
            while above["parent"] is not None and above["parent"] >= 0:
                above = bones[above["parent"]]
                check(above["name"] == "chassis" or b["name"][-2:] in above["name"].split("_"), "%s: %s hangs on %s" % (model, b["name"], above["name"]))
    for side, seat in (("lf", "seat_dside_f"), ("rf", "seat_pside_f")):
        if "seat_back_" + side not in place:
            continue
        back = place["seat_back_" + side] - place[seat]
        check(-SEAT_DEPTH < back[1] < 0 and abs(back[0]) < CLOSE_SEAT, "%s: the back of %s is %s from it" % (model, seat, back.round(2)))
    inverse = f.matrices(f.ptr(f.skeleton + 0x30), len(bones))
    off = max(np.abs((np.append(b["pivot"], 1) @ np.hstack([inverse[b["index"]][:, :3], [[0], [0], [0], [1]]]))[:3]).max() for b in bones)
    check(off < CLOSE, "%s: a bone and its inverse differ by %.3f m" % (model, off))
    parts, wrong = solid_parts(f, original.kilos)
    check(not wrong, "%s: %s" % (model, "; ".join(wrong)))
    not_seen = ("rotor", "slow_") if "wheel_lf" in original.turning_parts else ("rotor", "slow_", "wheel")
    body = [p for p in parts if not any(word in bones[p[0]]["name"].lower() for word in not_seen)]
    low, high = np.min([p[1] for p in body], axis=0), np.max([p[2] for p in body], axis=0)
    corners = np.concatenate([m[3].positions[:, :3] for i, m in enumerate(rpf9_model.drawable_meshes(resource, f.draw)) if i % in_one in still])
    seen = corners.min(axis=0), corners.max(axis=0)
    check(max(np.abs(low - seen[0]).max(), np.abs(high - seen[1]).max()) < SOLID_PAST, "%s: solid %s to %s, seen %s to %s" % (model, low.round(2), high.round(2), *(s.round(2) for s in seen)))
    check(np.abs((seen[1] - seen[0])[:2] - (original.body_box[1] - original.body_box[0])[:2]).max() < CLOSE, "%s is not as large as the original" % model)
    names = {bones[number]["name"] for number, _, _ in parts}
    check(original.solid_parts <= names, "%s: solid are only %s" % (model, sorted(names)))
    print("%s: %.2f x %.2f x %.2f m, %d meshes, %d solid parts, %d bones" % (model, *(seen[1] - seen[0]), count, len(parts), len(bones)))


def records_of(path):
    with open(path, "rb") as f:
        data = f.read()
    return ParsedResource(data, {}, len(data)).root()[LIST]


def check_records(name, folder, check):
    records = records_of(os.path.join(folder, name + ".records"))
    check([r["_type"] for r in records] == KINDS, "its records are %s" % [r["_type"] for r in records])
    join, car, kit, look, preset, part, shows = records[1:]
    whole = lambda text: hex(int.from_bytes(name_hash(text), "little"))
    short = lambda text: hex(joaat(text))
    check(join["0xb7d899b8"]["0x2cb469c7"] == [whole(name + t) for t in ("_hi", "_mid", "")], "its models are joined in another order")
    check(all(r["0xe6e17f14"] == whole(name) for r in records[:2]) and shows["0x8605bf0e"] == whole(name) and kit["0x9629979a"] == whole(name), "a record is of another car")
    check(car["0xb939623"] == name, "the car has another's name")
    handling = short(VEHICLES[name].handling)     # one that the game has: without it the game crashes at the spawn
    check([car[made_by.DRIVES_AS], look[made_by.OF_THE_LOOK], preset[made_by.OF_THE_LOOK]] == [handling] * 3, "the car, its look and its parts do not name the handling")
    elsewhere = sorted(key for key, value in car.items() if value == handling)
    check(elsewhere == [made_by.DRIVES_AS], "%s is in %s, and may be in how it drives alone" % (VEHICLES[name].handling, elsewhere))
    check(look["0x7204a391"] == preset["0x954dee30"] == kit["0xe6e17f14"], "look, choice and kit do not find each other")
    check(part["0xe6e17f14"] in kit["0x381baf1b"] and part["0xe6e17f14"] in look["0xe89b8540"] and part["0x7e5d1612"] == [shows["0xe6e17f14"]], "its body is not shown")
    paths = made_by.extra_files(name)
    check(car[made_by.FILES] == [short(path) for path in paths.values()], "the car names other files than its own")
    for what, kind in (("surfaces", SURFACES), ("volume", VOLUME)):
        only, = records_of(os.path.join(folder, "%s.%s" % (name, what)))
        check((only["_type"], only["0xe6e17f14"]) == (kind, whole(name)), "%s.%s is not the car's" % (name, what))
    return only


def main(name, dump, wft, folder):
    original, problems, checked = VEHICLES[name].open(dump, wft), [], 0

    def check(is_right, text):
        nonlocal checked
        checked += 1
        if not is_right:
            problems.append(text)

    for tier in TIERS:
        check_model(name + tier, os.path.join(folder, name + tier + ".zft"), original, check)
    volume = check_records(name, folder, check)
    step = volume["0x4f46aed2"][0]["0x4720a234"]
    litres = 1000 * step * step * sum(c["0x507ab4a2"] for c in volume["0x5e60b60b"])
    check(original.litres[0] < litres < original.litres[1], "its volume is %.0f litres" % litres)
    print("\n".join(problems[:20]) or "%d checks passed" % checked)
    return bool(problems)


if __name__ == "__main__":
    if len(sys.argv) != 5:
        raise SystemExit(__doc__)
    raise SystemExit(main(*sys.argv[1:]))
