"""Makes the lists of a text index (textdatabases_*.zmt) whole after vicerpf has edited them: a list is {u32 items, u32 room, reference}, both numbers are
the same in the game's files, and vicerpf changes only the first, which the game takes for no list at all.

usage: fix_text_lists.py STOCK.zmt FILE.zmt...      STOCK: the file that they were made from, to see that the lists are where they are thought to be
"""
import struct
import sys

LISTS, LIST_BYTES, COUNT = 0xC0, 16, 3
CHECKSUM_SEED = 0x3FAC7125


def checksum(data):
    """Jenkins, one at a time, over signed bytes"""
    value = CHECKSUM_SEED
    for byte in struct.unpack("%db" % len(data), data):
        value = (value + byte) & 0xFFFFFFFF
        value = (value + (value << 10)) & 0xFFFFFFFF
        value ^= value >> 6
    value = (value + (value << 3)) & 0xFFFFFFFF
    value ^= value >> 11
    return (value + (value << 15)) & 0xFFFFFFFF


def lists(data):
    return [struct.unpack_from("<IIQ", data, LISTS + LIST_BYTES * i) for i in range(COUNT)]


def with_checksum(data):
    at = data.rfind(b"CHKS")
    blank = data[:at + 8] + bytes(8) + data[at + 16:]
    return data[:at + 8] + struct.pack(">II", len(data), checksum(blank)) + data[at + 16:]


def main(stock_path, paths):
    stock = open(stock_path, "rb").read()
    if any(items != room or not items for items, room, _ in lists(stock)) or with_checksum(stock) != stock:
        raise SystemExit("%s is not as this program knows such files" % stock_path)
    for path in paths:
        data = bytearray(open(path, "rb").read())
        for i, (items, _, reference) in enumerate(lists(data)):
            struct.pack_into("<IIQ", data, LISTS + LIST_BYTES * i, items, items, reference if items else 0)
        with open(path, "wb") as f:
            f.write(with_checksum(bytes(data)))
        print("%s: lists of %s" % (path, [items for items, _, _ in lists(data)]))


if __name__ == "__main__":
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    main(sys.argv[1], sys.argv[2:])
