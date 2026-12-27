"""The Party played through: launch, stages, passed, closed (mission_world.py).

usage: as test_story.py, and MISSION_BIN=vc_the_party.bin MISSION_ASM=vc_the_party.sasm BLIPS_JSON=blips.json python3 test_mission.py"""
import os
os.environ.update(MISSION='vc_the_party', MISSION_NODE='0x5ec70003', MISSION_TITLE='S_LAW_1')
from mission_world import *

SHOP, QUAY, CLUB = (527.259, 14598.253, 3.641), (192.169, 14372.99, 1.343), (534.054, 14253.67, 3.489)
BIKE, THUG, MERCEDES = 0xa31effe428b7274c, 0x3276f5c8fe1c1571, 0xe80fccc0d913ff5f

expect('first Ken\'s scene plays', (until(lambda: W.played, 20), W.played, W.clock), (True, ['law_1a'], (18, 40)))
expect('with Tommy in it, and its set', ([s['bound'] for s in W.scenes.values()][0], W.ipls), ([(joaat('cstommy'), W.PLAYER)], {0x0257782f159db49b}))
expect('after it the way to Rafael\'s is told', (until(lambda: 'LAW1_1' in W.shown, 110), W.shown, W.clock, W.is_black, W.blips), (True, ['S_LAW_1', 'LAW1_1'], (12, 0), False, 1))
expect('Tommy has said his line first', W.played, ['law_1a', 'law_t_suit'])
before, W.seen = W.blips_made, []
for _ in range(int(4500 / FRAME)): play(1); W.seen.append(W.blips)
BLINKS = 4                                            # 2 s of 250 ms on and 250 ms off
expect('its marker blinks, then stays, with the picture of clothes', (W.blips_made - before, min(W.seen), W.seen[-1], set(W.icons)), (BLINKS, 0, 1, {joaat('vc_radar_clothes')}))
G.pos = SHOP; expect('at Rafael\'s he changes, at half past seven', (until(lambda: W.clock == (19, 30), 10), W.is_black, W.blips), (True, True, 0))
expect('the bike comes, he likes it, and the way to the boat is told', (until(lambda: 'LAW1_2' in W.shown, 40), W.played[2:], W.is_black, W.cameras, W.things[W.PLAYER]['frozen']), (True, ['law_r', 'law_t_nice'], False, set(), 0))
bike, thug = W.by_model(BIKE), W.by_model(THUG); expect('the thug has got off it', (bike is not None, W.things[thug]['car']), (True, 0))
W.get_in(W.PLAYER, bike); play(10); expect('taken, its owner shouts', W.played[-1], 'law_t_bike')
until(lambda: W.tasks, 5); expect('and fights', W.tasks, [('fights', thug, W.PLAYER)])
W.put(bike, QUAY); expect('at the quay the scene on the yacht plays, with Tommy in his suit', (until(lambda: W.played[-1] == 'law_1b', 20), [s['bound'] for s in W.scenes.values()][-1], W.clock), (True, [(joaat('cstommy2'), W.PLAYER)], (20, 30)))
expect('then his daughter is to be taken to the club', (until(lambda: 'LAW1_3' in W.shown, 200), W.clock, W.is_black, W.things[W.PLAYER]['car'], W.blips), (True, (4, 35), False, 0, 1))
mercedes = W.by_model(MERCEDES); expect('she stands on the quay beside him', max(abs(a - b) for a, b in zip(W.at(mercedes), W.at(W.PLAYER))) < 3, True)
expect('the biker and Mercedes always look the same: each is made with a look by name, she with that of the scene', W.looks, {THUG: joaat('outfit_01'), MERCEDES: joaat('outfit_00')})
expect('both cutscenes are over and their sets gone', W.ipls, set())
W.tasks.clear(); W.put(W.PLAYER, (189.0, 14392.0, 2.0)); play(3); expect('she follows, and is not to be left', (W.tasks, W.shown[-1]), ([('follows', mercedes, W.PLAYER)], 'NE_LEFT'))
W.put(mercedes, (188.0, 14391.0, 2.0)); W.get_in(W.PLAYER, bike); W.tasks.clear(); W.played.clear(); play(3); expect('she gets in as a passenger', W.tasks, [('gets in', mercedes, bike, 0)])
until(lambda: len(W.played) >= 6, 30); expect('they talk on the way, first of the bike', W.played, ['law_t_like', 'law_t_work', 'law_t_may1', 'law_t_hand', 'law_t_may2', 'law_t_dad'])
if os.environ.get('SHE_DIES'):                       # another run, as a failed mission does not go on
    W.things[mercedes]['dead'] = True; m.failed = []; direct = Alive.direct
    def watched(self, page, at, args, count):
        if self.code is party and at == 0x18d77: m.failed.append(LABELS.get(args[2] & 0xFFFFFFFF))           # the reason is in the second 8 bytes of what it gets
        return direct(self, page, at, args, count)
    Alive.direct = watched; play(3); expect('Mercedes dead: Rockstar\'s failure screen is asked for, with the reason', m.failed[:1], ['LAW1_4'])
    print('ALL AS EXPECTED' if not FAILED else 'FAILED: %d' % len(FAILED)); sys.exit(bool(FAILED))
W.put(bike, CLUB); W.played.clear(); expect('at the club she says goodbye', (until(lambda: is_passed(), 40), W.played), (1, ['law_t_bye', 'law_t_sure', 't_passed']))
REWARD = int(os.environ.get('REWARD', 100))           # what the mission's mission_reward says
WORDS = joaat('vc_mission_passed'); LETTERS = {joaat('vc_letter_' + n): c for n, c in [(str(d), str(d)) for d in range(10)] + [('dollar', '$')]}; EDGES = {joaat('vc_edge_' + n): c for n, c in [(str(d), str(d)) for d in range(10)] + [('dollar', '$')]}
frames = {}
for at, name, spot in W.pictures: frames.setdefault(at, []).append((name, spot))
def read(frame, names): return ''.join(names[n] for n, _ in sorted((p for p in frame if p[0] in names), key=lambda p: p[1][0]))
expect('then MISSION PASSED and the reward are on the screen, every frame for 4 s', ({(frame[0][0], read(frame, EDGES), read(frame, LETTERS)) for frame in frames.values()}, round((max(frames) - min(frames)) / 1000), len(frames) >= 4000 / FRAME - 1), ({(WORDS, '$%d' % REWARD, '$%d' % REWARD)}, 4, True))
frame = frames[min(frames)]; expect('all edges are under all letters', [n in LETTERS for n, _ in frame[1:]], [False] * ((len(frame) - 1) // 2) + [True] * ((len(frame) - 1) // 2))
expect('where the original has them: tops at 45% and 50% of the screen', sorted({round(place[1] - place[3] / 2 + 10 / 2160, 3) for _, _, place in W.pictures}), [0.45, 0.5])
expect('the mission is passed, with nothing left of it on the screen', (W.is_black, W.cameras, W.blips, W.things[W.PLAYER]['frozen'], W.shown[-1]), (False, set(), 0, 0, 'NECLOTH1'))
told.clear(); play(int(6000 / FRAME)); DOLLARS, EXTRA_SUNNY, SUNNY = 0xe9458527, joaat('highpressure'), joaat('sunny')
expect('he is paid the reward, once', m.paid, [(DOLLARS, float(REWARD))])
expect('each cutscene had its weather, and gave it back', W.weathers, [EXTRA_SUNNY, 'as it was', SUNNY, 'as it was'])
expect('and the script is asked to end', told, ['asked to end'])
print('ALL AS EXPECTED' if not FAILED else 'FAILED: %d' % len(FAILED)); sys.exit(bool(FAILED))
