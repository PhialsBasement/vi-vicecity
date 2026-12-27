"""What a death and an arrest cost: our two methods, and Rockstar's own as the control, on the libraries' real code with a purse that is counted here.

usage: STORY_BIN=vicecity.bin STORY_ASM=vicecity.sasm STORY_LISTING=story.sasm python3 test_fees.py      (README.md says how to make them)"""
import os
import re
import sys
os.chdir(os.path.dirname(os.path.abspath(__file__)))
from alive import *

PLAYER_PED_ID, DOES_ENTITY_EXIST = 0x04504480, 0x03c07510
WALLET_ACCOUNT, BANK_ACCOUNT = 0xe4df46d5, 0x59f0b5b9
COUNT_WALLET, COUNT_BANK, CHARGE = 0x43f0cd, 0x43e7c9, 0x96d489           # `shared`: the game's calls on money
STATISTIC, CLEAR_WANTED, LOSE_THINGS = 0x5640b, 0x4f79c9, 0x730c31        # `shared`: what else follows, noted only
ROCKSTARS_ARREST, ROCKSTARS_DEATH, DISCOUNT = 0x26a6a2, 0x26ac96, 0x43e55e
ARREST_SLOT, DEATH_SLOT = 7, 8
FREE = 1 << 7 | 1 << 8                                                    # flags at 0x30, by which Rockstar's missions switch both fees off
OTHER_DEATH, KILLED_BY_POLICE = 0, 2                                      # causes, in the event at 0x38


class Game(Alive):
    wallet = bank = 0
    counting = False                          # not while the libraries fill their statics
    def natives(self, at, args, count):
        if at == PLAYER_PED_ID: return [1, 1]
        if at == DOES_ENTITY_EXIST: return [1]
        return [0] * count
    def method(self, at, kind, slot, args, count):
        if not self.counting: return Alive.method(self, at, kind, slot, args, count)
        if at == PLAYER: return [PARTS]
        if at == PARTS: self.write(args[2], 8, PART_OF_CLASS[args[1]]); return [1]
        if at in PART_OF_CLASS.values(): return [1]
        if at == STATE: return [0]
        return Alive.method(self, at, kind, slot, args, count)
    def direct(self, page, at, args, count):
        if not self.counting or self.code.other(page) is not lib('shared'): return Alive.direct(self, page, at, args, count)
        if at == COUNT_WALLET: return [self.wallet]
        if at == COUNT_BANK: return [self.bank]
        if at == CHARGE: self.take_from(args[10], args[2]); return [0]
        if at in (STATISTIC, CLEAR_WANTED, LOSE_THINGS, DISCOUNT): self.followed.append(at); return [0] * count
        return Alive.direct(self, page, at, args, count)
    def take_from(self, account, dollars):
        if account == WALLET_ACCOUNT: self.wallet -= dollars
        elif account == BANK_ACCOUNT: self.bank -= dollars
        else: raise Unknown('account %x' % account)


m, c, P = alive(Game)
def owner(name): return next(h for h, n in K.PAGE_NAMES.items() if n == name)
def lib(name): return m.code_of(owner(name))
def number(name, index): return CLASS + (owner(name) << 24) + index

def classes_of(path):
    """Our classes in the order the compiler numbers them"""
    found = []
    for line in open(path):
        included, named = re.match(r'include "(.*)";', line), re.match(r'class (\w+) :', line)
        if included: found += classes_of(os.path.join('..', included[1]))
        elif named: found.append(named[1])
    return found


PLAYER, PARTS, STATE = (m.allocate(16, ROOT) for _ in range(3))
PART_OF_CLASS = {kind: m.allocate(32, kind) for kind in (number('shared', 0x53a9), number('shared', 0x5cb9))}      # his money, and what he carries
OURS = CLASS + classes_of('../vicecity.scr').index('ViceCityFees')
ROCKSTARS = number('gamemodes', 0x13fb)
m.counting = True


def purse_after(fee_class, slot, stars=0, cause=OTHER_DEATH, wallet=0, bank=0, flags=0):
    """(wallet, bank) in dollars once the player was arrested or killed"""
    fees, event = m.allocate(0x70, fee_class), m.allocate(0xC0, ROOT)
    m.write(fees + 0x20, 8, PLAYER); m.write(fees + 0x28, 8, STATE); m.write(fees + 0x30, 4, flags); m.write(fees + 0x50, 1, 1)
    m.write(event + 0x38, 4, cause); m.write(event + 0x44, 4, stars)
    m.wallet, m.bank, m.followed = wallet, bank, []
    m.frame = STACK; m.code, m.next, m.a, m.l, m.depth, m.stack = c, 0, 0, 0, 0, []
    code, cls, _ = m.record(fee_class); page, start = cls.methods[slot]
    m.run(code.other(page), start, [fees, event])
    m.flags_kept = m.read(fees + 0x30, 4) == flags
    return m.wallet, m.bank


FAILED = []
def expect(title, got, wanted):
    if got != wanted: FAILED.append(title)
    print('%s %s: %s%s' % ('ok   ' if got == wanted else 'WRONG', title, got, '' if got == wanted else ', expected %s' % (wanted,)))


# The control: Rockstar's rule empties the wallet and takes 1.25% of a bank below $50,000. If this is not seen, the purse here proves nothing.
expect("Rockstar's arrest, $5,000 and $10,000", purse_after(ROCKSTARS, ARREST_SLOT, 1, wallet=5000, bank=10000), (0, 9875))
expect("Rockstar's death by the police, $5,000 and $10,000", purse_after(ROCKSTARS, DEATH_SLOT, 1, KILLED_BY_POLICE, 5000, 10000), (0, 9875))
rockstars_follow = m.followed

VICE_CITYS_BAIL = {0: 100, 1: 100, 2: 200, 3: 400, 4: 600, 5: 900, 6: 1500}                       # stars: dollars
for stars, bail in VICE_CITYS_BAIL.items():
    expect('arrest with %d stars costs $%d' % (stars, bail), purse_after(OURS, ARREST_SLOT, stars, wallet=5000, bank=10000), (5000 - bail, 10000))
expect('things are lost and the police calmed after an arrest', (LOSE_THINGS in m.followed, CLEAR_WANTED in m.followed), (True, True))
expect('a fall costs $100', purse_after(OURS, DEATH_SLOT, wallet=5000), (4900, 0))
expect('nothing is lost with it, the police are calmed', (LOSE_THINGS in m.followed, CLEAR_WANTED in m.followed), (False, True))
expect('death by the police costs $100 too', purse_after(OURS, DEATH_SLOT, 6, KILLED_BY_POLICE, 5000), (4900, 0))
expect("what follows it is as in Rockstar's", [f for f in m.followed if f in (LOSE_THINGS, CLEAR_WANTED)], [f for f in rockstars_follow if f in (LOSE_THINGS, CLEAR_WANTED)])
expect('$30 in the wallet: the rest of $100 comes from the bank', purse_after(OURS, DEATH_SLOT, wallet=30, bank=500), (0, 430))
expect('all money in the bank', purse_after(OURS, DEATH_SLOT, bank=500), (0, 400))
expect('$40 in all: nothing below $0', purse_after(OURS, ARREST_SLOT, 6, wallet=30, bank=10), (0, 0))
expect('where Rockstar makes an arrest free, it is', purse_after(OURS, ARREST_SLOT, 6, wallet=5000, flags=FREE), (5000, 0))
expect('and a death', purse_after(OURS, DEATH_SLOT, wallet=5000, flags=FREE), (5000, 0))
expect('the flags are as before', m.flags_kept, True)
purse_after(OURS, DEATH_SLOT, wallet=5000); expect('also after a paid death', m.flags_kept, True)
expect('no money: free', purse_after(OURS, DEATH_SLOT), (0, 0))
print('ALL AS EXPECTED' if not FAILED else 'FAILED: %d' % len(FAILED))
sys.exit(bool(FAILED))
