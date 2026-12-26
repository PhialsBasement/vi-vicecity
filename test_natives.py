"""Tests that a script declares each native as the game has it. usage: test_natives.py SCRIPT.scr...      needs OPENVI

The game crashes if a native returns something and the script does not say so: it has no place to write it.
"""
import os
import re
import sys

DECLARATION = re.compile(r'^native (\S+) (\w+)\((.*?)\) = (0x[0-9a-f]{8});', re.M)
CATALOG = os.path.join(os.environ['OPENVI'], 'tools', 'natives_catalog.tsv')


def catalog():
    """{native: (values it takes, values it returns)}"""
    with open(CATALOG) as f:
        rows = [line.split('\t') for line in f if line.startswith('0x')]
    return {row[0]: tuple(int(n) for n in row[1].split('/')) for row in rows}


def slots(kind):
    """How many 64-bit values a type of the script takes: 'var[2] ped' takes 2"""
    size = re.search(r'\[(\d+)\]', kind)
    return int(size[1]) if size else 0 if kind == 'void' else 1


def problems(path, known):
    with open(path) as f:
        text = f.read()
    declared = DECLARATION.findall(text)
    if len(declared) != len(re.findall(r'^native ', text, re.M)):
        yield 'a declaration that this test cannot read'
    for result, name, arguments, number in declared:
        ours = sum(slots(a) for a in arguments.split(',') if a.strip()), slots(result)
        if number not in known:
            yield '%s: the game has no native %s' % (name, number)
        elif known[number] != ours:
            yield '%s: declared with %d values in and %d out, the game has %d and %d' % (name, *ours, *known[number])


def main(paths):
    known = catalog()
    found = [problem for path in paths for problem in problems(path, known)]
    for problem in found:
        print('FAIL', problem)
    if not found:
        print('PASS every native is declared as the game has it')
    return 1 if found else 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
