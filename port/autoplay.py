"""Plays any mission by itself, from its launch to its end, as a player who does what the map shows: he goes to the place, gets into the car, beats who is marked. What a mission
wants at a mark is not known here, so he tries one thing after the other until something new happens. SEED: which he tries first.

usage: as test_brawl.py, with MISSION, MISSION_NODE and MISSION_TITLE of the mission; SEED=0 python3 autoplay.py      ends with PASSED, FAILED or STUCK
"""
import os
import random
import sys

import mission_world
from mission_world import *

CHOICE, PATIENCE, LONGEST = random.Random(int(os.environ.get('SEED', 0))), 3, int(os.environ.get('MINUTES', 25)) * 60      # seconds: for one try, and for all
FULL, MOST = 200, 200                                 # health in the simulator
W.blip_list, W.next_blip, W.health, W.wanted, W.looted, W.keys, W.waits_for = {}, 100, {}, 0, set(), False, 0
W.leaving, W.put_back, W.got_out = {}, [], []
W.arrows, W.rolls, W.struck, W.swings = [], [], {}, 0
before = world_natives


def place_in(self, a):
    """The place among a native's arguments: two numbers that hold x, y and z"""
    for lo, hi in zip(a, a[1:]):
        x, y, z = place(lo, hi)
        if 10000 < y < 20000 and abs(x) < 5000 and abs(z) < 500: return x, y, z
    return None


GETTING_OUT = 2000                                    # milliseconds
def is_leaving(n):
    if n in W.leaving and G.now - W.leaving[n][1] >= GETTING_OUT: W.got_out.append((n, G.now)); print('OUT', n); del W.leaving[n]
    return n in W.leaving
def put_back(n): print('PUT BACK', n); W.put_back.append((n, G.now)); W.get_in(n, W.leaving.pop(n)[0])


def natives_of_play(self, at, a, count):
    if at == 0x044be7a0:
        self.write(a[2], 4, bits(0.5)); self.write(a[3], 4, bits(0.25)); W.arrows.append((G.now, place(a[0], a[1]))); return [0]
    if at == 0x044c7440 and a[0] != W.PLAYER:           # getting out takes a while; until then any other order puts him back
        W.leaving[a[0]] = (W.things[a[0]]['car'], G.now); W.get_in(a[0], 0); return []
    if at == 0x044c4990: print('WHO FIGHTS', round((G.now - began) / 1000) if 'began' in globals() else 0, a[0], '->', a[2], 'player' if a[2] == W.PLAYER else '')
    if at == 0x04bf5a80: return [0]                       # IS_PED_ENTERING_TRANSPORT: only for who gets in
    if at == 0x04bf5b00: return [int(is_leaving(a[0]))]   # IS_PED_EXITING_TRANSPORT
    if at in (0x044c56c0, 0x044c5be0, 0x04bfa020) and is_leaving(a[0]): put_back(a[0])
    if at == 0x03c0d110: return [int(a[4] == 4 and G.now - W.struck.get(a[0], -10**9) <= (a[5] & 0xFFFFFFFF))]
    if at == 0x04a933c0: W.rolls.append((a[0], round(floating(a[2]), 1), [round(v, 1) for v in W.at(a[0])])); return []
    if at == 0x044bbfe0:
        W.next_blip += 1; W.blip_list[W.next_blip] = ('place', place_in(self, a)); return [W.next_blip]
    if at == 0x044bc040:
        W.next_blip += 1; W.blip_list[W.next_blip] = ('thing', next((v for v in a if v in W.things), None)); return [W.next_blip]
    if at == 0x044c2080:
        number = a[0] if a[0] in W.blip_list else self.read(a[0], 8) if a[0] > 1 << 20 else 0
        W.blip_list.pop(number, None); return []
    if at == 0x03c0ddb0: return [int(W.things.get(a[0], {}).get('dead', True))]
    if at == 0x03c09f50: return [0 if W.things.get(a[0], {}).get('dead') else W.health.get(a[0], FULL)]
    if at in (0x03c0a3e0, 0x04bcd2c0): return [MOST]
    if at == 0x03c13be0:
        W.health[a[0]] = a[2] & 0xFFFFFFFF
        if W.health[a[0]] == 0 and a[0] in W.things: W.things[a[0]]['dead'] = True
        return []
    if at == 0x04a81600 and a[0] in W.things: W.things[a[0]]['dead'] = True; return []
    if at == 0x03e885a0: return [W.wanted]
    if at == 0x03e91db0: W.wanted = a[2]; return []
    if at == 0x03e83400: W.wanted = 0; return []
    if at == 0x03c0de70: return [int(a[0] in W.looted)]
    if at == 0x04bfa240: W.get_in(a[0], a[2]); return []
    if at == 0x04bcf600: return [int(W.keys)]
    if at == 0x044c56c0: W.put(a[0], place(self.read(a[2] + 8, 8), self.read(a[2] + 16, 8))); return []
    if at in (0x04bc9280, 0x03c12f70, 0x03c13060):
        if at == 0x04bc9280: W.things.pop(self.read(a[0], 8), None)
        return []
    return before(self, at, a, count)


mission_world.world_natives = natives_of_play
m.failed = []; direct = Alive.direct
def watched(self, page, at, args, count):
    if self.code is mission_world.party and at == 0x18d77: m.failed.append(LABELS.get(args[2] & 0xFFFFFFFF, hex(args[2] & 0xFFFFFFFF)))
    return direct(self, page, at, args, count)
Alive.direct = watched


# A car goes the way that its recorded drive has
import numpy
WAYS = {}
def recorded_place(name, seconds):
    if name not in WAYS: WAYS[name] = numpy.load(os.path.join(os.environ['SCENES'], name + '.npz'))['car-0/positions'][:, 0]
    x, y, z = WAYS[name][min(int(seconds * 30), len(WAYS[name]) - 1)]; return float(x), float(y) + 15200, float(z) - 0.7
stands = W.at
def at_or_on_its_way(n):
    for scene in W.scenes.values():
        name = NAMES.get(scene['name'], '')
        if name.startswith('drive_') and scene['began'] and not scene.get('ended') and any(who == n for _, who in scene['bound']): W.things[n]['at'] = recorded_place(name, (G.now - scene['began']) / 1000)
    return stands(n)
W.at = at_or_on_its_way
scene_methods = mission_world.scene_method
def noted_scene_method(at, slot, args):
    if slot == 28: W.scenes[at]['ended'] = True
    if slot == 26:
        for _, who in W.scenes[at]['bound']:
            if is_leaving(who): put_back(who)
    return scene_methods(at, slot, args)
mission_world.scene_method = noted_scene_method


# --- what he can do ---
def my_car(): return W.things[W.PLAYER]['car']
def go(at):
    if my_car(): W.things[my_car()]['at'] = at
    G.pos = at
def cars(): return [n for n, t in W.things.items() if n != W.PLAYER and n in W.cars and not t['dead']]
def reach(target):
    kind, what = target
    if what: go(what if kind == 'place' else W.at(what))
def beside(target):
    kind, what = target
    if what: x, y, z = what if kind == 'place' else W.at(what); go((x + 1.5, y, z))
def on_foot(target): W.get_in(W.PLAYER, 0); reach(target)
def sit(target):
    kind, what = target
    if kind == 'thing' and what in W.things and what in W.cars: W.get_in(W.PLAYER, what)
def beat(target):
    kind, what = target
    if kind == 'thing' and what in W.things: W.things[what]['dead'] = True
def hurt(target):
    kind, what = target
    if kind == 'thing' and what in W.things: W.health[what] = max(10, W.health.get(what, FULL) // 2)
def smash(target):
    kind, what = target
    if kind == 'thing' and what in W.cars:
        for _ in range(8): W.struck[what] = G.now; W.swings += 1; play(12)
def loot(target):
    kind, what = target
    if kind == 'thing': on_foot(target); W.looted.add(what)
def drive_there(target):
    near = [c for c in cars() if c != target[1]]
    if near and not my_car(): W.get_in(W.PLAYER, near[-1])
    reach(target)
def press(target): W.keys = True
def lose_police(target): W.wanted = 0
def wait(target): pass
W.cars = set()
new = W.new
def new_thing(model, at):
    n = new(model, at)
    if mission_world.G.making_car: W.cars.add(n)
    return n
W.new = new_thing; G.making_car = False
natives_with_cars = mission_world.world_natives
def notes_cars(self, at, a, count):
    G.making_car = at == 0x04a80260
    return natives_with_cars(self, at, a, count)
mission_world.world_natives = notes_cars

GENTLE, ROUGH = [reach, beside, sit, drive_there, on_foot, wait, smash], [beat, hurt, loot, press, lose_police]


def seen(): return len(W.shown), len(W.played), tuple(sorted(W.blip_list)), len(W.things), W.is_black
def is_over(): return bool(is_passed() or m.failed or Thread.ended)


def report(how):
    at = '%s after %d s of play' % (how, (G.now - began) / 1000)
    print(at, m.failed[:2]); print('arrows drawn:', len(W.arrows), 'cars that rolled on, metres a second, where:', W.rolls); print('got out:', len(W.got_out), 'put back into the seat:', len(W.put_back)); print('swings:', W.swings); print('texts:', list(dict.fromkeys(W.shown))); print('scenes:', W.played); print('marks:', list(W.blip_list.values()), 'police', W.wanted)
    sys.exit(how != 'PASSED')


began, last = G.now, None
tries = []
while (G.now - began) / 1000 < LONGEST:
    play(int(1000 / FRAME))
    if is_passed(): report('PASSED')
    if m.failed: report('FAILED')
    if W.is_black or any(s['began'] and G.now - s['began'] < LENGTHS.get(s['name'], 0) and NAMES.get(s['name'], '') in W.played[-1:] and s['bound'] for s in W.scenes.values()): continue
    now = seen()
    if now != last: last, tries = now, []
    if not tries:
        tries = [(do, target) for target in list(W.blip_list.values()) or [('none', None)] for do in CHOICE.sample(GENTLE, len(GENTLE)) + CHOICE.sample(ROUGH, len(ROUGH))]
        if CHOICE.random() < 0.5: tries.sort(key=lambda t: t[0] in ROUGH)
    do, target = tries.pop(0)
    W.keys = False; do(target)
    if os.environ.get('TELL'): print('%6.1f' % ((G.now - began) / 1000), do.__name__, target, W.shown[-1:], W.played[-1:])
    play(int(PATIENCE * 1000 / FRAME) - 20)
report('STUCK')
