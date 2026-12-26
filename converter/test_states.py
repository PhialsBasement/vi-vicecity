"""Tests that the story script names every state of the city as the pack does. usage: test_states.py"""
import os
import re

import build_map_pack as build

PACK = 'vicecity_map'


def main():
    with open(os.path.join(build.HERE, '..', 'vicecity.scr')) as f:
        in_script = {int(value, 16) for value in re.findall(r'const var \w+ = (0x[0-9a-f]{16});', f.read())}
    good = True
    for state in sorted(set(build.read_states().values())):
        name = int.from_bytes(build.name_hash('%s_%s' % (PACK, state)), 'little')
        good &= name in in_script
        print('PASS' if name in in_script else 'FAIL', 'the script has the name of', state, hex(name))
    return 0 if good else 1


if __name__ == '__main__':
    raise SystemExit(main())
