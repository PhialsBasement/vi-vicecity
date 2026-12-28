"""Writes what GTA VI knows of a car beside its models, from nothing: three files of records, by record_file.py.

  NAME.records: the two that join its three models, the car, its kit, its look, the choice of its parts, its body as a part, and what that part shows.
  NAME.surfaces: the table of 256 materials by which its corners' colours choose. NAME.volume: columns through its body and areas of its outside, for water and air.
The car's record names the other two files by their numbers (FILES): a car whose files have records of another name is shown as a crude dummy.
What all cars of its kind have alike is in `records`, the value that most of them have; places and sizes are the original's.
usage: new_car_records.py NAME MODEL.ivmd MODEL.wft RECORDS.json OUT
"""
import json
import math
import os
import struct
import sys

import numpy as np

from new_vehicles import VEHICLES
from record_file import Layouts, write_records
from rpf9_namehash import name_hash
from rpf9_rename import joaat

NUMBER, FILES, NAME, DRIVES_AS, SOUNDS_AS, LABEL = "0xe6e17f14", "0x42a27f04", "0xb939623", "0xec41bd9c", "0x120e5836", "0xc07308ca"
OF_THE_LOOK, OTHER_HANDLINGS = "0xfb1f80ff", "0x907e59cd"      # the look and the choice of parts name the same handling as the car. One that is not in data/vehiclehandling crashes the game at the spawn
OF_ONE_CAR = ("0x6d78782f", "0x27b00dc1", "0x8d58c0ad", "0x22220dd5", "0x6b235849")      # texts and pictures of the one car that has them; other cars have none
KIT_OF_LOOK, KIT_OF_PRESET, KIT_PARTS, KIT_CHANGES = "0x7204a391", "0x954dee30", "0x381baf1b", "0x9e3c15c1"
LOOK_PARTS, PRESET_GROUPS, PART_GROUP, PART_SHOWS, PART_FEATURES = "0xe89b8540", "0x59a59c3e", "0x37a6f9ef", "0x7e5d1612", "0x61e1e572"
GROUP_KIND, CHOICE_KIND, WHEEL_KIND = "0x3aace08d", "0x6442e507", "0xfa7cf588"
LOOK_COLOUR, OPAQUE_BLACK = "0x5bdc13e3", -0x1000000
OWN_NUMBER, WHEELS_NUMBER, TABLES, TABLE_NUMBERS = "0x5749bd29", "0x93026efb", ("0x78476477", "0x9ac2b332"), ("0xe6e17f14", "0x5625e5d2")      # numbers that each car has of its own
SITTING = "0x2f19c989"                            # the rule of who sits where, in new_car_seats.py
RIM_IN_CAR, RIM_IN_CAR_REAR = "0x933301be", "0x76706238"
CHOICES, CHOICE_PART, CHOICE_SHARE = "0xa12ff3a2", "0x8e6612bf", "0xdc732774"
WHEELS, WHEEL_BONE, BOX, BOX_LOW, BOX_HIGH, LAMP_PLACES, LAMPS = "0xec2ac8cc", "0xce197274", "0x9c727d67", "0xfe30e6f3", "0x606068c4", "0xd54faeac", "0x25491bf3"
WIDTH, RADIUS, WIDTH_AGAIN, RIM, THICKNESS, BRAKE = "0x8cfe49ff", "0xf19cf45e", "0x90cfec85", "0x639f5e8f", "0x927fe2cb", "0xd6dd74db"
LEAST_RIM = 0.05                                  # metres: what the game's helicopters without wheels have
RIM_SHARE, THICKNESS_SHARE, BRAKE_SHARE = 0.7, 0.09, 0.45      # of a wheel's radius, as in all the game's cars
ACROSS, LEAST_COLUMN, AREA_CELL, FILLED_IN_STEPS = 12, 0.02, 0.0875, 32      # the cell in parts of the length, so that it has no more areas than the game's cars, about 700
TURNING = ("wheel", "rotor", "slow_", "prop")              # in the names of bones whose parts are not of the body
MODEL_ORDER = ("_hi", "_mid", "")


def number(text):
    return hex(joaat(text.lower()))


def number64(text):
    return hex(int.from_bytes(name_hash(text), "little"))


def named(tree, name):
    """The record with the car's own numbers where it says OWN"""
    text = json.dumps(tree)
    for word, value in (*(("OWN64" + tier, number64(name + tier)) for tier in MODEL_ORDER), ("OWN", number(name))):
        text = text.replace('"%s"' % word, '"%s"' % value)
    return json.loads(text)


def info_records(name, original, laws):
    """[records] of NAME.records"""
    vehicle = VEHICLES[name]
    handling = number(vehicle.handling)
    kit, look, preset, part, shows = (number("%s_%s" % (name, what)) for what in ("kit", "look", "preset", "body", "shows"))
    car = {**laws["car"], NAME: name, LABEL: "", DRIVES_AS: handling, OTHER_HANDLINGS: [], SOUNDS_AS: number(name), FILES: [number(path) for path in extra_files(name).values()], **{key: "0x0" for key in OF_ONE_CAR}}
    car.update({SITTING: number(vehicle.sitting), OWN_NUMBER: number64(name + "/number"), RIM_IN_CAR: max(RIM_SHARE * original.wheel_radius, LEAST_RIM), RIM_IN_CAR_REAR: max(RIM_SHARE * original.wheel_radius, LEAST_RIM)})
    group = {"_type": GROUP_KIND, PART_GROUP: laws["part"][PART_GROUP], CHOICES: [{"_type": CHOICE_KIND, CHOICE_PART: part, CHOICE_SHARE: 100.0}]}
    low, high = original.body_box
    wheels = [{"_type": WHEEL_KIND, WHEEL_BONE: number("wheel_" + wheel), WIDTH: width, WIDTH_AGAIN: width, RADIUS: radius, RIM: RIM_SHARE * radius, THICKNESS: THICKNESS_SHARE * radius, BRAKE: BRAKE_SHARE * radius}
              for wheel, (radius, width) in original.wheels().items()]
    records = [{**laws["wheels"], WHEELS_NUMBER: number(name + "/wheels"), WHEELS: wheels},
               {**laws["join"], BOX: {**laws["join"][BOX], BOX_LOW: [*map(float, low), 0.0], BOX_HIGH: [*map(float, high), 0.0]}, LAMP_PLACES: [], LAMPS: {}},
               car,
               {**laws["kit"], NUMBER: kit, "0x73b59518": "0x0", KIT_PARTS: [part], KIT_CHANGES: []},
               {**laws["look"], NUMBER: look, KIT_OF_LOOK: kit, LOOK_COLOUR: OPAQUE_BLACK, OF_THE_LOOK: handling, LOOK_PARTS: [part, *laws["shared_parts"]], "0x395485c9": "0x0"},
               {**laws["preset"], NUMBER: preset, KIT_OF_PRESET: kit, OF_THE_LOOK: handling, PRESET_GROUPS: [group], "0x3ae1cb0": []},
               {**laws["part"], NUMBER: part, PART_SHOWS: [shows], PART_FEATURES: laws["features"]},
               {**laws["visual"], NUMBER: shows}]
    return [named(record, name) for record in records]


def surfaces_record(name, laws):
    """The table of materials that all cars have in common, under numbers of the car's own"""
    record = dict(laws["surfaces"])
    for table in TABLES:
        content = record[table][0]
        record[table] = [{**content, **{key: number("%s/%s/%s" % (name, table, key)) for key in TABLE_NUMBERS if key in content}}]
    return named(record, name)


def heights(triangles, x, y):
    """Where an upright line at x, y goes through the triangles"""
    a, b, c = triangles[:, 0], triangles[:, 1], triangles[:, 2]
    area = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (b[:, 1] - a[:, 1])
    with np.errstate(divide="ignore", invalid="ignore"):
        u = ((x - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (y - a[:, 1])) / area
        v = ((b[:, 0] - a[:, 0]) * (y - a[:, 1]) - (x - a[:, 0]) * (b[:, 1] - a[:, 1])) / area
    hit = (area != 0) & (u >= 0) & (v >= 0) & (u + v <= 1)
    return (a[:, 2] + u * (b[:, 2] - a[:, 2]) + v * (c[:, 2] - a[:, 2]))[hit]


def volume_record(name, original, like):
    """Columns of one width through the body, each with its lowest point and its height, and the outside's areas in cells, with the way each faces"""
    triangles = np.concatenate([v["place"][t] for _, bone, v, t in original.drawn() if not any(word in bone for word in TURNING)]).astype(float)
    middle = np.array(original.air_middle)
    triangles, low, high = (middle + (points - middle) * original.air_scale for points in (triangles, *original.body_box))
    step = float(high[0] - low[0]) / ACROSS
    first, along = low + [step / 2, step / 2, 0], int((high[1] - low[1]) / step)
    columns, filled = [], []
    for j in range(along):
        for i in range(ACROSS):
            x, y = first[0] + i * step, first[1] + j * step
            z = heights(triangles, x, y)
            inside = len(z) > 1 and z.max() - z.min() > LEAST_COLUMN
            filled.append(0.0 if inside else math.nan)
            if inside:
                columns.append({**like["0x5e60b60b"][0], "0xcce9eac8": [x, y, float(z.min())], "0x507ab4a2": float(z.max() - z.min())})
    filled += [math.nan] * (-len(filled) % FILLED_IN_STEPS)
    head = {**like["0x4f46aed2"][0], "0x4720a234": step, "0x9cf8e4c0": [float(v) for v in first]}
    return {**like, NUMBER: number64(name), "0x4f46aed2": [head], "0x5e60b60b": columns, "0x3fbb4bf0": filled, "0xf05a9772": outside(triangles, like["0xf05a9772"][0], AREA_CELL * float(high[1] - low[1]))}


def outside(triangles, like, size):
    """One record for each cell and each of six ways that the surface in it faces: its middle and the root of its area, its way and the cell's size"""
    cross = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
    double = np.linalg.norm(cross, axis=1)
    seen = double > 0
    cross, double, middle = cross[seen], double[seen], triangles[seen].mean(axis=1)
    way = cross / double[:, None]
    axis = np.abs(way).argmax(axis=1)
    side = np.take_along_axis(way, axis[:, None], axis=1)[:, 0] > 0
    keys = np.column_stack([np.floor(middle / size).astype(int), axis, side])
    _, group = np.unique(keys, axis=0, return_inverse=True)
    result = []
    for g in range(group.max() + 1):
        rows = group == g
        area = double[rows].sum() / 2
        facing = cross[rows].sum(axis=0)
        place = (middle[rows] * double[rows, None]).sum(axis=0) / double[rows].sum()
        result.append({**like, "0xd4fe03f8": [*map(float, place), math.sqrt(area)], "0xd5239b19": [*map(float, facing / np.linalg.norm(facing)), size]})
    return result


def extra_files(name):
    """The names of the car's two other files, which are ours to choose"""
    return {what: "%s/%s" % (name, what) for what in ("surfaces", "volume")}


def main(name, dump, wft, laws, out):
    with open(laws, encoding="utf-8") as f:
        laws = json.load(f)
    layouts, original = Layouts(laws["forms"], laws["enums"]), VEHICLES[name].open(dump, wft)
    files = {"records": info_records(name, original, laws), "surfaces": [surfaces_record(name, laws)], "volume": [volume_record(name, original, laws["volume_like"])]}
    for what, records in files.items():
        with open(os.path.join(out, "%s.%s" % (name, what)), "wb") as f:
            f.write(write_records(layouts, records, laws["root"]))
    volume = files["volume"][0]
    print("%s: %d records; %d columns, %d areas, all written anew" % (name, len(files["records"]) + 2, len(volume["0x5e60b60b"]), len(volume["0xf05a9772"])))


if __name__ == "__main__":
    if len(sys.argv) != 6:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
