"""Tests the city's traffic lights as the game will find them. usage: test_signals.py TYPES.ztyp      from build_map_pack"""
import json
import sys

import build_map_pack as build
import map_signals
import rpf9_fs

HEADS, LIGHTS, FOR_CARS = '0xee0ac1cd', '0x27922c43', '0x695f8b79'
COLOUR_OF = {'0x353cb072': map_signals.RED, '0xc152eeaf': map_signals.AMBER, '0x4d1f9a41': map_signals.GREEN}      # what a head calls a light: its colour
CLASS, FLAGS, OF_A_THING = '0x7d164a8', 'flags', '0x7cd164e4'            # its class as rpf9_fs names it: the game updates no other, so no lamp goes out
GLASS_RADIUS = 0.15                                                  # metres


def check(what, good):
    print('PASS' if good else 'FAIL', what)
    return good


def colours_match(extensions):
    lights = {light['0xca4ba271']: tuple(light['0x5bdc13e3']) for light in extensions[LIGHTS]['0x10579df2']}
    return all(lights.get(state['0xca4ba271']) == COLOUR_OF[state['0x2cc2729b']] for head in extensions[HEADS]['0xc0dafad'] for state in head['0xe504a854'])


def glasses_match(extensions, heads):
    lights = {(light['0xca4ba271']): light for light in extensions[LIGHTS]['0x10579df2']}
    for number, head in enumerate(heads):
        for colour, place in ((map_signals.RED, head.red), (map_signals.AMBER, head.amber), (map_signals.GREEN, head.green)):
            light = lights[hex(map_signals.NAMES[colour][number])]
            glass = [a + b for a, b in zip(light['0x30eca388'], light['0x39a625e4'])]
            in_front = (light['0x30eca388'][1] - place[1]) * head.faces > 0
            if max(abs(a - b) for a, b in zip(glass, place)) > GLASS_RADIUS or round(light['direction'][1]) != head.faces or not in_front:
                return False
    return True


def main(path):
    with open(rpf9_fs.PSO_NAMES) as f:
        names = json.load(f)
    with open(path, 'rb') as f:
        data = f.read()
    definitions = rpf9_fs.decode_json(data, names, len(data))['Archetypes']
    models = [{e['_type']: e for e in model['0xf17e7f28']} for model in definitions]
    results = [
        check('the file has the city\'s %d models of traffic lights and no other' % len(models), len(models) == len(map_signals.SIGNALS)),
        check('each is a thing of its own, as the game\'s are, not a part of the city', all(d[CLASS] == OF_A_THING and d[FLAGS] == build.THING_FLAGS for d in definitions)),
        check('each has two heads for cars', all([h['0xc0b5d37c'] for h in m[HEADS]['0xc0dafad']] == [FOR_CARS] * 2 for m in models)),
        check('each head\'s red, amber and green are lights of that colour', all(map(colours_match, models))),
        check('each light is before its glass and shines away from it', all(glasses_match(m, heads) for m, heads in zip(models, map_signals.SIGNALS.values())))]
    return 0 if all(results) else 1


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    raise SystemExit(main(sys.argv[1]))
