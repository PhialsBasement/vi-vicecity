"""Which guns stay: bought at Ammu-Nation, or grabbed in the street and then a death or an arrest. The game's inventory is made up here, by files as the real one.

usage: STORY_BIN=vicecity.bin STORY_ASM=vicecity.sasm STORY_LISTING=story.sasm python3 test_owned_guns.py      (README.md says how to make them)"""
import pretend
from pretend import *

pretend.NAME_OF.update({int(at, 16): name for name, at in re.findall(r'^native \S+ (\w+)\(.*\) = (0x\w+);', open('../stdlib/owned_guns.scr').read(), re.M)})
FOR_GOOD, CARRIED, PUT_AWAY = 0x7a78c04d, 0x1d2757a5, 0xb0d77466        # the game's names of the files
COLT, STREET_SMG, STREET_RIFLE, KNIFE = joaat('WEAPONSPEC_PISTOL_MILITARY_DEFAULT'), 0x51, 0x52, 0x53
INVENTORY, CONTAINER = 0xC0000003, (0xAA, 0xBB)
MARKER, BUY = (369.4, 14251.3), CONFIRM
ROCKSTARS_ARREST, ROCKSTARS_DEATH = 0x26a6a2, 0x26ac96
ARREST_IS_FREE, DEATH_IS_FREE = 1 << 7, 1 << 8                         # set while a mission of Rockstar's sees to it itself
before = Game.natives
def natives(self, at, args, count):
    name = pretend.NAME_OF.get(at)
    if name == '_INVENTORY_GET_INVENTORY_ID_FROM_PED': return [INVENTORY]
    if name == '_INVENTORY_FIND_GUID_AT_SLOT': self.write(args[2], 8, CONTAINER[0]); self.write(args[2] + 8, 8, CONTAINER[1]); return [1]
    if name == 'INVENTORY_GET_CHILDREN_IN_SLOT_COUNT': return [len(self.files[args[2] & 0xFFFFFFFF])]
    if name == '_INVENTORY_GET_CHILDREN_IN_SLOT_ITEM':
        number, weapon = self.files[args[2] & 0xFFFFFFFF][args[3]]
        self.write(args[4], 8, number); self.write(args[4] + 8, 8, 0); self.write(args[4] + 0x10, 4, weapon); return [1]
    if name == '_INVENTORY_MOVE_INVENTORY_ITEM':
        number, place, to = self.read(args[1] + 0x14, 8), (self.read(args[1] + 0x24, 8), self.read(args[1] + 0x2c, 8)), self.read(args[1] + 0x34, 4)
        assert place == CONTAINER and self.read(args[1] + 0x38, 8) == 1, 'one item, within the container for weapons'
        self.moves += 1
        gun = self.unfile(number); self.files[to].append(gun); return [1]
    if name == '_REMOVE_WEAPON_FROM_PED_BY_GUID': self.unfile(self.read(args[2], 8)); return [1]
    if name in ('_IS_WEAPON_A_LONGARM', '_IS_WEAPON_A_SHORTARM'): return [int(args[0] & 0xFFFFFFFF != KNIFE and name == '_IS_WEAPON_A_SHORTARM')]
    if name == '_GIVE_WEAPON_TO_PED_WITH_OPTIONS': self.coming = COLT
    return before(self, at, args, count)
def unfile(self, number):
    for guns in self.files.values():
        for gun in guns:
            if gun[0] == number: guns.remove(gun); return gun
def direct(self, page, at, args, count, inherited=Game.direct):
    if at in (ROCKSTARS_ARREST, ROCKSTARS_DEATH): return [0] * count
    return inherited(self, page, at, args, count)
Game.natives, Game.unfile, Game.direct, Game.moves, Game.coming = natives, unfile, direct, 0, 0
def weapons(file): return sorted(weapon for _, weapon in m.files[file])

SHOP = call('make_ammunation')[0]
FEES, EVENT = m.allocate(16, CLASS + CLASSES.index('ViceCityFees')), m.allocate(32, ROOT); m.write(FEES + 0x20, 8, PLAYER)
def frames(count, button=0):
    m.button = button
    for _ in range(count): m.now += 33; call('tick_shop', SHOP, PLAYER, DRESSER)

m.files = {FOR_GOOD: [], CARRIED: [(1, STREET_SMG), (2, KNIFE)], PUT_AWAY: [(3, STREET_RIFLE)]}
m.wallet, m.place = 500, MARKER
frames(3); frames(3, BUY); frames(20); expect('paid for, but the game has not given it yet: nothing is filed', (m.wallet, m.moves), (400, 0))
m.files[CARRIED].append((4, m.coming)); frames(40)
expect('the bought Colt is his for good, filed once', (weapons(FOR_GOOD), m.moves), ([COLT], 1))
expect('the guns from the street are not', (weapons(CARRIED), weapons(PUT_AWAY)), (sorted([STREET_SMG, KNIFE]), [STREET_RIFLE]))

m.write(FEES + 0x30, 4, DEATH_IS_FREE); call('pay_for_death', FEES, EVENT)
expect('a death that a mission sees to takes nothing', (weapons(CARRIED), weapons(PUT_AWAY)), (sorted([STREET_SMG, KNIFE]), [STREET_RIFLE]))
m.write(FEES + 0x30, 4, 0); call('pay_for_death', FEES, EVENT)
expect('a death takes the street guns, carried and put away; the Colt and the knife stay', [weapons(f) for f in (FOR_GOOD, CARRIED, PUT_AWAY)], [[COLT], [KNIFE], []])
m.files[CARRIED] += [(5, STREET_SMG), (6, STREET_RIFLE), (7, STREET_SMG)]; call('pay_for_arrest', FEES, EVENT)
expect('so does an arrest, with several of them', [weapons(f) for f in (FOR_GOOD, CARRIED, PUT_AWAY)], [[COLT], [KNIFE], []])

m.files = {FOR_GOOD: [], CARRIED: [], PUT_AWAY: [(8, COLT)]}; m.wallet = 500; frames(3); frames(3, BUY); frames(40)
expect('a street Colt that was put away, and then paid for: it is his', [weapons(f) for f in (FOR_GOOD, CARRIED, PUT_AWAY)], [[COLT], [], []])
finish()
