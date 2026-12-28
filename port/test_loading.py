"""game/loading.scr: where a loaded save goes on. The save's list of finished nodes is laid out as the game's own reading does it; the place of the save is made up.

usage: STORY_BIN=vicecity.bin STORY_ASM=vicecity.sasm STORY_LISTING=story.sasm python3 test_loading.py      (README.md says how to make them)"""
from pretend import *

STATICS = statics(c, '../vicecity.scr')
NODES = {row.split('\t')[0]: int(row.split('\t')[1], 16) for row in open('../missions/nodes.tsv') if row.strip() and row[0] != '#'}
SHARED_ORDINALS = {name: h for h, name in K.PAGE_NAMES.items()}
GRAPH_FIELDS = {name: 8 + 8 * i for i, name in enumerate(re.findall(r'^    \w+ (\w+);', re.search(r'class StoryGraph : object \{(.*?)\n\}', open('../game/graph.scr').read(), re.S)[1], re.M))}
FINISHED_LIST, IS_READ, WAITED_OUT = 0x30, 0x54, 900   # of the game's object with the progress; frames
BED_X, BED_Y, BED_Z = 8, 16, 24                        # where the fields of a Bed are
HOTEL, WASHINGTON_STREET = (661.3, 14468.2), (522.5, 14927.8)
PRINT_WORKS_BED = (-645.1, 15446.7)
IN_THE_STREET = (100.0, 15000.0, 6.0)                  # far from every bed and door
AT_WASHINGTON_STREET, AT_THE_PRINT_WORKS = (522.5, 14927.8, 5.6), (-645.1, 15446.7, 6.0)
OVER_THE_DOOR = (522.5, 14927.8, 25.0)


def progress(titles, is_read=1):
    """The game's object with the progress in the save, and the story graph that holds it"""
    gate = m.allocate(96, CLASS + (SHARED_ORDINALS['gamemodes'] << 24) + 0xf1d)
    m.frame = STACK; m.code, m.a, m.l, m.depth, m.next, m.stack = c, 0, 0, 0, 0, []
    m.run(m.code_of(SHARED_ORDINALS['gamemodes']), 0xff81e, [gate, m.allocate(16, ROOT), 1000, 2500, 200, 200])
    rows = m.slot(m.slot(gate + FINISHED_LIST) + 0x10)
    for i, title in enumerate(titles): m.write(m.element(m.slot(rows + 8), i), 4, NODES.get(title, 0x5ec70001))
    m.write(rows + 0x10, 4, len(titles)); m.write(gate + IS_READ, 1, is_read)
    graph = m.allocate(16 + 8 * len(GRAPH_FIELDS), CLASS + CLASSES.index('StoryGraph'))
    m.write(graph + GRAPH_FIELDS['gate'], 8, gate); m.write(STATICS['story_graph'], 8, graph)


def wakes_at(saved, titles):
    progress(titles)
    for name, value in zip(('saved_x', 'saved_y', 'saved_z'), saved): m.write(STATICS[name], 4, bits(value))
    bed = call('choose_waking_bed')[0]
    return tuple(round(struct.unpack('<f', struct.pack('<I', m.read(bed + at, 4)))[0], 1) for at in (BED_X, BED_Y))


m.counting = False
FRIEND = 'An Old Friend'
expect('saved at the door of his safe house: there', wakes_at(AT_WASHINGTON_STREET, [FRIEND, 'P_WASH', 'P_SKUM']), WASHINGTON_STREET)
expect('saved at the bed in his print works: there', wakes_at(AT_THE_PRINT_WORKS, [FRIEND, 'P_WASH', 'P_PRNT']), PRINT_WORKS_BED)
expect('saved in the street: at the safe house bought last', wakes_at(IN_THE_STREET, [FRIEND, 'P_SKUM', 'P_WASH']), WASHINGTON_STREET)
expect('a business or a mission after it changes nothing', wakes_at(IN_THE_STREET, [FRIEND, 'P_WASH', 'P_PRNT', 'S_LAW_1']), WASHINGTON_STREET)
expect('saved in the street without a safe house: in the hotel', wakes_at(IN_THE_STREET, [FRIEND, 'S_LAW_1']), HOTEL)
expect('at the door of a house that is not his: in the hotel', wakes_at(AT_WASHINGTON_STREET, [FRIEND]), HOTEL)
expect('high above his door is not at it: but it is the one bought last', wakes_at(OVER_THE_DOOR, [FRIEND, 'P_WASH']), WASHINGTON_STREET)
expect('high above it with another bought later: at that one', wakes_at(OVER_THE_DOOR, [FRIEND, 'P_WASH', 'P_SKUM']) == WASHINGTON_STREET, False)

ready_asked = []
m.direct_of_pretend = m.direct
def direct(page, at, args, count):
    if at == 0x3407fd: ready_asked.append(args[0]); return [1]
    return m.direct_of_pretend(page, at, args, count)
m.direct = direct
spawn = m.allocate(0x150, CLASS + CLASSES.index('LoadSpawn'))
m.write(STATICS['from_save'], 4, 1); m.write(STATICS['waking_bed'], 8, 0)
progress([FRIEND, 'P_WASH'], is_read=0)
expect('the spawn waits while the progress is not read', ([call('spawn_when_known', spawn)[0] for _ in range(5)], ready_asked), ([0] * 5, []))
progress([FRIEND, 'P_WASH'])
call('spawn_when_known', spawn)
wanted = tuple(round(struct.unpack('<f', struct.pack('<I', m.read(spawn + 0x48 + at, 4)))[0], 1) for at in (0, 4))
expect('then the game spawns him, and knows the place already', (len(ready_asked), wanted, m.read(spawn + 0x48 + 0x20, 1)), (1, wakes_at((0.0, 0.0, 0.0), [FRIEND, 'P_WASH']), 1))
ready_asked.clear(); m.write(STATICS['waking_bed'], 8, 0)
progress([FRIEND, 'P_WASH'], is_read=0)
late = m.allocate(0x150, CLASS + CLASSES.index('LoadSpawn'))
answers = [call('spawn_when_known', late)[0] for _ in range(WAITED_OUT + 1)]
expect('progress that never comes does not hold him up for ever', (sum(answers), len(ready_asked)), (1, 1))
finish()
