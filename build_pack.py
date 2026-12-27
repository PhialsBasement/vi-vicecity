"""Makes an add-on pack that holds scripts, for the loader mod of vi-interiors.

usage: build_pack.py NAME OUT SCRIPT.bin...      writes OUT/pack/NAME, and OUT/scripts.json for the loader mod's folder; a script's file has the script's name
Needs VI_INTERIORS, the vi-interiors folder; its settings give the rest.
"""
import json
import os
import struct
import sys

sys.path.insert(0, os.environ.get('VI_INTERIORS', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'vi-interiors')))
import build_interior_pack as pack
import rpf9_fs
from rpf9_extract import ENCRYPTION_RECORD
from rpf9_rename import joaat

STOCK_SCRIPTS = 'story000_script/#048a7e7602e3506f'
DONOR = 'vehicleracing'                                    # any stock script: only the form of its row is used
LIBRARIES = 0xF87F70B45142A585                            # column: the libraries a script needs, by 32-bit name
UNKNOWN_COLUMN = 0xB6F5BDB2C66DA2E9                       # four stock scripts have none, and no code names it
SCRIPT_FLAGS = 'Persistent ScriptRPF NoFileReplacement'   # as in ccs_story000_script.meta

# A script's header.
NAME_AT, TYPE_AT, PAGE_COUNT_AT, PAGES_AT = 0x10, 0x18, 0x144, 0x148
SCRIPT_TYPE, FILE_BASE, PAGE_SIZE, PAGE_NAME_AT = 0x6F, 0x50000000, 24, 8

pack.LISTS[LIBRARIES] = pack.ListFormat(0, 4, '<I', 4)


def u32(data, at):
    return struct.unpack_from('<I', data, at)[0]


def libraries_of(script):
    """The names of the libraries a script links to, in the order of its page table; page 0 is the script itself."""
    pages = struct.unpack_from('<Q', script, PAGES_AT)[0] - FILE_BASE
    return [u32(script, pages + page * PAGE_SIZE + PAGE_NAME_AT) for page in range(1, u32(script, PAGE_COUNT_AT))]


def script_row(table, name):
    names = pack.column_index(table, pack.JOAAT_COLUMN)
    return next(r for r in range(table.header.rows) if u32(table.value(r, names), 0) == joaat(name))


def script_member(table, name, script):
    if struct.unpack_from('<H', script, TYPE_AT)[0] != SCRIPT_TYPE or u32(script, NAME_AT) != joaat(name):
        raise SystemExit('that is no script named %s' % name)
    script += bytes(-len(script) % pack.BLOCK)
    made = pack.member(table, script_row(table, DONOR), name, script, len(script), [])
    values, libraries = list(made.values), libraries_of(script)
    values[pack.column_index(table, pack.NAME_COLUMN)] = pack.name_hash(name)
    values[pack.column_index(table, UNKNOWN_COLUMN)] = None
    values[pack.column_index(table, ENCRYPTION_RECORD)] = None
    values[pack.column_index(table, LIBRARIES)] = struct.pack('<II', 0, len(libraries))
    return made._replace(values=values, lists={LIBRARIES: struct.pack('<%dI' % len(libraries), *libraries)})


def script_archive(browser, scripts):
    """scripts: {name: bytes}"""
    table = pack.stock_table(browser, STOCK_SCRIPTS)
    return pack.archive(table, [script_member(table, name, script) for name, script in scripts.items()])


def read_scripts(paths):
    scripts = {}
    for path in paths:
        with open(path, 'rb') as f:
            scripts[os.path.splitext(os.path.basename(path))[0]] = f.read()
    return scripts


def write_pack(name, archive, out):
    folder = os.path.join(out, 'pack', name)
    os.makedirs(os.path.join(folder, 'levels'), exist_ok=True)
    file = name + '_script.rpf'
    with open(os.path.join(folder, 'levels', file), 'wb') as f:
        f.write(archive)
    item = pack.CHANGESET_ITEM.format(name=file, kind='').replace('Persistent', SCRIPT_FLAGS)
    pack.write(os.path.join(folder, 'setup2.xml'), pack.SETUP2.replace(pack.EARLY_GROUP, pack.GROUP).format(new=name))
    pack.write(os.path.join(folder, 'content.xml'), pack.CONTENT.format(new=name))
    pack.write(os.path.join(folder, 'changesets', 'ccs_%s_vehicle.meta' % name), pack.CHANGESET.format(new=name, items=item))
    print('%s: %d bytes' % (file, len(archive)))


def write_list(scripts, out):
    """What each script needs; the game forgets it, and the loader mod (story.rs) tells it again"""
    with open(os.path.join(out, 'scripts.json'), 'w') as f:
        json.dump({'scripts': [{'name': name, 'libraries': libraries_of(script)} for name, script in scripts.items()]}, f, indent=1)


if __name__ == '__main__':
    if len(sys.argv) < 4:
        raise SystemExit(__doc__)
    found = read_scripts(sys.argv[3:])
    write_pack(sys.argv[1], script_archive(rpf9_fs.Browser(), found), sys.argv[2])
    write_list(found, sys.argv[2])
