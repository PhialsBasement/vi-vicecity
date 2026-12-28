"""The weapon wheel with every gun that the player owns: the game's two screens, made by its own code, with our conditions; then the choice of a gun.

usage: STORY_BIN=vicecity.bin STORY_ASM=vicecity.sasm STORY_LISTING=story.sasm python3 test_gunwheel.py      (README.md says how to make them)"""
import pretend
from pretend import *

GAMEMODES = next(h for h, n in K.PAGE_NAMES.items() if n == 'gamemodes')
WHEELS = {name: int(at, 16) for name, at in re.findall(r'^native \S+ (\w+)\(.*\) = (0x\w+);', open('../stdlib/gunwheel.scr').read(), re.M)}
pretend.NAME_OF.update({at: name for name, at in WHEELS.items()})
pretend.NAME_OF.update({at: name for name, at in re.findall(r'^native \S+ (IS_PED_SITTING\w+)\(.*\) = (0x\w+);', open('../stdlib/actors.scr').read(), re.M) for at in [int(at, 16)]})
MAKE_PLAIN, MAKE_TRUNK, REFRESH, FIND_PART, PART_DATA = 0x203040, 0x1b3469, 0x23a7f7, 0x4bfedf, 0x4cd5a7
HAS_SLOT, GUN_OF_SLOT = 0x1567bd, 0x1566fe
WHEEL_BUTTON, OPEN = 0x047008ed, 4
COLT, MAC, NO_GUN = 0x1111, 0x2222, 0
COLT_NUMBER, MAC_NUMBER = (0xc017, 1), (0x3ac, 2)
old_natives, old_direct = Game.natives, Game.direct
def natives(self, at, args, count):
    name = pretend.NAME_OF.get(at)
    if name == 'IS_PED_SITTING_IN_ANY_VEHICLE': return [int(self.driving)]
    if name == 'GET_CURRENT_PED_WEAPON': self.write(args[2], 4, self.in_hand); return [1]
    if name == '_CAN_PED_EQUIP_WEAPON_GUID': return [int((self.read(args[2], 8), self.read(args[2] + 8, 8)) in self.carried)]
    if name == 'SET_CURRENT_PED_WEAPON_BY_GUID': self.drawn.append((self.read(args[2], 8), self.read(args[2] + 8, 8))); return []
    return old_natives(self, at, args, count)
def dictionary(at, args): return [int(args[1] < 2)] if at == HAS_SLOT else [args[1]]
def direct(self, page, at, args, count):
    owner = self.code.other(page)
    if owner is m.code_of(GAMEMODES) and at == REFRESH: self.refreshed += 1; return []
    if owner is m.code_of(GAMEMODES) and at in (HAS_SLOT, GUN_OF_SLOT): return dictionary(at, args)
    if owner is m.code_of(SHARED) and at == FIND_PART: self.write(args[2], 8, LIST); return [1]
    if owner is m.code_of(SHARED) and at == PART_DATA: return [LIST]
    return Alive.direct(self, page, at, args, count) if owner is m.code_of(GAMEMODES) else old_direct(self, page, at, args, count)
Game.natives, Game.direct = natives, direct
Game.driving, Game.in_hand, Game.carried, Game.drawn, Game.refreshed = False, NO_GUN, set(), [], 0

def of_library(start, *args):
    code = m.code_of(GAMEMODES); m.frame, m.code, m.next, m.a, m.l, m.depth, m.stack = STACK, code, 0, 0, 0, 0, []
    return m.run(code, start, list(args))[0]
m.counting = False
SCOPE = m.allocate(16, ROOT); m.write(SCOPE + 8, 8, m.allocate(16, ROOT)); m.write(m.read(SCOPE + 8, 8) + 0x10, 1, 1)
PLAIN, TRUNK = of_library(MAKE_PLAIN, SCOPE, *[0] * 10), of_library(MAKE_TRUNK, SCOPE, *[0] * 10)
m.counting = True

def may_open(screen):
    """What the parts of a screen that wait for the wheel's button answer"""
    parts = m.read(m.read(screen + 0x10, 8) + 8, 8)
    waiting = [m.read(m.element(m.read(parts + 8, 8), k), 8) for k in range(m.read(parts + 0x10, 4))]
    return [m.invoke(m.read(p + 0x30, 8), [], 1)[0] & 1 for p in waiting if m.slot(p) == GATE and m.read(p + 0x20, 4) == WHEEL_BUTTON]
GATE = CLASS + (SHARED << 24) + 0x5fdb
expect('without us and without a car only the plain wheel opens', (may_open(PLAIN), may_open(TRUNK)), ([1], [0]))
WHEEL = call('make_gun_wheel', PLAIN, TRUNK)[0]
expect('on foot the one with all guns opens, and only that', (may_open(PLAIN), may_open(TRUNK)), ([0], [1]))
m.driving = True; expect('in a car the plain one', (may_open(PLAIN), may_open(TRUNK)), ([1], [0])); m.driving = False

# The list of the open wheel: two guns, by slot
LIST, SLOTS, GUNS = m.allocate(16, ROOT), m.allocate(16, ROOT), m.allocate(16, ROOT)
ROWS = m.allocate(16, ROOT); PART_LISTS = m.allocate(16, ROOT)
for number, (kind, own) in enumerate((((COLT, COLT_NUMBER)), ((MAC, MAC_NUMBER)))):
    row = m.element(ROWS, number); m.write(row + 8, 8, own[0]); m.write(row + 0x10, 8, own[1]); m.write(row + 0x1c, 4, kind)
m.write(GUNS + 0x10, 8, ROWS); m.write(GUNS + 0x18, 4, 2); m.write(LIST + 0x40, 8, SLOTS); m.write(LIST + 0x58, 8, GUNS)
def wheel_is(state): m.write(TRUNK + 0x20, 4, state); m.write(TRUNK + 0xe0, 8, PART_LISTS if state else 0)
def point_at(slot): m.write(LIST + 0x48, 4, slot & 0xFFFFFFFF)
def frames(count):
    for _ in range(count): m.now += 33; call('tick_gun_wheel', WHEEL)

frames(3); expect('while it is shut nothing happens', (m.refreshed, m.drawn), (0, []))
wheel_is(OPEN); point_at(1); frames(5); expect('open: the guns put away are listed, asked for once', (m.read(LIST + 0x71, 1), m.refreshed), (1, 1))
m.in_hand = COLT; wheel_is(0); frames(20); expect('a gun that is not on him yet is not drawn', m.drawn, [])
m.carried = {COLT_NUMBER, MAC_NUMBER}; frames(3); expect('once it is on him it is, that very one', m.drawn, [MAC_NUMBER])
m.in_hand = MAC; frames(60); expect('and not again', m.drawn, [MAC_NUMBER])
m.in_hand = NO_GUN; frames(60); expect('he may put it away afterwards', m.drawn, [MAC_NUMBER])
wheel_is(OPEN); point_at(0); frames(2); m.in_hand = COLT; wheel_is(0); frames(60); expect('what the game draws itself is left to it', m.drawn, [MAC_NUMBER])
wheel_is(OPEN); point_at(0); frames(2); point_at(6); frames(2); m.in_hand = MAC; wheel_is(0); frames(60); expect('moved on to a throwable: no gun', m.drawn, [MAC_NUMBER])
wheel_is(OPEN); point_at(-1); frames(2); wheel_is(0); frames(60); expect('nothing chosen: no gun', m.drawn, [MAC_NUMBER])
finish()
