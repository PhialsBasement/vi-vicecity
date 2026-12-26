"""The introduction's lines from a GTA IV text file (.gxt): id -> text.

  file  +0x04 "TABL", u32 bytes, then 12 bytes a table: name, u32 where. All but MAIN start with their name again
  table "TKEY", u32 bytes, 8 a line: u32 offset, u32 hash of the id; then "TDAT", u32 bytes, UTF-16 texts, each ended by a 0
The ids themselves are not in the file, only their hashes. Texts keep the game's ~marks~.
usage: iv_text.py american.gxt     prints them
"""
import struct
import sys

TABLES_AT, TABLE_BYTES, NAME_BYTES, LINE_BYTES = 12, 12, 8, 8
MAIN = "MAIN"
MAIN_IDS = "INTRO1 INTRO2 INTRO3 INTRO4 HELP42 BRID_CL HELP44 HELP16 HELP19 NEHELP1 NE_POINT INT_B S_INT_B CARSAVE CLOTH2 HELP14".split()
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
SCENE_IDS = {
    "INT_A": ["INT1_" + letter for letter in LETTERS] + ["INT1_A1", "INT1_A2"],
    "INT_M": ["INT2_" + letter for letter in LETTERS[:10]],
    "INT_D": ["INT3_" + letter for letter in "ABCDGHMIJKNL"],
    "INT_B": ["INTB_" + letter for letter in LETTERS[:21]],
}
MASK = 0xFFFFFFFF


def hash_name(name):
    """the game's hash of a name (Jenkins, one at a time, in lower case)"""
    value = 0
    for byte in name.lower().encode("ascii"):
        value = (value + byte) & MASK
        value = (value + (value << 10)) & MASK
        value ^= value >> 6
    value = (value + (value << 3)) & MASK
    value ^= value >> 11
    return (value + (value << 15)) & MASK


def block(data, at, magic):
    """(where its contents start, their size)"""
    found, size = struct.unpack_from("<4sI", data, at)
    if found != magic or at + 8 + size > len(data):
        raise ValueError("no %s at 0x%x" % (magic.decode(), at))
    return at + 8, size


def read_text(data, at, end):
    stop = at
    while stop < end and data[stop:stop + 2] != b"\0\0":
        stop += 2
    return data[at:stop].decode("utf-16-le")


def read_table(data, at):
    """hash -> text"""
    keys, key_bytes = block(data, at, b"TKEY")
    texts, text_bytes = block(data, keys + key_bytes, b"TDAT")
    lines = struct.iter_unpack("<2I", data[keys:keys + key_bytes // LINE_BYTES * LINE_BYTES])
    return {name: read_text(data, texts + offset, texts + text_bytes) for offset, name in lines}


def find_tables(data):
    """name -> where its keys are"""
    first, size = block(data, TABLES_AT - 8, b"TABL")
    tables = {}
    for at in range(first, first + size, TABLE_BYTES):
        name = data[at:at + NAME_BYTES].split(b"\0")[0].decode("ascii")
        tables[name] = struct.unpack_from("<I", data, at + NAME_BYTES)[0] + (0 if name == MAIN else NAME_BYTES)
    return tables


def read(path, table, ids):
    """id -> text, from one table; an id that isn't there is an error"""
    data = open(path, "rb").read()
    lines = read_table(data, find_tables(data)[table])
    missing = [i for i in ids if hash_name(i) not in lines]
    if missing:
        raise KeyError("%s has no %s" % (table, " ".join(missing)))
    return {i: lines[hash_name(i)] for i in ids}


def read_introduction(path):
    """table -> id -> text"""
    return {table: read(path, table, ids) for table, ids in [*SCENE_IDS.items(), (MAIN, MAIN_IDS)]}


def main():
    for table, lines in read_introduction(sys.argv[1]).items():
        for name, text in lines.items():
            print("%s\t%s\t%s" % (table, name, text))


if __name__ == "__main__":
    main()
