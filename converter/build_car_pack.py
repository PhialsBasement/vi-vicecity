"""Puts cars of new_car.py and new_car_records.py into a pack of GTA VI, with OpenVI: every car of the game stays as it is, and no file of the game's is changed.

  The game reads one index of its cars, by its name, and of two files of one name the first counts: the pack is mounted early and has the index with ours added.
usage: build_car_pack.py STOCK MADE TEXTURES.ttpf OUT NAME...      STOCK: with the game's index.bin; MADE: of the two tools; writes OUT/pack/vicecity_vehicles
"""
import hashlib
import json
import os
import shutil
import struct
import sys

import build_interior_pack as pack
import build_vehicle_clone as openvi
import rpf9_fs
import new_car_records
import new_car_seats
import own_handling
from new_vehicles import VEHICLES
from psolib_path import Pso, append_strings_to_array
from rpf9_clone import BLOCK, COMPRESSION, JOAAT_COLUMN, MODE_LARGE_CHUNKS, NAME_COLUMN, _align, chunked
from rpf9_fixchains import true_plain
from rpf9_namehash import name_hash
from rpf9_rename import joaat
from rpf9_toc import LOCATION_RESOURCE, LOCATION_WIDE, Table
from rpf9_write import _value_slot, serialize_table

PACK, TIERS = "vicecity_vehicles", ("", "_mid", "_hi")
CLASS = "vehicles_cars_sedan"                     # the archive of the game's whose columns ours has too
MODEL, RECORDS = (6, 2, 3), (0, 3, 11)            # of a model and a file of records: the flags of its two sizes, and its version
COMPRESSION_TAIL, SCREEN_SIZES = 8, (48.0,) * 4    # of every compressed file; the same numbers as in the model's own table
OWN_FILES, NAMES = 0xBDA5F9F5, 0x8FAF0800      # the index's lists
MODEL_TEXTURES, MODEL_FLOATS = 0x97C27D974803FFEC, 0xD07A10F04686160D      # columns: which of the archive's textures a model has; four numbers of its size on the screen
CONTENT_NUMBER = 0xB6F5BDB2C66DA2E9             # column: one number for each content
ONE_BYTE_EACH, MOST_ONE_BYTE = 0x2000, 256
CIPHER, KEY_PART, NO_PART = 0x2E, 1, 0x7FFF         # in an archive's head: which cipher its table has; kinds of its parts
TEXTURE_PART, LAST_PART, PARTS_SIZE, PARTS_OF_TABLE = 4, 9, 0x1C, 0x30      # kinds of an archive's parts; in its head, their size, and that of those with the table's cipher
TEXTURE_ITEM = "    <Item>\n      <filename>$(root)/ttdb/{name}</filename>\n      <fileType>TILED_TEXTURE_FILE</fileType>\n      <flags>Persistent</flags>\n    </Item>\n"


class Archive:
    """An archive of the game's, of which some rows are taken, with other content and names"""

    def __init__(self, browser, path):
        self.stream, self.base, _ = openvi.stock_archive(browser, path)
        self.plain = true_plain(self.stream, self.base)
        self.table = Table(self.plain)
        self.columns = [(c.name_hash, c.element_size, i >= self.table.header.column_count - self.table.header.trailing_columns) for i, c in enumerate(self.table.columns)]
        self.name = self.table.column_index(NAME_COLUMN)
        self.rows = {bytes(self.table.value(r, self.name)): r for r in range(self.table.header.rows)}
        self.out = []

    def column(self, name):
        return self.table.column_index(name)

    def row_for(self, name):
        values = [None] * len(self.columns)
        values[self.name] = name_hash(name)
        return values

    def add_plain(self, number, content):
        """A file that is stored as it is, in the place of the game's own of that number"""
        row = self.rows[number]
        values = [self.table.value(row, c) for c in range(len(self.columns))]
        values[self.column(COMPRESSION)] = None
        self.out.append({"values": values, "arrays": {}, "textures": (), "payload": content + bytes(-len(content) % BLOCK), "size": len(content)})

    def add(self, name, content, system_size, kind, textures=()):
        """`kind`: MODEL or RECORDS"""
        values, (system_flags, graphics_flags, version) = self.row_for(name), kind
        payload, chunks = chunked(content, system_size)
        values[self.column(LOCATION_RESOURCE)] = struct.pack("<5I", system_size | system_flags, len(content) - system_size | graphics_flags, len(payload) // BLOCK, 0, version)
        values[self.column(COMPRESSION)] = struct.pack("<IHBB", len(self.out), len(chunks) // 8, COMPRESSION_TAIL, MODE_LARGE_CHUNKS)
        values[self.column(CONTENT_NUMBER)] = hashlib.sha256(content).digest()[:8]
        entry = {"values": values, "arrays": {self.column(COMPRESSION): chunks}, "textures": textures, "payload": payload}
        if kind == RECORDS:
            values[self.column(JOAAT_COLUMN)] = struct.pack("<I", joaat(name))
        else:
            entry["arrays"][self.column(MODEL_TEXTURES)] = None      # known when all of the archive's are
            entry["arrays"][self.column(MODEL_FLOATS)] = struct.pack("<4f", *SCREEN_SIZES)
        self.out.append(entry)

    def located(self, entry, offset):
        values = list(entry["values"])
        at = self.column(LOCATION_RESOURCE)
        if at is not None and values[at] is not None:
            record = bytearray(values[at])
            struct.pack_into("<I", record, 12, offset // BLOCK)
        else:
            at = self.column(LOCATION_WIDE)
            record = bytearray(values[at])
            place, stored, size = struct.unpack_from("<3Q", record)
            low = (1 << 40) - 1
            struct.pack_into("<3Q", record, 0, place & ~low | offset // BLOCK, stored & ~low | len(entry["payload"]) // BLOCK, size & ~((1 << 44) - 1) | entry["size"])
            record[6] = 0                         # it is stored as it is
        values[at] = bytes(record)
        return values

    def build_table(self, offsets):
        header = bytearray(self.plain[:0x40])
        struct.pack_into("<I", header, 36, len(self.out))
        h = self.table.header
        textures = sorted({t for entry in self.out for t in entry["textures"]})
        if len(textures) > MOST_ONE_BYTE:
            raise ValueError("%d textures: their places take two bytes each, which this does not write" % len(textures))
        first = 64
        second = (first + 8 * h.section1_count + 8 * h.align16 + 7) & (-16 if h.align16 else -8)
        # The game reads a table without the part that has its key as it is, not encrypted.
        struct.pack_into("<H", header, CIPHER, 0)
        directory, parts = bytearray(self.plain[first:first + 8 * h.section1_count]), self.plain[second:second + h.section2_size]
        if struct.unpack_from("<H", directory)[0] != KEY_PART:
            raise ValueError("the archive's first part is not its key")
        struct.pack_into("<H", directory, 0, NO_PART)
        if textures:
            parts = self.with_textures(directory, parts, textures, header)
        rows, blobs, places = [], {}, {}
        for i, (entry, offset) in enumerate(zip(self.out, offsets)):
            values, blob, places[i] = self.located(entry, offset), b"", {}
            for column, content in sorted(entry["arrays"].items(), key=lambda item: item[0] != self.column(COMPRESSION)):
                if content is None:
                    content = bytes(textures.index(t) for t in sorted(set(entry["textures"])))
                    values[column] = struct.pack("<IHH", i, len(content), ONE_BYTE_EACH)
                elif column != self.column(COMPRESSION):
                    values[column] = struct.pack("<IHH", i, len(content) // 4, 0)
                places[i][column] = len(blob)
                blob += content + bytes(-len(content) % 8)
            rows.append(values)
            if blob:
                blobs[i] = blob
        out = bytearray(serialize_table(bytes(header), bytes(directory), parts, self.columns, rows, h.index_width, h.align16, blobs))
        table = Table(bytes(out))
        for i, columns in places.items():         # OpenVI points only the first of the arrays to its place
            if not columns:
                continue
            start = _value_slot(table, i, self.column(COMPRESSION))[1]
            blob_at = start + struct.unpack_from("<I", out, start)[0]
            for column, at in columns.items():
                value = _value_slot(table, i, column)[1]
                struct.pack_into("<I", out, value, blob_at + at - value)
        return bytes(out)

    @staticmethod
    def with_textures(directory, parts, textures, header):
        """The archive's parts with another list of textures: u32 count, u32 1, their numbers. `directory` has {u16 kind, u16, u32 offset} of each, and the kinds of columns come last"""
        places = {struct.unpack_from("<H", directory, at)[0]: at for at in range(0, len(directory), 8)}
        start, end = (struct.unpack_from("<I", directory, places[kind] + 4)[0] for kind in (TEXTURE_PART, LAST_PART))
        if end != start + 8 + 8 * struct.unpack_from("<I", parts, start)[0]:
            raise ValueError("the archive's list of textures is not the last part but one")
        made = parts[:start] + struct.pack("<2I%dQ" % len(textures), len(textures), 1, *textures)
        struct.pack_into("<I", directory, places[LAST_PART] + 4, len(made))
        made += parts[end:end + 8]
        made += bytes(-len(made) % BLOCK)
        struct.pack_into("<I", header, PARTS_SIZE, len(made)), struct.pack_into("<I", header, PARTS_OF_TABLE, len(made) - start)
        return made

    def write(self, path):
        numbered = self.column(JOAAT_COLUMN)
        self.out.sort(key=lambda e: (1, int.from_bytes(e["values"][numbered], "little")) if e["values"][numbered] is not None else (0, int.from_bytes(e["values"][self.name], "little")))
        size = len(self.build_table([0] * len(self.out)))
        for _ in range(4):
            offsets, at = [], _align(size)
            for entry in self.out:
                offsets.append(at)
                at = _align(at + len(entry["payload"]))
            table = self.build_table(offsets)
            if _align(len(table)) == _align(size):
                break
            size = len(table)
        else:
            raise ValueError("the table does not keep its size")
        with open(path, "wb") as f:
            f.write(table)
            for entry, offset in zip(self.out, offsets):
                f.write(bytes(offset - f.tell()) + entry["payload"])


def read(folder, file):
    with open(os.path.join(folder, file), "rb") as f:
        return f.read()


def index_with(stock, names):
    data = read(stock, "index.bin")
    for field, texts in ((OWN_FILES, [n + "/vehicleinfo" for n in names]), (NAMES, list(names))):
        for text in texts:
            data = append_strings_to_array(data, field, [text])
        if Pso(data).root()[hex(field)][-len(texts):] != texts:
            raise ValueError("the index did not take %s" % texts)
    return data


def with_laws(stock, names):
    """[(vehicle, its laws)] of those that have a handling of their own"""
    return [(VEHICLES[n], json.loads(read(stock, VEHICLES[n].handling_laws))) for n in names if VEHICLES[n].handling_laws]


def two_groups(name):
    """setup2.xml: the car's files are mounted early, the textures when the game takes textures"""
    early = pack.SETUP2.format(new=name)
    item = early[early.index("    <Item>"):early.index("  </contentChangeSetGroups>")]
    return early.replace(item, item + item.replace(pack.EARLY_GROUP, pack.GROUP).replace(name + "_vehicle", name + "_textures"))


def main(stock, made, textures, out, *names):
    browser, root = rpf9_fs.Browser(), os.path.join(out, "pack", PACK)
    shutil.rmtree(root, ignore_errors=True)
    os.makedirs(os.path.join(root, "levels")), os.makedirs(os.path.join(root, "ttdb"))
    models, metadata = Archive(browser, "levels/levels/americas/vehicles/" + CLASS), Archive(browser, openvi.VEHICLE_METADATA)
    for name in names:
        with open(os.path.join(made, name + ".textures"), encoding="utf-8") as f:
            used = [int(line, 16) for line in f]
        for tier in TIERS:
            data = read(made, name + tier + ".zft")
            models.add(name + tier, data[4:], struct.unpack_from("<I", data)[0], MODEL, used)
        for file, path in {"records": name + "/vehicleinfo", **new_car_records.extra_files(name)}.items():
            data = read(made, name + "." + file)
            metadata.add(path, data, len(data), RECORDS)
    metadata.add_plain(openvi.INDEX_NAME, index_with(stock, names))
    sitting = Archive(browser, new_car_seats.RULES_ARCHIVE)
    sitting.add_plain(new_car_seats.RULES_FILE, new_car_seats.with_rules(read(stock, "sitting_rules.bin")))
    archives = {PACK + "_sitting.rpf": sitting, PACK + "_metadata.rpf": metadata, PACK + "_models.rpf": models}
    for file, archive in archives.items():
        archive.write(os.path.join(root, "levels", file))
    shutil.copyfile(textures, os.path.join(root, "ttdb", PACK + ".ttpf"))
    with open(os.path.join(root, "levels", own_handling.FILE), "wb") as f:
        f.write(own_handling.handling_file(read(stock, own_handling.STOCK), with_laws(stock, names)))
    pack.write(os.path.join(root, "setup2.xml"), two_groups(PACK))
    content = pack.CONTENT.format(new=PACK)
    item = content[content.index("    <Item>"):content.index("  </includedChangesets>")]
    pack.write(os.path.join(root, "content.xml"), content.replace(item, item + item.replace(PACK + "_vehicle", PACK + "_textures")))
    items = "".join(pack.CHANGESET_ITEM.format(name=file, kind="") for file in archives)
    pack.write(os.path.join(root, "changesets", "ccs_%s_vehicle.meta" % PACK), pack.CHANGESET.format(new=PACK, items=items))
    pack.write(os.path.join(root, "changesets", "ccs_%s_textures.meta" % PACK), pack.CHANGESET.replace("<id>{new}_vehicle</id>", "<id>{new}_textures</id>").format(new=PACK, items=TEXTURE_ITEM.format(name=PACK) + own_handling.CHANGESET_ITEM.format(name=own_handling.FILE)))


if __name__ == "__main__":
    if len(sys.argv) < 6:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
