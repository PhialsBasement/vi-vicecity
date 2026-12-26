"""Checks the definitions and placements of a map pack against the city's list, as vicerpf reads them back.

usage: check_map_pack.py UNPACKED OUT XML_FOLDER      XML_FOLDER: the pack's _metadata.rpf through `vicerpf convert`
"""
import collections
import glob
import os
import re
import struct
import sys

import build_map_pack as build

ENTITY, DEFINITION = '<Item type="_0xCE501483">(.*?)</Item>', '<Item type="_0x(?:82D6FC83|76B0C56C)">(.*?)</Item>'

def value(xml, tag):
    return re.search('<%s[^>]*>([^<]*)' % tag, xml)[1]


def numbers(xml, tag):
    return [float(v) for v in value(xml, tag).split(',')]


def names(xml, tag):
    found = re.search(r'<%s n="\d+"[^>]*>(.*?)</%s>' % (tag, tag), xml, re.S)
    return re.findall('<Item[^>]*>([^<]*)<', found[1]) if found else []


def as_placed(model, position):
    """What to know a placement by: the model's name and the position, both as a file has them."""
    return model, struct.pack('<3f', *position)


def main(unpacked, out, folder):
    things, _ = build.read_things(os.path.join(unpacked, 'city.tsv'), build.read_models(os.path.join(out, 'models.tsv')))
    kinds, maps, problems = set(), {}, collections.Counter()
    for path in glob.glob(os.path.join(folder, '**', '*.ztyp.xml'), recursive=True):
        with open(path) as f:
            for xml in re.findall(DEFINITION, f.read(), re.S):
                name = value(xml, '_0x8BFB6095')
                problems['defined twice'] += name in kinds
                kinds.add(name)
    for path in glob.glob(os.path.join(folder, '**', '*.zmap.xml'), recursive=True):
        with open(path) as f:
            xml = f.read()
        maps[value(xml, 'name')] = xml, re.findall(ENTITY, xml, re.S)
    placed = collections.Counter()
    for xml, entities in maps.values():
        problems['needs another map'] += bool(names(xml, '_0x75D16ADF'))
        for entity in entities:
            model = value(entity, '_0xC8A7B90A')
            problems['has another version'] += int(value(entity, '_0xD89231BD')) >= 0 or int(value(entity, '_0xA687AC89')) > 0
            problems['not defined'] += model not in kinds
            placed[as_placed(model, numbers(entity, 'position'))] += 1
    wanted = collections.Counter(as_placed(build.name_hash(t.model.name).hex(), t.position) for t in things)
    problems['not where the city has it'] = sum((wanted - placed).values()) + sum((placed - wanted).values())
    problems = {k: n for k, n in problems.items() if n}
    print('%d maps place %d of %d things; %d definitions; problems: %s' %
          (len(maps), sum(placed.values()), len(things), len(kinds), problems or 'none'))
    return 1 if problems else 0


if __name__ == '__main__':
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    raise SystemExit(main(*sys.argv[1:]))
