"""What the handlings of all of GTA VI's helicopters, or of all its small propeller planes, have in common, for own_handling.py: no one vehicle's. Each field has the value that most
of them have, and where they do not agree the middle one.

usage: vehicle_handling_laws.py helicopter|plane HANDLING OUT.json      HANDLING: vehiclehandling.bin, from vehicle_stock.py
"""
import collections
import json
import statistics
import struct
import sys

from psolib_path import Pso

HANDLING, HANDLING_BYTES, NUMBER_AT = 0x90779A14, 72, 8
MAIN_ROTOR, TAIL_ROTOR, PROPELLER = "0xdb988c83", "0xa45e67f8", "0x6d9421e8"
BASE, BODY, PARTS, PARENT, MASS = "0x76c01d33", "0xb4e0f8b0", "0x41c8dec7", "0x49a01a86", "0x23762435"
PUSHERS, PUSHER_ROWS, PUSHER_KIND = "0xd5bf1d9f", "0xb848d996", "0x1882d683"
HEAVIEST_PLANE = 3000.0                           # kilograms
FLOATS = {0x21: 1, 0x14: 1, 0x22: 4, 0x31: 4, 0x32: 3, 0x33: 4, 0x34: 4}      # kinds of fields, and how many numbers each has


class Exact(Pso):
    """OpenVI's reader, but for its rounding to four places: many of these numbers are smaller"""

    def scalar(self, mtype, ref, pos, size):
        if mtype not in FLOATS:
            return super().scalar(mtype, ref, pos, size)
        values = struct.unpack_from("<%df" % FLOATS[mtype], self.data, pos)
        return values[0] if len(values) == 1 else list(values)


def merged(values):
    """One value of several of the same field"""
    text, most = collections.Counter(json.dumps(v) for v in values).most_common(1)[0]
    if 2 * most > len(values):
        return json.loads(text)
    if all(isinstance(v, dict) for v in values):
        kind = collections.Counter(v["_type"] for v in values).most_common(1)[0][0]
        same = [v for v in values if v["_type"] == kind]
        return {key: merged([v[key] for v in same]) for key in same[0]}
    if all(isinstance(v, list) for v in values):
        length = collections.Counter(len(v) for v in values).most_common(1)[0][0]
        return [merged(list(items)) for items in zip(*(v for v in values if len(v) == length))]
    if all(isinstance(v, float) for v in values):
        return statistics.median_low(values)
    return json.loads(text)


class Handlings:
    def __init__(self, data):
        self.file, self.known = Exact(data), {}
        block = next(b for b in self.file.blocks if b["type"] == HANDLING)
        self.places = {struct.unpack_from("<I", data, at + NUMBER_AT)[0]: at for at in range(block["pos"], block["pos"] + block["size"], HANDLING_BYTES)}

    def parts_of(self, number):
        """{kind: part} of a handling, with what it takes from those it names"""
        if number not in self.places:
            return {}
        if number not in self.known:
            tree = self.file.struct_at(HANDLING, self.places[number])
            self.known[number] = {**self.parts_of(int(tree[PARENT], 16)), **{part["_type"]: part for part in tree[PARTS]}}
        return self.known[number]


def pushers(parts):
    return sorted(p[PUSHER_KIND] for p in parts.get(BASE, {}).get(PUSHERS, {}).get(PUSHER_ROWS, []))


def is_helicopter(parts):
    return BODY in parts and pushers(parts) == sorted([MAIN_ROTOR, TAIL_ROTOR])


def is_plane(parts):
    return BODY in parts and pushers(parts) == [PROPELLER] and parts[BODY][MASS] < HEAVIEST_PLANE


KINDS = {"helicopter": is_helicopter, "plane": is_plane}


def main(kind, path, out):
    with open(path, "rb") as f:
        handlings = Handlings(f.read())
    wanted = [parts for parts in map(handlings.parts_of, handlings.places) if KINDS[kind](parts)]
    having = collections.defaultdict(list)
    for parts in wanted:
        for name, part in parts.items():
            having[name].append(part)
    result = [merged(parts) for parts in having.values() if 2 * len(parts) > len(wanted)]
    with open(out, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=1)
    print("%s: %d handlings, %d parts that most have" % (kind, len(wanted), len(result)))


if __name__ == "__main__":
    if len(sys.argv) != 4 or sys.argv[1] not in KINDS:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
