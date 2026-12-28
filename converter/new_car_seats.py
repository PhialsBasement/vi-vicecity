"""Our vehicles' own rules of who sits where and by which door, added to the game's file of such rules; the game's own rules stay as they are.

A rule: its seats, each with what a person does on it, the seat one can slide over to, and the seat close behind; then its doors, each with how one gets in there, and the seat it leads to.
A short car's front seats have the rear ones close behind. The limousine's rear cabin is 2.5 m behind, so nothing is behind its front seats, and one gets in there by the rear doors only.
A radio-controlled toy has one seat and no door, as the game's own small drones: who flies it is put there, hidden, and cannot climb out.
The ways to sit and to get in are the game's. usage: from build_car_pack.py
"""
import struct
from dataclasses import dataclass

import psolib_path  # noqa: F401  puts OpenVI's psolib on the path
from pso_write import _psin_parts, _rebuild_psin, fix_checksum
from rpf9_rename import joaat

RULES_ARCHIVE, RULES_FILE = "packs/packs/base/data/transport/transport_metadata", bytes.fromhex("72f25cf18d1722c1")
RULE, SEAT, SLIDE, DOOR, LEADS, POINTERS, ROOT = 0xC28DCB23, 0xC102030E, 0xB57DABB2, 0x39FF8F5E, 0x102DB114, 0x07, 0x70A06C31      # kinds of the file's tables
RULE_SIZE, NUMBER_AT, SEATS_AT, DOORS_AT, ROOT_LIST, OFFSET_BITS = 160, 8, 16, 32, 40, 20
FRONT_LEFT, FRONT_RIGHT, REAR_LEFT, REAR_RIGHT = (joaat("seat_standard_" + s) for s in ("front_left", "front_right", "rear_left", "rear_right"))
NONE = 0


@dataclass
class Rule:
    settings: int                                 # the game's rule whose settings for the whole vehicle (camera, voices) ours has too
    seats: tuple                                  # (seat, what one does there, (how one slides over, to which seat, for whom) or none, the seat close behind)
    doors: tuple = ()                             # (door, how one gets in there, how one sits down, on which seat)


RULES = {
    "vc_limousine/seats": Rule(0x5633CF1B, ((FRONT_LEFT, 0x68A96FBE, (0xEFF6677B, FRONT_RIGHT, 2), NONE), (FRONT_RIGHT, 0x5DE8A1CB, (0x02485070, FRONT_LEFT, 16), NONE),
                                            (REAR_LEFT, 0x19452631, (0xB1D3CC38, REAR_RIGHT, 2), NONE), (REAR_RIGHT, 0x6112B147, (0x17391709, REAR_LEFT, 0), NONE)),
                               ((0x39B2B2A5, 0x5E1630FD, 0x37C585C3, FRONT_LEFT), (joaat("entry_point_standard_front_right"), 0x5A030457, 0x944D5467, FRONT_RIGHT),
                                (joaat("entry_point_standard_rear_left"), 0xB6EF2740, 0xB1D3CC38, REAR_LEFT), (joaat("entry_point_standard_rear_right"), 0x051AA643, 0x17391709, REAR_RIGHT))),
    "vc_rc_heli/seats": Rule(0x5A8044D7, ((FRONT_LEFT, 0x4C305221, None, NONE),)),
    "vc_rc_plane/seats": Rule(0x55E64488, ((FRONT_LEFT, 0xF02981A3, None, NONE),)),
}


class Tables:
    """The file's tables, to whose ends things are added: nothing that is there moves"""

    def __init__(self, data, parts):
        self.offset, self.size, self.table, blocks = parts(data)
        self.data, self.content = data, [bytearray(data[b["pos"]:b["pos"] + b["size"]]) for b in blocks]

    def number(self, kind):
        return next(i for i, row in enumerate(self.table) if row[0] == kind)

    def add(self, kind, content):
        """Returns the reference to it"""
        i = self.number(kind)
        at = len(self.content[i])
        self.content[i] += content
        self.table[i][1] = len(self.content[i])
        return i + 1 | at << OFFSET_BITS

    def short_list(self, kind, items):
        if not items:
            return bytes(16)
        return struct.pack("<Q2HI", self.add(kind, b"".join(items)), len(items), len(items), 0)

    def add_rule(self, name, rule, numbers):
        """Returns the reference to the finished rule"""
        known = self.content[self.number(RULE)]
        out = bytearray(known[numbers.index(rule.settings) * RULE_SIZE:][:RULE_SIZE])
        seats = [struct.pack("<2I", seat, does) + self.short_list(SLIDE, [struct.pack("<3I", *slide)] if slide else []) + struct.pack("<2I", behind, 0) for seat, does, slide, behind in rule.seats]
        doors = [struct.pack("<2I", door, enters) + self.short_list(LEADS, [struct.pack("<2I", sits, seat)]) for door, enters, sits, seat in rule.doors]
        struct.pack_into("<I", out, NUMBER_AT, joaat(name))
        out[SEATS_AT:SEATS_AT + 16], out[DOORS_AT:DOORS_AT + 16] = self.short_list(SEAT, seats), self.short_list(DOOR, doors)
        return self.add(RULE, out)


def with_rules(data):
    """The game's file with ours after its own rules"""
    tables = Tables(data, _psin_parts)
    rules = tables.content[tables.number(RULE)]
    numbers = [struct.unpack_from("<I", rules, at + NUMBER_AT)[0] for at in range(0, len(rules), RULE_SIZE)]
    if any(joaat(name) in numbers for name in RULES):
        raise ValueError("the file has rules of ours already")
    ours = b"".join(struct.pack("<Q", tables.add_rule(name, rule, numbers)) for name, rule in RULES.items())
    root = tables.content[tables.number(ROOT)]
    count, _, reference = struct.unpack_from("<2IQ", root, ROOT_LIST)
    old = tables.content[tables.number(POINTERS)][reference >> OFFSET_BITS:][:8 * count]
    struct.pack_into("<2IQ", root, ROOT_LIST, count + len(RULES), count + len(RULES), tables.add(POINTERS, bytes(old) + ours))
    return fix_checksum(_rebuild_psin(tables.data, tables.offset, tables.size, tables.table, tables.content))


if __name__ == "__main__":
    raise SystemExit(__doc__)
