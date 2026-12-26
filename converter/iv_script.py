"""Reads a compiled script of GTA IV (.sco) as text: one statement a line, natives by name.

usage: iv_script.py KEY NATIVES SCRIPT.sco        KEY: from iv_key; NATIVES: NativeHashes.h of github.com/Zolika1351/iv-sdk
"""
import re
import struct
import subprocess
import sys

PLAIN, SCRAMBLED, HEADER, ROUNDS, BLOCK = 0x0D726373, 0x0E726373, 24, 16, 16
BINARY = {1: '+', 2: '-', 3: '*', 4: '/', 5: '%', 8: '==', 9: '!=', 10: '>', 11: '>=', 12: '<', 13: '<=', 14: '+', 15: '-', 16: '*', 17: '/', 18: '%',
          20: '==', 21: '!=', 22: '>', 23: '>=', 24: '<', 25: '<=', 31: '&', 32: '|', 33: '^'}
VECTORS = {26: '+', 27: '-', 28: '*', 29: '/'}
JUMP, JUMP_FALSE, JUMP_TRUE, NATIVE, CALL, ENTER, LEAVE, SWITCH, TEXT = 34, 35, 36, 45, 46, 47, 48, 66, 67
SMALL_NUMBERS, SMALL_ZERO = 80, 96                    # from 80 on, an instruction is the number itself plus 96
SIZES = {34: 5, 35: 5, 36: 5, 40: 3, 41: 5, 42: 5, 45: 7, 46: 5, 47: 4, 48: 3, 69: 2, 70: 2, 71: 2, 72: 2}


def unscrambled(data, key):
    """The game's cipher: AES-256-ECB, 16 times over, on whole blocks"""
    whole = len(data) // BLOCK * BLOCK
    for _ in range(ROUNDS):
        done = subprocess.run(['openssl', 'enc', '-d', '-aes-256-ecb', '-nopad', '-K', key.hex()], input=data[:whole], capture_output=True, check=True)
        data = done.stdout + data[whole:]
    return data


class Script:
    def __init__(self, path, key):
        with open(path, 'rb') as f:
            data = f.read()
        magic, code, own, shared, _, _ = struct.unpack_from('<6I', data)
        if magic not in (PLAIN, SCRAMBLED) or HEADER + code + 4 * (own + shared) > len(data):
            raise ValueError('%s is no script' % path)
        parts, at = [], HEADER
        for size in (code, 4 * own, 4 * shared):
            part = data[at:at + size]
            parts.append(unscrambled(part, key) if magic == SCRAMBLED and part else part)
            at += size
        self.code, self.statics = parts[0], struct.unpack('<%di' % own, parts[1])

    def size(self, at):
        op = self.code[at]
        if op == SWITCH:
            return 2 + 8 * self.code[at + 1]
        if op == TEXT:
            return 2 + self.code[at + 1]
        return SIZES.get(op, 1)

    def u32(self, at):
        return struct.unpack_from('<I', self.code, at)[0]

    def instructions(self):
        at = 0
        while at < len(self.code):
            yield at, self.code[at]
            at += self.size(at)


def targets(script):
    calls, jumps = {}, set()
    for at, op in script.instructions():
        if op == CALL:
            calls.setdefault(script.u32(at + 1), None)
        elif op in (JUMP, JUMP_FALSE, JUMP_TRUE):
            jumps.add(script.u32(at + 1))
        elif op == SWITCH:
            jumps |= {script.u32(at + 6 + 8 * k) for k in range(script.code[at + 1])}
    leave = None
    for at, op in script.instructions():
        if op == ENTER:
            leave = at
        elif op == LEAVE and leave is not None:
            calls[leave] = script.code[at + 1], script.code[at + 2]
    return calls, jumps


class Writer:
    def __init__(self, script, natives):
        self.script, self.natives, self.stack, self.out = script, natives, [], []
        self.calls, self.jumps = targets(script)

    def pop(self):
        return self.stack.pop() if self.stack else 'stack'

    def take(self, count):
        return [self.pop() for _ in range(count)][::-1]

    def say(self, text):
        self.out.append('    ' + text)

    def called(self, name, inputs, outputs, note=''):
        text = '%s(%s)%s' % (name, ', '.join(self.take(inputs)), note)
        if not outputs:
            return self.say(text)
        if outputs == 1:
            return self.stack.append(text)
        self.say('results = ' + text)
        self.stack += ['results.%d' % k for k in range(outputs)]

    def simple(self, op):
        if op in BINARY:
            b, a = self.pop(), self.pop()
            self.stack.append('(%s %s %s)' % (a, BINARY[op], b))
        elif op in VECTORS:
            b, a = self.take(3), self.take(3)
            self.stack += ['(%s %s %s)' % (x, VECTORS[op], y) for x, y in zip(a, b)]
        elif op in (6, 7, 19):
            self.stack.append(('!' if op == 6 else '-') + self.pop())
        elif op == 30:
            self.stack += ['-' + v for v in self.take(3)]
        elif op in (37, 38):
            self.stack.append('%s(%s)' % ('float' if op == 37 else 'int', self.pop()))
        elif op == 39:
            self.stack += [self.pop()] * 3
        elif op == 43:
            self.stack.append(self.stack[-1] if self.stack else 'stack')
        elif op == 44:
            text = self.pop()
            if '(' in text:
                self.say(text)
        elif op == 49:
            self.stack.append(self.pop().removeprefix('&'))
        elif op == 50:
            place, value = self.pop(), self.pop()
            self.say('%s = %s' % (place.removeprefix('&'), value))
        elif op == 51:
            value, place = self.pop(), self.pop()
            self.say('%s = %s' % (place.removeprefix('&'), value))
            self.stack.append(place)
        elif op == 52:
            place, count = self.pop(), self.pop()
            self.stack += ['%s.%d' % (place.removeprefix('&'), k) for k in range(int(count) if count.isdigit() else 1)]
        elif op == 53:
            place, count = self.pop(), self.pop()
            values = self.take(int(count) if count.isdigit() else 1)
            self.say('%s = {%s}' % (place.removeprefix('&'), ', '.join(values)))
        elif 54 <= op <= 61:
            self.stack.append('&l%d' % (op - 54))
        elif op in (62, 63, 64):
            self.stack.append('&%s%s' % ({62: 'l', 63: 'own', 64: 'shared'}[op], self.pop()))
        elif op == 65:
            array, size, index = self.pop(), self.pop(), self.pop()
            self.stack.append('&%s[%s%s]' % (array.removeprefix('&'), index, '' if size == '1' else ' * ' + size))
        elif op == 68:
            self.stack.append('""')
        else:
            self.say('op%d' % op)

    def step(self, at, op):
        code = self.script.code
        if at in self.jumps:
            self.out.append('  at_%x:' % at)
        if op >= SMALL_NUMBERS:
            return self.stack.append(str(op - SMALL_ZERO))
        if op == 40:
            return self.stack.append(str(struct.unpack_from('<h', code, at + 1)[0]))
        if op == 41:
            return self.stack.append(str(struct.unpack_from('<i', code, at + 1)[0]))
        if op == 42:
            return self.stack.append('%.7g' % struct.unpack_from('<f', code, at + 1)[0] + ('' if struct.unpack_from('<f', code, at + 1)[0] % 1 else '.0'))
        if op == TEXT:
            return self.stack.append('"%s"' % code[at + 2:at + 1 + code[at + 1]].decode('latin1'))
        if op == JUMP:
            return self.say('goto at_%x' % self.script.u32(at + 1))
        if op in (JUMP_FALSE, JUMP_TRUE):
            return self.say('if %s%s goto at_%x' % ('not ' if op == JUMP_FALSE else '', self.pop(), self.script.u32(at + 1)))
        if op == SWITCH:
            value = self.pop()
            return self.say('switch %s {%s}' % (value, ', '.join('%d: at_%x' % (self.script.u32(at + 2 + 8 * k), self.script.u32(at + 6 + 8 * k)) for k in range(code[at + 1]))))
        if op == NATIVE:
            hashed = self.script.u32(at + 3)
            return self.called(self.natives.get(hashed, 'native_%08x' % hashed), code[at + 1], code[at + 2])
        if op == CALL:
            place = self.script.u32(at + 1)
            inputs, outputs = self.calls.get(place) or (0, 0)
            return self.called('f_%x' % place, inputs, outputs)
        if op == ENTER:
            self.stack = []
            return self.out.append('\nf_%x(%s):    // %d locals' % (at, ', '.join('l%d' % k for k in range(code[at + 1])), struct.unpack_from('<H', code, at + 2)[0]))
        if op == LEAVE:
            return self.say('return ' + ', '.join(self.take(code[at + 2])))
        if op in (69, 70, 71, 72):
            place, value = self.pop(), self.pop()
            return self.say('%s %s %s' % (place.removeprefix('&'), '=' if op in (69, 70) else '+=', value))
        self.simple(op)

    def text(self):
        for at, op in self.script.instructions():
            self.step(at, op)
        return '\n'.join(self.out)


def native_names(path):
    with open(path) as f:
        return {int(number, 16): name for name, number in re.findall(r'NATIVE_(\w+) = (0x[0-9A-Fa-f]+)', f.read())}


if __name__ == '__main__':
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    with open(sys.argv[1], 'rb') as f:
        KEY = f.read(32)
    print(Writer(Script(sys.argv[3], KEY), native_names(sys.argv[2])).text())
