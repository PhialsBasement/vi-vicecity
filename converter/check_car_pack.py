"""Reads a pack of build_car_pack.py back from its bytes alone, and compares it with what should be in it.

usage: check_car_pack.py STOCK MADE PACK NAME...      PACK: OUT/pack/vicecity_vehicles
"""
import os
import struct
import sys
import zlib

import build_car_pack as built
import new_car_records
import new_car_seats
import own_handling
from new_vehicles import VEHICLES
from psolib_path import ParsedResource, Pso
from rpf9_clone import COMPRESSION, JOAAT_COLUMN, NAME_COLUMN
from rpf9_namehash import name_hash
from rpf9_rename import joaat
from rpf9_toc import Table
from rpf9_write import _value_slot

NO_CIPHER_KIND, CIPHER_AT = 0x7FFF, 0x2E


class Read:
    def __init__(self, path):
        with open(path, "rb") as f:
            self.data = f.read()
        self.table = Table(self.data)
        if struct.unpack_from("<H", self.data, CIPHER_AT)[0] or struct.unpack_from("<H", self.data, 64)[0] != NO_CIPHER_KIND:
            raise SystemExit(path + ": its table says that it is encrypted")
        self.columns = {name: self.table.column_index(name) for name in (NAME_COLUMN, JOAAT_COLUMN, COMPRESSION, built.MODEL_TEXTURES)}
        self.rows = {bytes(self.table.value(r, self.columns[NAME_COLUMN])): r for r in range(self.table.header.rows)}

    def array(self, row, column, form, size):
        start = _value_slot(self.table, row, column)[1]
        offset, count = struct.unpack_from("<IH", self.data, start)
        return struct.unpack_from("<%d%s" % (count, form), self.data, start + offset)

    def content(self, name):
        """(its bytes, size of its system part)"""
        row = self.rows[name]
        place = self.table.location(row)
        stored = self.data[place.offset:place.offset + place.stored_size]
        if len(stored) != place.stored_size:
            raise SystemExit("a file goes past the end of the archive")
        if self.table.value(row, self.columns[COMPRESSION]) is None:
            return stored[:place.decoded_size], None
        out, at = b"", 16
        for word in self.array(row, self.columns[COMPRESSION], "Q", 8):
            decoded, size, pad, method = 16 * (word & 0xFFFFFF), 16 * (word >> 32 & 0xFFFFFF), word >> 58 & 15, word >> 62
            piece = stored[at:at + size - pad]
            piece = zlib.decompress(piece) if method == 3 else piece
            if len(piece) != decoded:
                raise SystemExit("a piece has %d bytes, and should have %d" % (len(piece), decoded))
            out, at = out + piece, at + size
        if len(out) != place.decoded_size:
            raise SystemExit("a file has %d bytes, and its row says %d" % (len(out), place.decoded_size))
        return out, place.system_size

    def in_order(self):
        keys = [self.table.value(r, self.columns[JOAAT_COLUMN]) for r in range(self.table.header.rows)]
        order = [(1, int.from_bytes(k, "little")) if k is not None else (0, int.from_bytes(self.table.value(r, self.columns[NAME_COLUMN]), "little")) for r, k in enumerate(keys)]
        return order == sorted(order)

    def textures(self, name):
        places = {struct.unpack_from("<H", self.data, 64 + 8 * i)[0]: struct.unpack_from("<I", self.data, 64 + 8 * i + 4)[0] for i in range(self.table.header.section1_count)}
        h = self.table.header
        parts = (64 + 8 * h.section1_count + 8 * h.align16 + 7) & (-16 if h.align16 else -8)
        at = parts + places[built.TEXTURE_PART]
        numbers = struct.unpack_from("<%dQ" % struct.unpack_from("<I", self.data, at)[0], self.data, at + 8)
        return [numbers[i] for i in self.array(self.rows[name], self.columns[built.MODEL_TEXTURES], "B", 1)]


def store_textures(path):
    """The numbers of the textures in a texture store: its index is the first piece, stored as it is"""
    data = built.read(*os.path.split(path))
    at = data.index(b"ETPF")
    count, = struct.unpack_from("<I", data, at + 8)
    return set(struct.unpack_from("<%dQ" % count, data, at + 16 + 16 * count))


def is_near(read, wanted):
    """OpenVI's reader rounds to four places"""
    if isinstance(wanted, dict):
        return read.keys() == wanted.keys() and all(is_near(read[key], wanted[key]) for key in wanted)
    if isinstance(wanted, list):
        return len(read) == len(wanted) and all(map(is_near, read, wanted))
    return abs(read - wanted) <= 1e-4 if isinstance(wanted, float) else read == wanted


def handling_checks(stock, pack, names):
    """{what is expected: whether it is so} of our own handlings"""
    stock_data, ours = built.read(stock, own_handling.STOCK), built.read(os.path.join(pack, "levels"), own_handling.FILE)
    game_has = {handling[own_handling.NUMBER] for handling in Pso(stock_data).root()[own_handling.LIST]}
    with open(os.path.join(pack, "changesets", "ccs_%s_textures.meta" % built.PACK), encoding="utf-8") as f:
        items = [item for item in f.read().split("<Item>") if own_handling.FILE in item]
    checks = {"the pack names its handlings once, to be read in each session": len(items) == 1 and "HANDLING_FILE" in items[0] and "Persistent" not in items[0],
              "the game's own file reads right by its header": set(own_handling.as_the_game_reads(stock_data)) == game_has,
              "our file has our handlings by its header": own_handling.as_the_game_reads(ours) == [hex(joaat(vehicle.handling)) for vehicle, _ in built.with_laws(stock, names)]}
    read = {handling[own_handling.NUMBER]: handling for handling in Pso(ours).root()[own_handling.LIST]}
    for vehicle, laws in built.with_laws(stock, names):
        number = hex(joaat(vehicle.handling))
        checks[vehicle.handling + " is not the name of one of the game's"] = number not in game_has
        checks[vehicle.handling + " takes nothing from another handling"] = read[number][own_handling.PARENT] == "0x0"
        checks[vehicle.handling + " is in the file as it was made, with all its parts"] = is_near(read[number], own_handling.handling_of(vehicle, laws))
    for name in names:
        if not VEHICLES[name].handling_laws:
            checks[name + " has a handling of the game's"] = hex(joaat(VEHICLES[name].handling)) in game_has
    return checks


def main(stock, made, pack, *names):
    models, metadata = (Read(os.path.join(pack, "levels", "%s_%s.rpf" % (built.PACK, kind))) for kind in ("models", "metadata"))
    stored = store_textures(os.path.join(pack, "ttdb", built.PACK + ".ttpf"))
    checks = {"models in the game's order": models.in_order(), "records in the game's order": metadata.in_order(), "no more files than ours": len(models.rows) == 3 * len(names) and len(metadata.rows) == 3 * len(names) + 1}
    index = Pso(metadata.content(built.openvi.INDEX_NAME)[0]).root()
    stock_index = Pso(built.read(stock, "index.bin")).root()
    for name in names:
        with open(os.path.join(made, name + ".tsv"), encoding="utf-8") as f:
            own = {int(line.split("\t")[0], 16) for line in f}
        for tier in built.TIERS:
            data = built.read(made, name + tier + ".zft")
            checks[name + tier + " is the model that was checked"] = models.content(name_hash(name + tier)) == (data[4:], struct.unpack_from("<I", data)[0])
            used = models.textures(name_hash(name + tier))
            checks[name + tier + "'s textures are in the store"] = bool(own) and own <= stored and own <= set(used)
        for file, inside in {"records": name + "/vehicleinfo", **new_car_records.extra_files(name)}.items():
            data = built.read(made, name + "." + file)
            checks["%s is %s.%s" % (inside, name, file)] = metadata.content(name_hash(inside)) == (data, len(data))
            checks[inside + " is found by its number"] = metadata.table.value(metadata.rows[name_hash(inside)], metadata.columns[JOAAT_COLUMN]) == struct.pack("<I", joaat(inside))
        for field, text in ((built.OWN_FILES, name + "/vehicleinfo"), (built.NAMES, name)):
            checks["the index has " + text] = text in index[hex(field)]
    sitting = Pso(Read(os.path.join(pack, "levels", built.PACK + "_sitting.rpf")).content(new_car_seats.RULES_FILE)[0]).root()["0xb411fa7e"]
    before = Pso(built.read(stock, "sitting_rules.bin")).root()["0xb411fa7e"]
    checks["the game's own rules of sitting are as they were"] = sitting[:len(before)] == before
    ours = {rule["0xacec22be"]: rule for rule in sitting[len(before):]}
    for rule_name, wanted in new_car_seats.RULES.items():
        rule = ours[hex(joaat(rule_name))]
        checks[rule_name + " has its seats, and none close behind another"] = {seat["0x196de9ad"]: seat["0x9f835e61"] for seat in rule["0x15f3f6fb"]} == {hex(seat[0]): "0x0" for seat in wanted.seats}
        checks[rule_name + " has its doors"] = [door["0x685c0496"][0]["0xfb09d127"] for door in rule["0xe782794"]] == [hex(door[3]) for door in wanted.doors]
    for name in names:
        car = next(r for r in ParsedResource(built.read(made, name + ".records"), {}, None).root()["0xb411fa7e"] if r["_type"] == "0xe59aa857")
        checks[name + " sits by its rule"] = car[new_car_records.SITTING] == hex(joaat(VEHICLES[name].sitting)) and car[new_car_records.SITTING] in ours
    checks.update(handling_checks(stock, pack, names))
    for field in (built.OWN_FILES, built.NAMES):
        checks["the index still has all the game's own, list %x" % field] = index[hex(field)][:len(stock_index[hex(field)])] == stock_index[hex(field)]
    wrong = [text for text, is_right in checks.items() if not is_right]
    print("\n".join("WRONG: " + text for text in wrong) or "pack: %d checks passed" % len(checks))
    return bool(wrong)


if __name__ == "__main__":
    if len(sys.argv) < 5:
        raise SystemExit(__doc__)
    raise SystemExit(main(*sys.argv[1:]))
