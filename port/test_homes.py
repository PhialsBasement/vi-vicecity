"""game/homes.scr with the original's safe house on Washington Street and the bed in the print works: the icon, the door that saves, the bed that has a button. The player is made up.

usage: STORY_BIN=vicecity.bin STORY_ASM=vicecity.sasm STORY_LISTING=story.sasm python3 test_homes.py      (README.md says how to make them)"""
from pretend import *

NODES = {row.split('\t')[0]: int(row.split('\t')[1], 16) for row in open('../missions/nodes.tsv') if row.strip() and row[0] != '#'}
NODE, BED, IS_HIS = 8, 16, 32                          # where the fields of a Home are
AT_THE_DOOR, DOOR_HEIGHT = (520.7, 14928.5), 6.3       # where the original has the tape of 1102 Washington Street; a body's middle, a metre over the ground
IN_THE_STREET = (524.0, 14927.0)
AT_THE_BED, BED_HEIGHT = (-645.0, 15445.5), 6.1        # in the print works
SLEEP = 90                                             # frames: longer than falling asleep and lying there
SAVER = m.allocate(16, ROOT)
HOMES = [call('home_at', k)[0] for k in range(call('home_count')[0])]


def home_of(title):
    home = next(h for h in HOMES if m.read(h + NODE, 4) == NODES[title])
    m.write(home + IS_HIS, 4, 1)
    return home


def frames(home, count, button=0, is_free=1):
    m.button = button
    for _ in range(count): m.now += 33; call('tick_home', home, is_free, SAVER)


HOUSE, WORKS = home_of('P_WASH'), home_of('P_PRNT')
m.pictures, m.place, m.height = True, IN_THE_STREET, DOOR_HEIGHT
frames(HOUSE, 2); expect('a safe house that is his has the tape on the map', m.icons, [(joaat('vc_radar_safehouse'), 1)])
frames(HOUSE, 2, is_free=0); expect('not during a mission', m.icons, [])
m.hour = 12
m.place = AT_THE_DOOR; frames(HOUSE, 2, is_free=0); expect('and he cannot save then', (m.saves, m.hour), (0, 12))
frames(HOUSE, SLEEP); expect('he walks to the door: six hours pass and it saves, without a button', (m.saves, m.hour), (1, 18))
frames(HOUSE, SLEEP); expect('still standing there it does not save again', m.saves, 1)
m.place = IN_THE_STREET; frames(HOUSE, 2); m.place = AT_THE_DOOR; frames(HOUSE, SLEEP); expect('but it does when he comes back', m.saves, 2)
m.icons, m.place, m.height = [], AT_THE_BED, BED_HEIGHT
frames(WORKS, 3); expect('a business has a bed with a button, and no tape', (told(), m.icons, m.saves), (joaat('nesavinghelp'), [], 2))
frames(WORKS, SLEEP, CONFIRM); expect('with the button it saves', m.saves, 3)
finish()
