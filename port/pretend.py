"""A made-up player for the tests of what is chosen with buttons: his place, his thumb, his purse and the clock. The script and the libraries are the real ones."""
import os
import re
import struct
import sys
os.chdir(os.path.dirname(os.path.abspath(__file__)))
from alive import *
from rpf9_rename import joaat

SOURCES = ['../stdlib/%s.scr' % n for n in ('common', 'actors', 'scenes', 'buttons', 'shop', 'wardrobe', 'bed')]
NATIVES = {name: int(at, 16) for path in SOURCES for name, at in re.findall(r'^native \S+ (\w+)\(.*\) = (0x\w+);', open(path).read(), re.M)}
NAME_OF = {at: name for name, at in NATIVES.items()}
LEFT, RIGHT, CONFIRM, LEAVE = (joaat('input_' + n) for n in ('move_left_only', 'move_right_only', 'frontend_accept', 'enter'))
COUNT_WALLET, COUNT_BANK, CHARGE, SAVE_NOW, IS_IN_LIST = 0x43f0cd, 0x43e7c9, 0x96d489, 0x66f0c9, 0x2c02f6           # `shared`
FAR_AWAY = 0.0, 14000.0
def bits(value): return struct.unpack('<I', struct.pack('<f', value))[0]


class Game(Alive):
    place, button, wallet, now, counting, done = FAR_AWAY, 0, 0, 1000, False, []
    saves, finished, hour, dressed_at = 0, set(), 12, None
    pictures, icons = False, []                            # whether vc_blips is loaded; the map
    boxes, boxes_made = [], 1                              # the help boxes on the screen
    def natives(self, at, args, count):
        name = NAME_OF.get(at)
        if name == 'IS_CONTROL_PRESSED': return [int(args[1] == self.button)]
        if name == 'GET_ENTITY_COORDS': return [bits(self.place[0]) | bits(self.place[1]) << 32, 0]
        if name == 'PLAYER_PED_ID': return [1, 1]
        if name == 'SHOW_BOX': self.boxes.append(self.boxes_made); self.boxes_made += 1; return [self.boxes[-1]]
        if name == 'REMOVE_OF_SCREEN': self.boxes.remove(args[1]); return []
        if name == 'GET_CLOCK_HOURS': return [self.hour]
        if name == 'SET_CLOCK_TIME': self.hour = args[0]; return []
        if name == 'GET_GAME_TIMER': return [self.now]
        if name == 'HAS_STREAMED_TEXTURE_DICT_LOADED': return [int(self.pictures)]
        if name == 'SET_BLIP_SPRITE': self.icons.append((args[1] & 0xFFFFFFFF, args[2])); return []
        if name == 'REMOVE_BLIP': self.icons.pop(); return []
        if name in ('CREATE_CAM_WITH_PARAMS', 'BLIP_ADD_FOR_COORDS', 'REQUEST_TEXTS'): return [7]
        if name in ('GIVE_WEAPON_TO_PED', 'SET_PED_AMMO_BY_TYPE', 'FREEZE_ENTITY_POSITION', 'MAKE_MESSAGE', 'BEGIN_BLACKOUT', 'END_BLACKOUT'): self.done.append((name, list(args)))
        return [0] * count
    def method(self, at, kind, slot, args, count):
        if self.counting and at == PLAYER: return [PARTS]
        if self.counting and at == PARTS: self.write(args[2], 8, PURSE); return [1]
        if self.counting and at == PURSE: return [1]
        return Alive.method(self, at, kind, slot, args, count)
    def direct(self, page, at, args, count):
        if self.counting and self.code.other(page) is m.code_of(SHARED):
            if at == COUNT_WALLET: return [self.wallet]
            if at == COUNT_BANK: return [0]
            if at == SAVE_NOW: self.saves += 1; return [0] * count
            if at == IS_IN_LIST: return [int(args[1] & 0xFFFFFFFF in self.finished)]
            if at == CHARGE: self.wallet -= args[2]; return [0]
        if self.counting and self.code.other(page) is not c: return [0] * count                          # what draws a box
        return Alive.direct(self, page, at, args, count)


SHARED = next(h for h, n in K.PAGE_NAMES.items() if n == 'shared')
m, c, P = alive(Game)
def call(name, *args):
    m.frame = STACK; m.code, m.next, m.a, m.l, m.depth, m.stack = c, 0, 0, 0, 0, []
    return m.run(c, P[name], list(args))
def classes_of(path):
    found = []
    for line in open(path):
        included, named = re.match(r'include "(.*)";', line), re.match(r'class (\w+) :', line)
        if included: found += classes_of(os.path.join('..', included[1]))
        elif named: found.append(named[1])
    return found
CLASSES = classes_of('../vicecity.scr')


PLAYER, PARTS = m.allocate(16, ROOT), m.allocate(16, ROOT)
PURSE = m.allocate(32, CLASS + (SHARED << 24) + 0x53a9)
DRESSER = m.allocate(80, CLASS + CLASSES.index('Dresser'))
DRESSER_FIELDS = {name: DRESSER + 8 + 8 * i for i, name in enumerate(re.findall(r'^    (?:int|var) (\w+);', re.search(r'class Dresser : object \{(.*?)\n\}', open('../stdlib/clothes.scr').read(), re.S)[1], re.M))}
def dresser(field): return m.read(DRESSER_FIELDS[field], 4)
def let_dress(): m.write(DRESSER_FIELDS['step'], 4, 0)                # what the engine does meanwhile
m.counting = True
FAILED = []
def expect(title, got, wanted):
    if got != wanted: FAILED.append(title)
    print('%s %s%s' % ('ok   ' if got == wanted else 'WRONG', title, '' if got == wanted else ': %s, expected %s' % (got, wanted)))
def told(): return [a[1] & 0xFFFFFFFF for n, a in m.done if n == 'MAKE_MESSAGE'][-1]
def finish():
    print('ALL AS EXPECTED' if not FAILED else 'FAILED: %d' % len(FAILED))
    sys.exit(bool(FAILED))
