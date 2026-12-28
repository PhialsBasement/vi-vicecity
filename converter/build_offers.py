"""The story's missions as entries of GTA VI's map (worldblips/discovery), as Story000 has its own: a mission that the graph offers shows on the map and in
the Story tab.

usage: build_offers.py STOCK.zmt STOCK.xml OUT.zmt      STOCK: the game's own `discovery`, and as `vicerpf convert` writes it; needs PSOLIB (OpenVI's
       openvi/psolib)

The game looks each name up in all such files that it has loaded, the packs' too. Kept of its own file: the groups down to the story's missions, one mission as
a pattern, and the logic that shows one (states and looks). The logic and the table of contacts get names of our own, so that ours have icons of ours.
The groups too: of two with one name the game keeps only the first, and a mission of the other then has no group, at which the game crashes. That they are
the story's is in a field of theirs, which stays as it is.

  map     {u32 groups, u32 count, u64 where}; a group is 16 bytes, one for each slot (the key's low 7 bits, or 0x80 for none), and 16 slots, each a key and its
          value. A key's group is the first with room from key >> 7 on.
  small   {u32 slots, u32 count, u64 where}, keys and values of 32 bits; a key's slot is the first free one from its low bits on
  where   the number of a block in the low 20 bits, the place in it above them
"""
import collections
import os
import re
import struct
import sys
import xml.etree.ElementTree as ElementTree

sys.path.insert(0, os.environ['PSOLIB'])

from pso_decode import Pso
from pso_write import _psin_parts, _rebuild_psin, fix_checksum

import described
from rpf9_rename import joaat

SLOTS, NO_KEY = 16, 0x80
BLOCK_BITS = 20
FILE, MISSION, PLACE, CONTACT_RECORD = 0x860530CE, 0xA1D21AAB, 0xE1D1E45B, 0x45E7757C
CONTACTS, LOOKS, STATES, TREE = 0x75EB8A08, 0x03BCDB19, 0x04A5C663, 0x950FC840
NOT_THE_STORYS = (0xEDE8BAA7, 0x5AB18BFE, 0xD46D9AEF, 0x278E3AF3, 0xBE5BEEFA, 0x107F3EB5)
# A state that hides a mission which the game's own list of missions does not have, as ours, unless this field of it is set (sub_142F05FD0)
LISTED_ONLY, SHOWS_UNLISTED = 0xDF3E00D5, 0xE11EE890
ROOT, STORY_PARENT, STORY, STYLE = joaat('everything'), 0x90266746, 0xBD255B9F, 0x31A97301
CONTACT_TABLE, CONTACT_ICON = 0x717D2F54, 0xA859EED5
PATTERN, PATTERN_CONTACT = 0xA28A5F4D, 0x8576521B                             # Fully Catered, for Raul: it shows its contact's icon from the start
TITLE, TITLE_CONTACT, TITLE_MORE = 0x61082633, 0xF0AF2C92, 0x8BBBCFD5         # the keys of a mission's own texts
# Fields of a mission, a group, a list and a map's slot
ID, OWN_STYLE, CONTACT, TEXTS, PLACES = 0, 4, 8, 0x20, 0x28
GROUP_GROUPS, GROUP_MISSIONS, LIST_WHERE, SLOT_VALUE = 0, 0x48, 8, 8
WORD = re.compile(r'[\w:.]+')

# title: the label of its text, and the entry's name; more: the label of what is told below it; place: in GTA VI's world
Offer = collections.namedtuple('Offer', 'title more contact icon place')
KEN_IS, WORLD_Y, WORLD_Z = 'vc_ken', 15200.0, -0.7
KEN = 552.217, 14906.13, 3.656
BY_HAND = (Offer('S_LAW_1', 'LAW1_1', 'vc_ken', 'vc_radar_roman', KEN), Offer('S_LAW_2', 'LAW2_6', 'vc_ken', 'vc_radar_roman', KEN))


def described_offers():
    """The other missions of the game; those with one icon have one contact"""
    known = {offer.title for offer in BY_HAND}
    for about in described.missions():
        x, y, z = about['marker']
        if about['title'] not in known:
            yield Offer(about['title'], about['more'], KEN_IS if about['icon'] == BY_HAND[0].icon else about['icon'] + '_contact', about['icon'], (x, y + WORLD_Y, z + WORLD_Z))


OFFERS = BY_HAND + tuple(described_offers())


def our_name(name):
    """Of a group, a state, a look or a table that is ours, instead of the game's"""
    return joaat('vc_%08x' % name)


class File:
    def __init__(self, data):
        self.data = data
        self.pso = Pso(data)
        self.at, self.size, self.table, blocks = _psin_parts(data)
        self.blocks = [bytearray(data[b['pos']:b['pos'] + b['size']]) for b in blocks]
        self.types = [b['type'] for b in blocks]
        self.root = (self.types.index(FILE), 0)

    def place(self, where):
        return ((where & (1 << BLOCK_BITS) - 1) - 1, where >> BLOCK_BITS)

    def read(self, place, form, field=0):
        return struct.unpack_from('<' + form, self.blocks[place[0]], place[1] + field)

    def write(self, place, form, field, *values):
        struct.pack_into('<' + form, self.blocks[place[0]], place[1] + field, *values)

    def field(self, kind, name):
        """Where in a structure a field is"""
        members = [struct.unpack('<IIHHI', m) for m in self.pso.structs[kind]['members']]
        return next(offset for member, offset, _, _, _ in members if member == name)

    def to(self, place, field):
        where, = self.read(place, 'Q', field)
        return self.place(where)

    def slots(self, holder, field):
        """(first group, number of groups, bytes of one, its value's place in a slot, {key: the slot's bytes})"""
        groups, count = self.read(holder, 'II', field)
        first = self.to(holder, field + 8)
        group_bytes = self.pso.structs[self.types[first[0]]]['size']
        width = (group_bytes - SLOTS) // SLOTS
        found = {}
        for group in range(groups):
            start = first[1] + group * group_bytes
            for slot in range(SLOTS):
                if self.blocks[first[0]][start + slot] < NO_KEY:
                    begin = start + SLOTS + slot * width
                    raw = bytes(self.blocks[first[0]][begin:begin + width])
                    found[struct.unpack_from('<I', raw)[0]] = (raw, (first[0], begin))
        if len(found) != count:
            raise ValueError('a map of %d has %d' % (count, len(found)))
        return first, groups, group_bytes, width, found

    def fill(self, holder, field, wanted):
        """Makes a map have these {key: the slot's bytes} and no others"""
        first, groups, group_bytes, width, _ = self.slots(holder, field)
        block = self.blocks[first[0]]
        for group in range(groups):
            start = first[1] + group * group_bytes
            block[start:start + SLOTS] = bytes([NO_KEY]) * SLOTS
        for key, raw in wanted.items():
            group = key >> 7 & groups - 1
            while NO_KEY not in block[first[1] + group * group_bytes:first[1] + group * group_bytes + SLOTS]:
                group = group + 1 & groups - 1
            start = first[1] + group * group_bytes
            slot = block.index(NO_KEY, start, start + SLOTS) - start
            block[start + slot] = key & NO_KEY - 1
            block[start + SLOTS + slot * width:start + SLOTS + (slot + 1) * width] = struct.pack('<I', key) + raw[4:]
        self.write(holder, 'I', field + 4, len(wanted))

    def saved(self):
        return fix_checksum(_rebuild_psin(self.data, self.at, self.size, self.table, self.blocks))


def number_of(word):
    """A name in the XML: in hexadecimal, or as a word where vicerpf knows it"""
    return int(word, 16) if word.startswith('0x') else joaat(word)


def names_in(element):
    """All that may be names in an element of the XML"""
    texts = [text for part in element.iter() for text in (part.text, part.get('key')) if text]
    return {number_of(word) for text in texts for word in WORD.findall(text) if len(word) != len('0x') + 16}


def shown_by(xml_path, style):
    """The names of the states and looks that a style leads to"""
    root = ElementTree.parse(xml_path).getroot()
    known = {number_of(item.get('key')): item for name in (STATES, LOOKS) for item in root.find('_0x%08X' % name).findall('Item')}
    seen, waiting = set(), [style]
    while waiting:
        name = waiting.pop()
        if name in seen or name not in known:
            continue
        seen.add(name)
        waiting += names_in(known[name])
    return seen


def rename_everywhere(file, names):
    for block in file.blocks:
        for at in range(0, len(block) - 3, 4):
            word, = struct.unpack_from('<I', block, at)
            if word in names:
                struct.pack_into('<I', block, at, names[word])


def keep_logic(file, names):
    for field in (STATES, LOOKS):
        at = file.field(FILE, field)
        here = file.slots(file.root, at)[-1]
        file.fill(file.root, at, {names[name]: raw for name, (raw, _) in here.items() if name in names})


def show_unlisted(file):
    """Only our copies of the states are left by now, so all of the kind are ours"""
    at, size = file.field(LISTED_ONLY, SHOWS_UNLISTED), file.pso.structs[LISTED_ONLY]['size']
    number = file.types.index(LISTED_ONLY)
    for place in range(0, len(file.blocks[number]) // size * size, size):
        file.write((number, place), 'B', at, 1)


def keep_contacts(file, table, offers):
    """One table of contacts, each with the icon of its offer"""
    at = file.field(FILE, CONTACTS)
    inner = file.slots(file.root, at)[-1][CONTACT_TABLE][1]
    inner = (inner[0], inner[1] + SLOT_VALUE)
    pattern = file.slots(inner, 0)[-1][PATTERN_CONTACT][0]
    icon_at = SLOT_VALUE + file.field(CONTACT_RECORD, CONTACT_ICON)
    contacts = {}
    for offer in offers:
        raw = bytearray(pattern)
        struct.pack_into('<I', raw, icon_at, joaat(offer.icon))
        contacts[joaat(offer.contact)] = bytes(raw)
    file.fill(inner, 0, contacts)
    file.fill(file.root, at, {table: file.slots(file.root, at)[-1][CONTACT_TABLE][0]})


def keep_group(file, holder, field, name):
    """Leaves one group in a map of them, by our name, and gives its place"""
    raw = file.slots(holder, field)[-1][name][0]
    file.fill(holder, field, {our_name(name): raw})
    return file.place(struct.unpack_from('<Q', raw, SLOT_VALUE)[0])


def write_titles(file, mission, titles):
    """A mission's own texts, in the room that they had"""
    texts = file.to(mission, TEXTS)
    slots, _ = file.read(texts, 'II')
    first = file.to(texts, 8)
    file.write(first, '%dI' % (2 * slots), 0, *[0] * (2 * slots))
    for key, label in titles.items():
        slot = key & slots - 1
        while file.read(first, 'I', 8 * slot)[0]:
            slot = slot + 1 & slots - 1
        file.write(first, 'II', 8 * slot, key, label)
    file.write(texts, 'I', 4, len(titles))


def write_mission(file, mission, pattern, style, offer):
    texts, places = file.read(mission, 'Q', TEXTS), file.read(mission, '2Q', PLACES)
    if not texts[0] or not places[1]:
        raise ValueError('this mission of the game has no texts or no place of its own to write in')
    file.write(mission, '%ds' % len(pattern), 0, pattern)
    file.write(mission, 'Q', TEXTS, *texts), file.write(mission, 'IIQ', PLACES, 1, 1, places[1])
    file.write(mission, 'III', ID, joaat(offer.title), style, joaat(offer.contact))
    write_titles(file, mission, {TITLE: joaat(offer.title), TITLE_CONTACT: joaat(offer.contact), TITLE_MORE: joaat(offer.more)})
    place = file.to(mission, PLACES + LIST_WHERE)
    x, y, z = offer.place
    file.write(place, '4f', 0, x, y, z, x)


def keep_missions(file, group, style, offers):
    size = file.pso.structs[MISSION]['size']
    count, room = file.read(group, 'II', GROUP_MISSIONS)
    first = file.to(group, GROUP_MISSIONS + LIST_WHERE)
    every = [(first[0], first[1] + i * size) for i in range(count)]
    at = next(place for place in every if file.read(place, 'I', ID)[0] == PATTERN)
    pattern = file.read(at, '%ds' % size)[0]
    for mission, offer in zip(every, offers, strict=False):
        write_mission(file, mission, pattern, style, offer)
    file.write(group, 'II', GROUP_MISSIONS, len(offers), len(offers))


def main(stock, xml_path, out):
    with open(stock, 'rb') as f:
        file = File(f.read())
    names = {name: our_name(name) for name in shown_by(xml_path, STYLE)}
    if len(names) < 2:
        sys.exit('the logic that shows a mission is not in ' + xml_path)
    keep_logic(file, names)
    show_unlisted(file)
    keep_contacts(file, our_name(CONTACT_TABLE), OFFERS)
    rename_everywhere(file, {**names, CONTACT_TABLE: our_name(CONTACT_TABLE)})
    for field in NOT_THE_STORYS:
        file.fill(file.root, file.field(FILE, field), {})
    group = keep_group(file, file.root, file.field(FILE, TREE), ROOT)
    for name in (STORY_PARENT, STORY):
        group = keep_group(file, group, GROUP_GROUPS, name)
    file.fill(group, GROUP_GROUPS, {})
    keep_missions(file, group, names[STYLE], OFFERS)
    with open(out, 'wb') as f:
        f.write(file.saved())
    print('%d missions, shown by %d states and looks' % (len(OFFERS), len(names)))


if __name__ == '__main__':
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*sys.argv[1:])
