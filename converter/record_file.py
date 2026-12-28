"""Writes a file of records of GTA VI ("0DRP", as vehicleinfo is) from nothing: the opposite of OpenVI's ParsedResource, which reads what this writes back as the same tree.

A tree is as the reader gives it: {"_type": kind, field: value}, numbers of names as "0x...". The layouts of the kinds are given: `forms` {kind: (its row, its fields)}, `enums` {enum: (its row, its values)}, in hex.
A file is a list of tables, one for each kind of items; a reference is a table's number, from 1, in its lowest 20 bits, and an offset in it above.
"""
import struct

SYSTEM, PAGE, OFFSET_BITS = 0x50000000, 0x10000, 20
HEAD, TAG, WORD = 96, b"0DRP", 0x7A
HAS_ROOT, FORMS, ENUMS, TABLES, COUNTS, PAGES = 32, 40, 48, 56, 72, 8
FORM, FIELD, ENUM, CHOICE = 32, 16, 24, 16
UNNAMED = 0x100                                   # a field that says what the items of a list are
RECORD, POINTER, CSTRING, STRING, LIST, FIXED_LIST, COUNTED_LIST = 0x05, 0x07, 0x42, 0x44, 0x5C, 0x50, 0x53
SORTED_MAP, MAP, SET, SHORT_LIST = 0x71, 0x75, 0x77, 0x52
LETTERS = 0x10                                    # the kind of a table of text
SHORT_TEXT, IS_SHORT = 15, 0x80                   # text that stands in its field itself, and the bit in the last byte that says so
NUMBERS = {0x01: "B", 0x11: "B", 0x10: "b", 0x63: "B", 0x60: "B", 0x13: "H", 0x12: "h", 0x20: "H", 0x64: "H", 0x61: "H", 0x15: "i", 0x21: "f", 0x14: "f", 0x4A: "I", 0x4B: "I", 0x62: "I", 0x65: "I", 0x4D: "I",
           0x08: "q", 0x16: "Q", 0x17: "Q", 0x30: "Q", 0x0C: "Q", 0x4F: "Q"}
GROUPS = {0x22: 4, 0x31: 4, 0x32: 3, 0x33: 4, 0x34: 4, 0x35: 12, 0x36: 16}      # several floats
EMPTY_SIZE = {STRING: 16, LIST: 16, SHORT_LIST: 16, SORTED_MAP: 24, MAP: 16, SET: 16, POINTER: 8, CSTRING: 8}
MASK = (1 << 64) - 1
# A map is groups of 16 places. A group: 16 bytes, each the lowest 7 bits of its place's key or EMPTY_PLACE, then the places, each a record of a key and its value. The key's other bits choose the group; when it is full, the next.
GROUP_PLACES, EMPTY_PLACE, KEY_BITS, LEAST_GROUPS, FULL_PERCENT = 16, 0x80, 7, 2, 87


class Layouts:
    def __init__(self, forms, enums, maps=()):
        """`maps`: {(a record's kind, its field's name): the kind of the groups of that map, the kind of its records}, which the fields do not say"""
        self.forms, self.enums, self.maps = {}, {}, dict(maps)
        for kind, (row, fields) in forms.items():
            row, fields = bytes.fromhex(row), bytes.fromhex(fields)
            self.forms[int(kind, 16)] = row, fields, [struct.unpack_from("<IIHHI", fields, at) for at in range(0, len(fields), FIELD)]
        for kind, (row, values) in enums.items():
            row, values = bytes.fromhex(row), bytes.fromhex(values)
            self.enums[int(kind, 16)] = row, values, {number: value for value, number in (struct.unpack_from("<QI", values, at) for at in range(0, len(values), CHOICE))}

    def size(self, kind):
        return struct.unpack_from("<I", self.forms[kind][0], 24)[0]

    def fields(self, kind):
        return self.forms[kind][2]

    def item_size(self, field, fields):
        """Of a value of that field's kind"""
        code, reference = field[2] & 0xFF, field[4]
        if code == RECORD:
            return self.size(reference)
        if code in (FIXED_LIST, COUNTED_LIST):
            return reference * self.item_size(fields[field[3]], fields) + (4 if code == COUNTED_LIST else 0)
        if code in GROUPS:
            return 4 * GROUPS[code]
        return struct.calcsize("<" + NUMBERS[code]) if code in NUMBERS else EMPTY_SIZE[code]

    def needed(self, kinds):
        """({kinds of records}, {enums}) that those kinds lead to"""
        found, enums, left = [], [], list(kinds)
        while left:
            kind = left.pop(0)
            if kind in found:
                continue
            found.append(kind)
            for _, _, code, _, reference in self.fields(kind):
                if code & 0xFF not in (FIXED_LIST, COUNTED_LIST) and reference in self.forms:
                    left.append(reference)
                if code & 0xF0 == 0x60 and reference in self.enums and reference not in enums:
                    enums.append(reference)
        return found, enums


class RecordFile:
    def __init__(self, layouts):
        self.layouts, self.tables, self.used = layouts, {}, []      # tables: {kind: its content}

    def table(self, kind, content):
        """Adds to the table of that kind. Returns the reference to it"""
        own = self.tables.setdefault(kind, bytearray())
        own += content
        return list(self.tables).index(kind) + 1 | len(own) - len(content) << OFFSET_BITS

    def value(self, field, fields, value):
        """The bytes of a value; what it refers to becomes a table"""
        code, reference = field[2] & 0xFF, field[4]
        size = self.layouts.item_size(field, fields)
        if code == RECORD:
            return self.record(value, reference)
        if code in GROUPS:
            return struct.pack("<%df" % GROUPS[code], *(value if isinstance(value, list) else [value] * GROUPS[code]))
        if code in NUMBERS:
            return self.number(code, reference, value)
        if code == FIXED_LIST:
            if len(value) != reference:
                raise ValueError("a list of %d items where %d belong" % (len(value), reference))
            return b"".join(self.value(fields[field[3]], fields, item) for item in value)
        if code == COUNTED_LIST:
            content = b"".join(self.value(fields[field[3]], fields, item) for item in value)
            return content.ljust(size - 4, b"\0") + struct.pack("<I", len(value))
        if code == CSTRING and value is not None:
            return struct.pack("<Q", self.table(LETTERS, value.encode() + b"\0"))
        if not value:
            return bytes(size)
        if code == LIST:
            return self.list(fields[field[3]], fields, value)
        if code == SHORT_LIST:
            count, _, reference = struct.unpack("<2IQ", self.list(fields[field[3]], fields, value))
            return struct.pack("<Q2HI", reference, count, count, 0)
        if code == STRING:
            text = value.encode()
            if len(text) <= SHORT_TEXT:
                return text.ljust(SHORT_TEXT, b"\0") + bytes([IS_SHORT | len(text)])
            return struct.pack("<Q2HI", self.table(LETTERS, text + b"\0"), len(text), len(text) + 1, 0)
        if code == POINTER:
            kind = int(value["_type"], 16)
            return struct.pack("<Q", self.table(kind, self.record(value, kind)))
        raise ValueError("a value of kind %#x cannot be written" % field[2])

    def list(self, item, fields, values):
        content = b"".join(self.value(item, fields, value) for value in values)
        kind = item[4] if item[2] & 0xFF == RECORD else item[2] & 0xFF
        return struct.pack("<2IQ", len(values), len(values), self.table(kind, content))

    def map(self, kind, name, values):
        """`values`: {key: value}"""
        group_kind, pair_kind = self.layouts.maps[kind, name]
        size, groups = self.layouts.size(pair_kind), LEAST_GROUPS
        while 100 * len(values) > FULL_PERCENT * GROUP_PLACES * groups:
            groups *= 2
        found = [[] for _ in range(groups)]
        key_name, value_name = (hex(field[0]) for field in self.layouts.fields(pair_kind) if field[0] != UNNAMED)
        for key, value in values.items():
            key = key if key.startswith("0x") else int(key)      # a name's number, or a plain one
            pair = self.record({"_type": hex(pair_kind), key_name: key, value_name: value}, pair_kind)
            number, = struct.unpack_from("<I", pair)
            at = number >> KEY_BITS
            while len(found[at % groups]) == GROUP_PLACES:
                at += 1
            found[at % groups].append((number & (1 << KEY_BITS) - 1, pair))
        content = b"".join(bytes(low for low, _ in group).ljust(GROUP_PLACES, bytes([EMPTY_PLACE])) + b"".join(pair for _, pair in group).ljust(size * GROUP_PLACES, b"\0") for group in found)
        return struct.pack("<2IQ", groups, len(values), self.table(group_kind, content))

    def number(self, code, enum, value):
        form = "<" + NUMBERS[code]
        if value is None:
            value = 0
        if isinstance(value, str):
            value = int(value, 16)
            value = self.layouts.enums[enum][2].get(value, value) if enum in self.layouts.enums and code & 0xF0 == 0x60 else value
        if isinstance(value, list):                # of a set of bits: their numbers
            names = self.layouts.enums[enum][2] if enum in self.layouts.enums else {}
            value = sum(1 << (names.get(int(bit, 16), None) if isinstance(bit, str) else bit) for bit in value)
        if form[1] in "BHIQ":
            value = int(value) & MASK >> 64 - 8 * struct.calcsize(form)
        return struct.pack(form, value)

    def record(self, tree, kind):
        if int(tree["_type"], 16) != kind:
            raise ValueError("a record of kind %s where %#x belongs" % (tree["_type"], kind))
        self.used.append(kind)
        out, fields, known = bytearray(self.layouts.size(kind)), self.layouts.fields(kind), {"_type"}
        for field in fields:
            name = hex(field[0])
            if field[0] == UNNAMED or name not in tree:
                continue
            known.add(name)
            content = self.map(kind, field[0], tree[name]) if field[2] & 0xFF == MAP and tree[name] else self.value(field, fields, tree[name])
            out[field[1]:field[1] + len(content)] = content
        if set(tree) - known:
            raise ValueError("%s has no fields %s" % (tree["_type"], sorted(set(tree) - known)))
        if len(out) != self.layouts.size(kind):
            raise ValueError("%s is too long" % tree["_type"])
        return bytes(out)

    def write(self, tree):
        """The whole file, whose size is whole pages"""
        kind = int(tree["_type"], 16)
        root = self.table(kind, self.record(tree, kind))
        out = bytearray(HEAD)

        def add(content):
            out.extend(bytes(-len(out) % 16))
            out.extend(content)
            return SYSTEM + len(out) - len(content)

        rows = [(kind, len(content), add(content)) for kind, content in self.tables.items()]
        kinds, enums = self.layouts.needed([kind, *self.used])
        forms = [struct.pack("<16sQ8s", self.layouts.forms[k][0][:16], add(self.layouts.forms[k][1]), self.layouts.forms[k][0][24:]) for k in kinds]
        choices = [struct.pack("<8sQ8s", self.layouts.enums[e][0][:8], add(self.layouts.enums[e][1]), self.layouts.enums[e][0][16:]) for e in enums]
        struct.pack_into("<4sI", out, 16, TAG, WORD), struct.pack_into("<Q", out, HAS_ROOT, root)
        struct.pack_into("<Q", out, FORMS, add(b"".join(forms)))
        if choices:
            struct.pack_into("<Q", out, ENUMS, add(b"".join(choices)))
        struct.pack_into("<Q", out, TABLES, add(b"".join(struct.pack("<2IQ", *row) for row in rows)))
        struct.pack_into("<3H", out, COUNTS, len(forms), len(choices), len(rows))
        pages = add(bytes(8) + b"\1" + bytes(7))     # one kind of memory, in whole pages
        struct.pack_into("<Q", out, PAGES, pages)
        return bytes(out) + bytes(-len(out) % PAGE)


def write_records(layouts, records, rest):
    """A file of `records`; `rest`: the root's other fields"""
    return RecordFile(layouts).write({**rest, "0xb411fa7e": records})
