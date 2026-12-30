"""What the records of GTA VI's vehicles have in common, by majority, for new_car_records.py: how each kind of record is laid out, and in each the values that most vehicles have.

OUT/records.json has forms and enums (the layouts), and by their names car, look, kit, preset, part, visual, surfaces, volume_like, wheels, join, features and shared_parts.
usage: vehicle_record_laws.py cars STOCK OUT | vehicle_record_laws.py flyers STOCK CARS OUT NAME...      STOCK: from vehicle_stock.py;
  CARS: the OUT of the cars, whose surfaces, wheels and layouts the others take
"""
import collections
import json
import os
import struct
import sys

import build_vehicle_clone as openvi
import pso6
import rpf9_fs
from majority import Majority, own
from psolib_path import ParsedResource, Pso
from rpf9_namehash import name_hash
from vi_fragment import SYSTEM

LIST, NAMES, NUMBER = "0xb411fa7e", "0x8faf0800", "0xe6e17f14"
CAR, LOOK, KIT, PRESET, PART, VISUAL = "0xe59aa857", "0x51019114", "0x78814510", "0xfc1c7000", "0xcaef606", "0x77f2b89e"
SURFACES, VOLUME, WHEELS, JOIN = "0xf14244fd", "0x9db7742e", "0x6b510a2", "0x35113883"
SITTING, BODY_GROUP, GROUP_OF, MODEL, VEHICLE_OF_KIT = "0x2f19c989", "0xd418625e", "0x37a6f9ef", "0x8605bf0e", "0x9629979a"
FEATURES, DRAWS, CHOSEN, TAGS, KIT_NAMES = "0x61e1e572", "0x7e5d1612", "0xe89b8540", "0x48aea8be", "0xaeb6536d"
KIT_LISTS, NEARLY_ALL = ("0xab8e6e7d", "0x1a93d716", "0xb6bdf2c1"), 0.9
SOUND, SHARED_NAMES = "0x3db8df3e", ("0x55a9e963", "0x9356edb4", "0xb9638a5d", "0x3db8df3e")      # names of what vehicles share: never nothing
FOUR_SEATS = "0x5633cf1b"                         # how people sit in ordinary cars, and as in our limousine
ON_THE_ROAD = (FOUR_SEATS, "0x8b20ea40", "0x2c5c9847", "0xc660c4ad", "0xf55e6dcf", "0x64c1a768")      # and in the others with four wheels
FEW_CARS = 20
VOLUME_COLUMNS, VOLUME_AREAS = "0x5e60b60b", "0xf05a9772"
RESOURCE_MARK = b"0DRP"
FORMS_AT, FORM_BYTES, ENUMS_AT, ENUM_BYTES, MEMBER_BYTES = (40, 72), 32, (48, 74), 24, 16      # where a file has the place and the count of its layouts


def read(folder, name):
    with open(os.path.join(folder, name), "rb") as f:
        return f.read()


def layouts_of(data):
    """({kind of record: (its row, its fields)}, {enum: (its row, its values)}) as hex"""
    found = []
    for (place, count), size, fields_at, count_form, count_at in ((FORMS_AT, FORM_BYTES, 16, "<H", 30), (ENUMS_AT, ENUM_BYTES, 8, "<Q", 16)):
        start, table = struct.unpack_from("<Q", data, place)[0] - SYSTEM, {}
        for i in range(struct.unpack_from("<H", data, count)[0]):
            row = data[start + size * i:start + size * (i + 1)]
            fields = struct.unpack_from("<Q", row, fields_at)[0] - SYSTEM
            table["%x" % struct.unpack_from("<I", row)[0]] = (row.hex(), data[fields:fields + MEMBER_BYTES * struct.unpack_from(count_form, row, count_at)[0]].hex())
        found.append(table)
    return found


def records_of(tree):
    kinds = collections.defaultdict(list)
    for record in tree.get(LIST, []):
        if isinstance(record, dict):
            kinds[record["_type"]].append(record)
    return kinds


class Vehicles:
    """The game's vehicles by their names, and the records that all of them share"""

    def __init__(self, stock):
        self.stock, self.browser = stock, rpf9_fs.Browser()
        self.by_number = {int.from_bytes(name_hash(name), "little"): name for name in Pso(read(stock, "index.bin")).root()[NAMES]}
        data = read(stock, "common.bin")
        self.common = {r.get(NUMBER): r for r in ParsedResource(data, {}, len(data)).root()[LIST] if isinstance(r, dict)}

    def name_of(self, number):
        return self.by_number.get(int(number, 16))

    def files(self):
        """Each file of records, as (its bytes, its tree)"""
        folder = self.browser.resolve(openvi.VEHICLE_METADATA)
        for _, entry in self.browser.children(folder):
            data = folder.archive.read(entry)
            if data[16:20] == RESOURCE_MARK:
                yield data, ParsedResource(data, {}, len(data)).root()

    def file_of(self, name):
        data = openvi.member(self.browser, openvi.VEHICLE_METADATA, name_hash(name + "/vehicleinfo"))[0]
        return data, records_of(ParsedResource(data, {}, len(data)).root())

    def body(self, kinds):
        return next((p for p in kinds[PART] if p[GROUP_OF] == BODY_GROUP), None)

    def rows(self, vehicles):
        """{what: {vehicle: its record}} of `vehicles`: {name: its records by kind}"""
        firsts = {label: {n: kinds[kind][0] for n, kinds in vehicles.items() if kinds[kind]} for label, kind in (("car", CAR), ("look", LOOK), ("kit", KIT), ("preset", PRESET))}
        parts = {n: self.body(kinds) for n, kinds in vehicles.items()}
        shows = {n: next((v for v in kinds[VISUAL] if self.name_of(v[MODEL]) == n), None) for n, kinds in vehicles.items()}
        return {**firsts, "part": {n: p for n, p in parts.items() if p}, "visual": {n: v for n, v in shows.items() if v}}

    def shared(self, vehicles):
        """The features and the parts that all of `vehicles` have, of those that every vehicle may take"""
        in_all = lambda lists: [x for x in dict.fromkeys(lists[0]) if x in self.common and all(x in other for other in lists[1:])]
        chosen = in_all([kinds[LOOK][0][CHOSEN] for kinds in vehicles.values()])
        return {"features": in_all([self.body(kinds)[FEATURES] for kinds in vehicles.values()]), "shared_parts": [x for x in chosen if not self.common[x][DRAWS]]}


def held_by(lists, share):
    """Each item that this share of the lists has, in the order of their numbers"""
    held = collections.Counter(item for items in lists for item in set(items))
    return [item for item, count in sorted(held.items()) if count >= share * len(lists)]


def more_than_half(lists):
    held = collections.Counter(item for items in lists for item in items)
    return [item for item, count in held.items() if count > len(lists) / 2]


def most_used(records, key):
    return collections.Counter(r[key] for r in records if r[key] != "0x0").most_common(1)[0][0]


def joining_records(vehicles):
    """What joins a car's three models: ({what: the record}, the layouts); what differs from car to car in these is ours, in new_car_records.py"""
    data = read(vehicles.stock, "class.bin")
    records, majority = Pso(data).root()[LIST], Majority(FEW_CARS)
    of_cars = lambda kind: [own(r, vehicles.name_of(r[NUMBER])) for r in records if r["_type"] == kind and vehicles.name_of(r[NUMBER])]
    forms = {}
    for form in pso6.parse_structs(data, *pso6.sections(data)["LSCH"])[0]:
        row = struct.pack("<4IQI2H", form["name"], form["sig"], form["flags"], 0, 0, form["size"], 0, form["count"])
        forms["%x" % form["name"]] = (row.hex(), b"".join(form["members"]).hex())
    return {"wheels": majority.record(of_cars(WHEELS)), "join": majority.record(of_cars(JOIN))}, forms


class CarFiles:
    """What all files of records have: the cars, their surfaces, a volume, and the layouts"""

    def __init__(self, vehicles):
        self.forms, self.enums, self.cars, self.surfaces, self.volumes, self.root = {}, {}, {}, {}, [], None
        for data, tree in vehicles.files():
            kinds = records_of(tree)
            if not {CAR, SURFACES, VOLUME} & set(kinds):
                continue
            self.root = self.root or {key: value for key, value in tree.items() if key != LIST}
            forms, enums = layouts_of(data)
            self.forms.update(forms), self.enums.update(enums)
            if CAR in kinds and KIT in kinds:
                self.cars[vehicles.name_of(kinds[KIT][0][VEHICLE_OF_KIT])] = kinds
            self.volumes += kinds[VOLUME]
            self.surfaces.update({vehicles.name_of(r[NUMBER]): r for r in kinds[SURFACES] if vehicles.name_of(r[NUMBER])})

    def volume_like(self):
        """One item of each list, for the fields that are always 0"""
        volume = next(r for r in self.volumes if r[VOLUME_COLUMNS] and r[VOLUME_AREAS])
        return {**volume, **{key: value[:1] for key, value in volume.items() if isinstance(value, list)}}


def write(out, result):
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "records.json"), "w", encoding="utf-8") as f:
        json.dump(result, f)


def cars(stock, out):
    vehicles, majority = Vehicles(stock), Majority(FEW_CARS)
    files = CarFiles(vehicles)
    on_road = {n: kinds for n, kinds in files.cars.items() if kinds[CAR][0][SITTING] in ON_THE_ROAD}
    sedans = {n: kinds for n, kinds in on_road.items() if kinds[CAR][0][SITTING] == FOUR_SEATS}
    result = {"root": files.root, "volume_like": files.volume_like(), "enums": files.enums}
    rows = {**vehicles.rows(on_road), "surfaces": {n: r for n, r in files.surfaces.items() if n in on_road}}
    for label, by_car in rows.items():
        result[label] = majority.record([own(by_car[n], n) for n in sedans if n in by_car], [own(r, n) for n, r in by_car.items()])
    result["car"][SOUND] = most_used([kinds[CAR][0] for kinds in sedans.values()], SOUND)
    for label in ("car", "kit"):
        result[label][TAGS] = more_than_half([r[TAGS] for r in rows[label].values()])
    for key in KIT_LISTS:
        result["kit"][key] = held_by([kinds[KIT][0][key] for kinds in sedans.values()], NEARLY_ALL)
    joining, forms = joining_records(vehicles)
    write(out, {**result, **joining, **vehicles.shared(sedans), "forms": {**files.forms, **forms}})
    print("%d cars on the road, %d of them with four seats like ours" % (len(on_road), len(sedans)))


def flyers(stock, of_cars, out, *names):
    with open(os.path.join(of_cars, "records.json"), encoding="utf-8") as f:
        cars_own = json.load(f)
    vehicles, majority, chosen = Vehicles(stock), Majority(len(names) // 2 + 1), {}
    result = {key: cars_own[key] for key in ("forms", "enums", "root", "volume_like", "surfaces", "wheels", "join")}
    for name in names:
        data, chosen[name] = vehicles.file_of(name)
        for known, found in zip((result["forms"], result["enums"]), layouts_of(data)):
            known.update({key: value for key, value in found.items() if key not in known})
    for label, by_name in vehicles.rows(chosen).items():
        result[label] = majority.record([own(r, n) for n, r in by_name.items()])
    first = lambda kind: [kinds[kind][0] for kinds in chosen.values()]
    for key in KIT_LISTS:
        result["kit"][key] = held_by([r[key] for r in first(KIT)], NEARLY_ALL)
    for key in SHARED_NAMES:
        result["car"][key] = most_used(first(CAR), key)
    result["kit"][KIT_NAMES] = more_than_half([r[KIT_NAMES] for r in first(KIT)])
    for label, kind in (("car", CAR), ("kit", KIT)):
        result[label][TAGS] = more_than_half([r[TAGS] for r in first(kind)])
    write(out, {**result, **vehicles.shared(chosen)})
    print("records of %s" % " ".join(names))


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "cars":
        cars(*sys.argv[2:])
    elif len(sys.argv) > 5 and sys.argv[1] == "flyers":
        flyers(*sys.argv[2:])
    else:
        raise SystemExit(__doc__)
