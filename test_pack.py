"""Checks of a pack made by build_pack.py. usage: test_pack.py NAME OUT SCRIPT.bin..."""
import json
import os
import struct
import sys

import build_pack
from build_pack import pack
from rpf9_namehash import name_hash
from rpf9_rename import joaat
from test_interior_pack import check, loaded_by_game
from test_layout_pack import lists_astray, read_archive

SCRIPT_RESOURCE_VERSION = 89


def check_script(table, name, script, member):
    content, system_size, row = member
    print(name)
    ok = check('it is the script, filled up with zeros', content == script + bytes(len(content) - len(script)), '%d bytes' % len(content))
    ok &= check('stored as a script', table.location(row).resource_version == SCRIPT_RESOURCE_VERSION)
    short_name = struct.unpack('<I', table.value(row, pack.column_index(table, pack.JOAAT_COLUMN)))[0]
    ok &= check('its 32-bit name is the one in its header', short_name == joaat(name) == build_pack.u32(script, build_pack.NAME_AT), hex(short_name))
    libraries = struct.pack('<%dI' % len(build_pack.libraries_of(script)), *build_pack.libraries_of(script))
    listed = pack.list_bytes(table, row, pack.column_index(table, build_pack.LIBRARIES))
    ok &= check('the libraries it links to are listed', listed == libraries, '%d of them' % (len(listed) // 4))
    ok &= check('nothing says it is encrypted', table.value(row, pack.column_index(table, build_pack.ENCRYPTION_RECORD)) is None)
    return ok


def main(name, out, *script_paths):
    folder, scripts = os.path.join(out, 'pack', name), build_pack.read_scripts(script_paths)
    table_bytes, table, members = read_archive(folder, name + '_script.rpf')
    accepted, after = loaded_by_game(table_bytes)
    ok = check("the game's table loader accepts the archive", accepted)
    ok &= check('and leaves every byte as written', after == table_bytes)
    ok &= check('it holds the scripts, by their 64-bit names', set(members) == {name_hash(n) for n in scripts}, sorted(scripts))
    short_names = [build_pack.u32(table.value(row, pack.column_index(table, pack.JOAAT_COLUMN)), 0) for row in range(table.header.rows)]
    ok &= check('in the order in which the game searches', short_names == sorted(short_names))
    ok &= check('every list is in the same part of the table as its value', not lists_astray(table))
    for script_name, script in scripts.items():
        ok &= check_script(table, script_name, script, members[name_hash(script_name)])
    with open(os.path.join(folder, 'changesets', 'ccs_%s_vehicle.meta' % name), encoding='utf-8') as f:
        ok &= check('the pack mounts it as scripts', '<flags>%s</flags>' % build_pack.SCRIPT_FLAGS in f.read())
    with open(os.path.join(out, 'scripts.json'), encoding='utf-8') as f:
        listed = {script['name']: script['libraries'] for script in json.load(f)['scripts']}
    ok &= check('scripts.json has the libraries of every script', listed == {n: build_pack.libraries_of(s) for n, s in scripts.items()}, {n: len(l) for n, l in listed.items()})
    print('ALL OK' if ok else 'FAILED')
    return 0 if ok else 1


if __name__ == '__main__':
    if len(sys.argv) < 4:
        raise SystemExit(__doc__)
    raise SystemExit(main(*sys.argv[1:]))
