"""Back Alley Brawl played through (mission_world.py), then how it fails: PART=run, afraid, lance, left or late; run is the whole of it.
PART=retry STAGE=name tests a translated script that begins as if Retry had brought the player to that stage (the last argument of translate_mission.py).

VERSION=translated tests the one that converter/translate_mission.py makes of the original's script. Where that one does something else than the one made by hand, on purpose, it is
in DIFFERENT below, and each such place prints it.

usage: as test_story.py, and MISSION_BIN=vc_back_alley_brawl.bin MISSION_ASM=vc_back_alley_brawl.sasm BLIPS_JSON=blips.json python3 test_brawl.py"""
import os
os.environ.update(MISSION='vc_back_alley_brawl', MISSION_NODE='0x5ec70004', MISSION_TITLE='S_LAW_2')
import mission_world
from mission_world import *
from rpf9_namehash import name_hash

PART, IS_TRANSLATED = os.environ.get('PART', 'run'), os.environ.get('VERSION') == 'translated'
DIFFERENT = {'armed': 'Lance has a Colt as well, as in the original', 'watched': 'the original looks at nobody for 6 s after the attack begins: the player and Lance are on the run'}
WATCHES_AFTER = 6000 // FRAME                    # frames
def differs(what):
    """Whether the translated version is under test, which does this in another way"""
    if IS_TRANSLATED: print('      differs: ' + DIFFERENT[what])
    return IS_TRANSLATED
def model(name): return int.from_bytes(name_hash(name), 'little')
def here(x, y, z): return x, y + 15200, z - 0.7                        # the original's places in our world
COOK, LANCE, INFERNUS = (model(n) for n in ('s_m_x_aa_kitchenstaffcasual_00', 'cs_jerry_turner', 'infernus2'))
MALIBU, CHEF, CORNER = here(925.599, 453.827, 5.389), here(869.546, -37.984, 4.853), here(838.004, -103.263, 4.918)
CAR_SIDE, SHOP, HOTEL = here(868.855, -116.292, 5.08), here(379.082, -948.858, 4.217), here(671.379, -747.318, 4.727)
CLEAVER, KNIFE, COLT, WHITE = (joaat(n) for n in ('weaponspec_melee_cleaver_01a', 'weaponspec_melee_knife_default', 'weaponspec_pistol_military_default', 'vehiclemod_cmn_mf_premix_white'))
OLD_PAINT = 0x77
W.given, W.goes, W.mods, W.locked, W.shuffles, W.hidden, W.knocked_out, W.looted, W.fighting, W.brave, W.speeds = [], [], [OLD_PAINT], [], [], set(), set(), set(), set(), set(), set()
NEVER_FLEES, SPRINT = 2, 3.0

before = world_natives
def natives_of_brawl(self, at, a, count):
    if at == 0x04bd8d60: (W.brave.add if a[3] else W.brave.discard)(a[0]) if a[2] == NEVER_FLEES else None; return []
    if at == 0x044c56c0: W.speeds.add((a[0], floating(self.read(a[2] + 0x18, 4)))); W.goes.append((a[0], tuple(round(v, 3) for v in place(self.read(a[2] + 8, 8), self.read(a[2] + 16, 8))))); return []
    if at == 0x044bf470: return [int(a[0] in W.fighting)]
    if at == 0x044c4990: W.fighting.add(a[0])
    if at == 0x04bfa240: W.get_in(a[0], a[2]); return []
    if at == 0x044c5be0: W.goes.append((a[0], tuple(round(v, 3) for v in place(a[2], a[3])))); return []
    if at == 0x04bdce60: return [int(a[0] in W.knocked_out)]
    if at == 0x03c0de70: return [int(a[0] in W.looted)]
    if at == 0x04bc9280: W.things.pop(self.read(a[0], 8), None); return []
    if at == 0x044bc040: W.blips += 1; W.blips_made += 1; W.on = a[1]; return [9]
    if at == 0x04a87f20: W.given.append((a[0], a[4] & 0xFFFFFFFF)); return [self.task()]
    if at == 0x04a92ef0: W.locked.append(a[2]); return []
    if at == 0x04a86c40: return [5]
    if at == 0x04a82780: return [W.mods[0]]
    if at == 0x04a8cf40: W.mods.remove(a[2]); return []
    if at == 0x04a7e390: W.mods.append(a[2] & 0xFFFFFFFF); return []
    if at == 0x044c8410: W.shuffles.append((a[0], a[2])); return []
    if at == 0x03c14f80: (W.hidden.discard if a[2] else W.hidden.add)(a[0]); return []
    return before(self, at, a, count)
mission_world.world_natives = natives_of_brawl
def all_of(wanted): return sorted(n for n, t in W.things.items() if t['model'] == wanted)
def spoken(): return [n for n in W.played if n.startswith('law_t_')]
m.failed = []; direct = Alive.direct
def watched(self, page, at, args, count):
    if self.code is mission_world.party and at == 0x18d77: m.failed.append(LABELS.get(args[2] & 0xFFFFFFFF))
    return direct(self, page, at, args, count)
Alive.direct = watched
def end():
    print('ALL AS EXPECTED' if not FAILED else 'FAILED: %d' % len(FAILED)); sys.exit(bool(FAILED))
def shows(label, seconds): return until(lambda: label in W.shown, seconds)

# Retry: how each stage shows that it has begun; what the player sees or hears first
FIRST_SIGNS = {'to_malibu': 'LAW2_6', 'pauls_scene': 'law_2b', 'to_chef': 'LAW2_7', 'meet_chef': 'law_t_look', 'fist_fight': 'fights', 'lances_scene': 'law_2c', 'to_lances_car': 'law_t_way',
               'to_gun_shop': 'law_t_heat', 'gun_shop': 'LAW3_11', 'to_hotel': 'LAW2_10', 'at_hotel': 'law_come'}
IN_CAR = {'to_gun_shop', 'gun_shop', 'to_hotel', 'at_hotel'}
if PART == 'retry':
    STAGE = os.environ['STAGE']; sign = FIRST_SIGNS[STAGE]; signs = lambda: W.shown + W.played + [t[0] for t in W.tasks]
    expect('Retry at %s goes on with %s' % (STAGE, sign), until(lambda: sign in signs(), 40), True)
    before_it = {s for s in FIRST_SIGNS.values()} - {sign}; expect('and with nothing of the other stages', sorted(before_it & set(signs())), [])
    play(2); expect('the picture is bright', W.is_black, False)
    if STAGE in IN_CAR:
        car = all_of(INFERNUS)[0]; expect('he and Lance sit in the car', (W.things[W.PLAYER]['car'], W.things[all_of(LANCE)[0]]['car']), (car, car))
    if STAGE == 'at_hotel': expect('and the mission is passed', until(lambda: is_passed(), 60), True)
    expect('nothing failed', m.failed, []); end()

expect("Ken's scene plays at 18:40, then the way to the Malibu is told, with the clock put back", (shows('LAW2_6', 80), W.played, W.clocks[0], W.clock, W.is_black), (True, ['law_2a'], (18, 40), (12, 0), False))
play(5); G.pos = MALIBU; expect("at the Malibu Kent Paul's scene plays, at the hour that it is", (until(lambda: 'law_2b' in W.played, 20), W.clock), (True, (12, 0)))
expect('then the chef is to be found', (shows('LAW2_7', 100), W.is_black, W.cameras, W.blips), (True, False, set(), 1))
play(20); expect('nobody is made while he is far away', all_of(COOK), [])
G.pos = (CHEF[0] + 60, CHEF[1], CHEF[2]); play(40); chef = all_of(COOK)[0]
expect('from nearer by he is there and on the phone', W.played[-1], 'law_talk')
expect('the scene has him in his role', [s['bound'] for s in W.scenes.values()][-2], [(joaat('chef'), chef)])
G.now += 9100; play(4); G.now += 9100; play(4); expect('his call goes on', [n for n in W.played if n == 'law_talk'], ['law_talk'] * 3)

G.pos = (CHEF[0] + 14, CHEF[1], CHEF[2]); expect('seen, he puts it away, and they have words', (until(lambda: len(spoken()) == 3, 20), W.played[-4:]), (True, ['law_out', 'law_t_look', 'law_t_talk', 'law_t_make']))
expect('then he fights, and is on the map', (until(lambda: W.tasks, 10), W.tasks, W.on, W.cameras), (True, [('fights', chef, W.PLAYER)], chef, set()))
if PART == 'afraid':
    play(80); G.pos = (CHEF[0] + 21, CHEF[1], CHEF[2]); play(3); expect('who runs from him has failed', m.failed[:1], ['NE_FIGHT']); end()
play(80); expect('near him nothing fails', m.failed, [])
W.knocked_out.add(chef); expect('knocked out with bare hands, he is to be searched, and his body is on the map', (shows('LAW2_11', 5), W.blips, W.on), (True, 1, chef))
G.pos = CHEF; play(40); expect('standing beside him is not enough', 'LAW2_12' in W.shown, False)
W.looted.add(chef); expect('looted: he is told of the phone', (shows('LAW2_12', 3), W.blips), (True, 0))

expect('Lance has his scene', until(lambda: W.played[-1] == 'law_2c', 20), True); play(5)
cooks, lance, car = [n for n in all_of(COOK) if n != chef], all_of(LANCE)[0], all_of(INFERNUS)[0]
expect('three more cooks, each with his own look; none of them, nor Lance, is seen while it plays', (len(cooks), {*cooks, lance} <= W.hidden), (3, True))
expect('the Infernus is white', W.mods, [WHITE])
expect('"This way!"', (until(lambda: W.played[-1] == 'law_t_way', 60), W.hidden), (True, set()))
expect('all are armed as in the original', sorted(W.given), sorted([(W.PLAYER, COLT), (cooks[0], CLEAVER), (cooks[1], KNIFE), (cooks[2], CLEAVER)] + ([(lance, COLT)] if differs('armed') else [])))
play(20); expect("after Lance's scene the player holds the Colt", hex(W.in_hand), hex(COLT))
expect('and Lance runs to the corner', W.goes[-1], (lance, tuple(round(v, 3) for v in CORNER)))
W.tasks.clear(); play(40); expect('the cooks attack', sorted(W.tasks), sorted(('fights', c, W.PLAYER) for c in cooks))
expect('and no gun scares them off', set(cooks) <= W.brave, True); expect('Lance runs', W.speeds, {(lance, SPRINT)})
expect('Lance and his car are on the map, and it is locked', (W.blips, W.locked[-1], W.things[car]['frozen']), (2, 1, 1))
if PART == 'lance':
    if differs('watched'): play(WATCHES_AFTER)
    W.things[lance]['dead'] = True; play(3); expect('Lance dead: failed', m.failed[:1], ['COK2_26']); end()
if PART == 'late':
    LANCE_IS_LATE = 60                                # seconds, as in the script
    play(int((LANCE_IS_LATE - 10) * 1000 / FRAME)); expect('10 s before the minute is over he is still on his way', W.things[lance]['car'], 0)
    play(int(12 * 1000 / FRAME)); expect('held up for a minute, he sits in the car all the same', (W.things[lance]['car'], 'NE_IN_CAR' in W.shown, m.failed), (car, True, [])); end()
W.fighting.clear(); W.tasks.clear(); play(45); expect('cooks who stop are sent at him again', sorted(W.tasks), sorted(('fights', c, W.PLAYER) for c in cooks))
if differs('watched'): play(WATCHES_AFTER)
W.put(lance, CORNER); play(3); expect('from the corner he runs to the car', W.goes[-1], (lance, tuple(round(v, 3) for v in here(867.269, -115.923, 5.519))))
W.put(lance, here(866, -113, 5)); W.tasks.clear(); play(3); expect('and gets in as a passenger', W.tasks, [('gets in', lance, car, 0)])
play(3); expect('then the player is to get in, and the car is open', ('NE_IN_CAR' in W.shown, W.locked[-1]), (True, 0))
G.pos = CAR_SIDE; play(3); expect('beside it, it opens', (W.locked[-1], W.things[car]['frozen']), (0, 0))
W.get_in(W.PLAYER, car); play(3); expect('in it: it is off the map, and he is told nothing', (W.blips, W.shown[-1]), (0, 'NE_IN_CAR'))
W.get_in(W.PLAYER, 0); play(3); expect('out again before a word was said: back in, with the car on the map', (W.shown[-1], W.on, W.blips), ('IN_VEH', car, 1))
play(100); expect('and Lance says nothing to an empty seat', spoken()[-1], 'law_t_way')
W.get_in(W.PLAYER, car); play(1); expect('in: gone from the map in the very next frame', W.blips, 0)
expect('on the way they talk, and the shop is told', (shows('LAW2_15', 20), spoken()[-2:], W.blips), (True, ['law_t_heat', 'law_t_shop'], 1))
expect('its icon is that of weapons', W.icons[-1], joaat('vc_radar_weapons'))
for _ in range(3):
    W.get_in(W.PLAYER, 0); play(1); W.get_in(W.PLAYER, car); play(1)
expect('in and out of it six times: still one thing on the map, the shop', (W.blips, W.shown[-1]), (1, 'LAW2_15'))
W.get_in(W.PLAYER, 0); play(3); expect('out of the car: back in, and the car is on the map', (W.shown[-1], W.on, W.blips), ('IN_VEH', car, 1))
W.get_in(W.PLAYER, car); play(3); expect('in again: the shop is told once more', (W.shown[-1], W.blips), ('LAW2_15', 1))
if PART == 'left':
    W.get_in(lance, 0); W.tasks.clear(); play(3); expect('Lance out of the car: he gets in again, and nothing fails', (W.tasks, W.things[lance]['car'], m.failed), ([('gets in', lance, car, 0)], car, []))
    W.things[lance]['dead'] = True; play(3); expect('dead in it: failed', m.failed[:1], ['COK2_26']); end()

W.shown.clear(); W.put(car, SHOP); began = G.now; expect('at the shop its six texts, 3.5 s each', (shows('LAW2_10', 40), W.shown), (True, ['LAW3_11', 'LAW3_12', 'LAW3_13', 'LAW3_14', 'HELP46', 'HELP47', 'LAW2_10']))
expect('that takes 21 s and the fades', 21 <= (G.now - began) / 1000 <= 24, True)
expect('then he is free to drive', (W.is_black, W.cameras, W.things[car]['frozen'], W.blips), (False, set(), 0, 1))
W.put(car, HOTEL); W.played.clear(); expect('at the hotel the car comes as recorded, he gets out, Lance slides over and drives off', (until(lambda: is_passed(), 60), W.played, W.shuffles), (True, ['law_come', 'law_t_watch', 'law_go', 't_passed'], [(lance, car)]))
expect('Lance is gone, and the player is out', (all_of(LANCE), W.things[W.PLAYER]['car']), ([], 0))
expect('nothing of the mission is left on the screen', (W.is_black, W.cameras, W.blips, W.things[W.PLAYER]['frozen'], W.ipls), (False, set(), 0, 0, set()))
expect('nothing failed on the way', m.failed, [])
play(int(6000 / FRAME)); expect('he is paid $200, once', m.paid, [(0xe9458527, 200.0)])
end()
