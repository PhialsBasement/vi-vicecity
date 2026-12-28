"""Our vehicles' own handlings, written from nothing into a file of their own, which the game adds to its list. They name no other handling to take anything from, and the game's file is not changed.

What all of the game's vehicles of a kind have alike is in `laws`, by handling_laws.py; how heavy ours is, how hard to turn, and where its weight, its rotors or its propeller are, is its own.
usage: from build_car_pack.py
"""
import json
import math
import struct

import psolib_path  # noqa: F401  puts OpenVI's psolib on the path
import pso6
from pso_decode import Pso
from pso_write import _psin_parts, _rebuild_psin, fix_checksum
from record_file import MAP, OFFSET_BITS, RECORD, UNNAMED, Layouts, RecordFile
from rpf9_rename import joaat

FILE = "vehiclehandling.zmt"                      # the ending that the game looks for
STOCK = "vehiclehandling.bin"                     # the game's own, of which ours has the description of the kinds of records
# Not "Persistent", as the game's own is not: files with that flag are not read again when a session starts anew
CHANGESET_ITEM = "    <Item>\n      <filename>$(root)/levels/{name}</filename>\n      <fileType>HANDLING_FILE</fileType>\n    </Item>\n"

ROOT, HANDLING, BASE, BODY = "0xc182020b", "0x90779a14", "0x76c01d33", "0xb4e0f8b0"
LIST, NUMBER, PARENT, PARTS = "0xd7d2768d", "0x93db5464", "0x49a01a86", "0x41c8dec7"
MASS, WEIGHT_AT, INERTIA_SCALE = "0x23762435", "0x9044a6a6", "0x95d1533a"      # of BODY
PLANE_MASS, PLANE_INERTIA, PUSH, PUSHERS, PUSHER_AT = "0xc1377a3e", "0xfa6e5733", "0xd5bf1d9f", "0xb848d996", "0x6d629b08"      # of BASE
ROTOR_SHAPES, RADIUS, WIDTH, SPEEDS_IN, SPEEDS, DRAG = "0xade616b7", "0xd16c351e", "0xe56678b5", "0x38598d33", "0xdb82143a", "0x864aaadd"
DRIVES, DRIVE_TWIST = "0x464ac47f", "0x56eda2e2"      # of SPEEDS_IN, for each rotor: this times the tail rotor's push at full pedal turns the body against the main rotor; 20 in the game's helicopters
FINS, FIN, FIN_SIZES, FIN_AT = "0xe084f3b9", "0x3bbc1c4a", ("0xd336be5b", "0xcd9d39f9", "0x5bbe20d9", "0xac4d9076", "0x1ecfdf05", "0x37053f9e"), "0x1cdbc6d3"      # of BASE: wings and tail; their sizes in metres
WHEELS, LEGS, LEG_LIMITS = "0xc746f5ed", "0xa7494918", ("0xf1ca7f6c", "0x4e8cb375")      # how far a leg goes up and down, in metres
FLYING_SPEEDS, SPEED_FIELDS = "0x1e4d355c", ("0x2de0326", "0xbac3f69a")      # metres a second, of planes: 23 to 40 and 29 to 55
TILT_ANGLES, DAMPINGS = ("0x30254cdb", "0xbfa17a1a"), ("0x5a80b404", "0xb32ce7ce")      # of a rotor; of BODY: along with speed, and with turning
BLADE, ANGLES = "0xf30b4b59", ("0x5138f133", "0xd77d76d", "0x574aa1c")      # of a rotor: degrees with no key held, and how many more up and down
ROOT_AT, TABLES_AT = 24, 68                       # in the section LRSC: which table the file starts with, and how many it has. The game finds everything by these two alone
SECTION_HEAD, ROW, NUMBER_IN_ROW = 8, 16, 8       # bytes: of the section with the tables, and of each table's row in it; where a handling has its number


def four(values):
    """Three numbers as the file has them, with the first again"""
    return [*map(float, values), float(values[0])]


def handling_of(vehicle, laws):
    parts = json.loads(json.dumps(laws))
    by_kind = {part["_type"]: part for part in parts}
    own, body, base = vehicle.kind, by_kind[BODY], by_kind[BASE]
    body.update({MASS: own.flying_mass, WEIGHT_AT: four(own.weight_middle), INERTIA_SCALE: four([own.TURNS_AS] * 3)})
    if base[PLANE_MASS]:                          # only planes have it here too
        body[INERTIA_SCALE] = four((1, 1, 1))     # theirs is a number of its own
        base.update({PLANE_MASS: own.flying_mass, PLANE_INERTIA: four([own.TURNS_AS * own.flying_mass * radius ** 2 for radius in own.radii])})
    for pusher, place in zip(base[PUSH][PUSHERS], own.PUSHES_AT, strict=True):
        pusher[PUSHER_AT] = four(place)
    if own.TWIST is not None:
        for drive in by_kind[SPEEDS_IN][DRIVES]:
            drive[DRIVE_TWIST] = own.TWIST
    if own.DRAG:
        body[DRAG] = own.DRAG
    if own.SLOWS:
        body.update({field: four(share) for field, share in zip(DAMPINGS, own.SLOWS)})
    if own.TILTS:
        base[PUSH][ROTOR_SHAPES][0].update(zip(TILT_ANGLES, own.TILTS))
    if own.BLADE_ANGLES:
        base[PUSH][ROTOR_SHAPES][0][BLADE].update(zip(ANGLES, own.BLADE_ANGLES))
    if own.ROTORS:
        for shape, (radius, width, _) in zip(base[PUSH][ROTOR_SHAPES], own.ROTORS, strict=True):
            shape.update({RADIUS: radius, WIDTH: width})
        by_kind[SPEEDS_IN][SPEEDS] = [speed for *_, speed in own.ROTORS]
    for fin in base[FINS]:
        for size in FIN_SIZES:
            fin[FIN][size] *= own.FIN_SCALE
        fin[FIN][FIN_AT] = [at * own.FIN_PLACES for at in fin[FIN][FIN_AT]]
    for leg in by_kind[WHEELS][LEGS]:
        for limit in LEG_LIMITS:
            leg[limit] *= own.FIN_PLACES
    if FLYING_SPEEDS in by_kind:                  # speeds go with the root of the size
        for field in SPEED_FIELDS:
            by_kind[FLYING_SPEEDS][field] *= math.sqrt(own.FIN_PLACES)
    return {"_type": HANDLING, NUMBER: hex(joaat(vehicle.handling)), PARENT: "0x0", PARTS: parts}


def maps_in(pso, kind, start=0):
    """(kind, field, where) of each map in a record of that kind, and in the records inside it"""
    for name, at, code, _, inner in (struct.unpack("<IIHHI", field) for field in pso.structs[kind]["members"]):
        if name == UNNAMED:
            continue
        if code & 0xFF == MAP:
            yield kind, name, start + at
        elif code & 0xFF == RECORD:
            yield from maps_in(pso, inner, start + at)


def maps_of(pso):
    """{(a record's kind, a field of it that is a map): (the kind of its groups, of its records)}, seen where they lead to"""
    result = {}
    for block in pso.blocks:
        if block["type"] not in pso.structs:
            continue
        for kind, name, at in maps_in(pso, block["type"]):
            for row in range(block["pos"], block["pos"] + block["size"], pso.structs[block["type"]]["size"]):
                groups, _, place = struct.unpack_from("<2IQ", pso.data, row + at)
                if groups:
                    group = pso.blocks[(place & (1 << OFFSET_BITS) - 1) - 1]["type"]
                    result[kind, name] = group, pso.slot_layout(group)[3]
                    break
    return result


def layouts_of(pso):
    forms = {hex(kind): (bytes(24).hex() + struct.pack("<2I", s["size"], 0).hex(), b"".join(s["members"]).hex()) for kind, s in pso.structs.items()}
    enums = {hex(kind): ("", b"".join(struct.pack("<QII", value, number & 0xFFFFFFFF, 0) for number, value in values.items()).hex()) for kind, values in pso.enums.items()}
    return Layouts(forms, enums, maps_of(pso))


def handling_file(stock, vehicles):
    """`vehicles`: [(one of new_vehicles.VEHICLES, its laws)]"""
    file = RecordFile(layouts_of(Pso(stock)))
    tree = {"_type": ROOT, LIST: [handling_of(vehicle, laws) for vehicle, laws in vehicles]}
    root = file.table(int(ROOT, 16), file.record(tree, int(ROOT, 16)))
    offset, size, _, _ = _psin_parts(stock)
    data = bytearray(_rebuild_psin(stock, offset, size, [(kind, len(content)) for kind, content in file.tables.items()], [bytes(c) for c in file.tables.values()]))
    header = pso6.sections(data)["LRSC"][0]
    struct.pack_into("<Q", data, header + ROOT_AT, root), struct.pack_into("<H", data, header + TABLES_AT, len(file.tables))
    return fix_checksum(bytes(data))


def as_the_game_reads(data):
    """[the numbers of the handlings] in a file, found by what its header says alone"""
    header = pso6.sections(data)["LRSC"][0]
    start, (tables,) = struct.unpack_from("<Q", data, header + ROOT_AT)[0], struct.unpack_from("<H", data, header + TABLES_AT)
    rows = [struct.unpack_from("<2I", data, SECTION_HEAD + ROW * i) for i in range(tables)]
    places, at = [], whole(SECTION_HEAD + ROW * tables)
    for _, size in rows:
        places.append(at)
        at += whole(size)
    if at != pso6.sections(data)["PSIN"][1] or not 0 < start <= tables or rows[start - 1][0] != int(ROOT, 16):
        return []
    follow = lambda place: places[(place & (1 << OFFSET_BITS) - 1) - 1] + (place >> OFFSET_BITS)
    pointers, count = struct.unpack_from("<QH", data, places[start - 1])
    return [hex(struct.unpack_from("<I", data, follow(pointer) + NUMBER_IN_ROW)[0]) for pointer in struct.unpack_from("<%dQ" % count, data, follow(pointers))]


def whole(size):
    return size + -size % ROW


if __name__ == "__main__":
    raise SystemExit(__doc__)
