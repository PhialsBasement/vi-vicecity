"""The story's graph in Rockstar's own runner: new game, save, load, saves of other kinds.

usage: STORY_BIN=vicecity.bin STORY_ASM=vicecity.sasm STORY_LISTING=story.sasm python3 test_story.py      (README.md says how to make them)"""
import os
os.chdir(os.path.dirname(os.path.abspath(__file__)))
from alive import *

AN_OLD_FRIEND, THE_PARTY, BACK_ALLEY_BRAWL, SHORT_PARTY = 0x5ec70001, 0x5ec70003, 0x5ec70004, 0x5ec70002          # the last: its first way alone, which saves of 27 December may have
class Game(Alive):
    now = 1000
    def natives(self, at, args, count):
        if at == 0x03e87e10: return [self.now]                         # milliseconds
        self.natives_seen[hex(at)] = self.natives_seen.get(hex(at), 0) + 1
        return [0] * count
m, c, P = alive(Game)
def number(lib, index):
    h = next(h for h, n in K.PAGE_NAMES.items() if n == lib); return CLASS + (h << 24) + index
def lib(name): h = next(h for h, n in K.PAGE_NAMES.items() if n == name); return m.code_of(h)
def call(f, *a): m.frame = STACK; return m.run(c, P[f], list(a))
def libcall(l, at, *a): m.frame = STACK; m.code, m.a, m.l, m.depth, m.next, m.stack = c, 0, 0, 0, 0, []; return m.run(lib(l), at, list(a))
m.code, m.a, m.l, m.depth, m.next, m.stack = c, 0, 0, 0, 0, []

STATICS = statics(c, '../vicecity.scr')

OURS = classes_of('../vicecity.scr')

class Player:
    """One start of the game: the script's story parts, run by hand"""
    def __init__(self, from_save=0, saved=None):
        self.scope = m.allocate(16, 0); parts = m.allocate(16, 0); things = m.allocate(96, number('scriptbase', 0x187)); m.memory[things + 8] = m.make('array', ROOT, 0)
        m.memory[self.scope + 8] = parts; m.memory[parts + 8] = things
        self.gate = m.allocate(96, number('gamemodes', 0xf1d)); libcall('gamemodes', 0xff81e, self.gate, m.allocate(16, CLASS + OURS.index('Class_14')), 1000, 2500, 200, 200)
        m.write(STATICS['from_save'], 4, from_save)
        if saved: self.put_progress(saved)
        self.runner = call('run_story', self.scope, 0, self.gate, 0)[0]
        self.state = m.slot(self.runner + 0x10); self.graph = m.read(STATICS['story_graph'], 8)
        self.executor = m.slot(m.slot(self.scope_bridge()) if 0 else 0) if 0 else None
    def put_progress(self, saved):
        # what the game's own loading does: fills the lists of the gate, and says that a save was read
        ids, active, finished = saved
        m.write(self.gate + 0x10, 4, ids[0]); m.write(self.gate + 0x14, 4, ids[1]); m.write(self.gate + 0x54, 1, 1)
        for at, size, rows in ((0x28, 8, [n | count << 32 | done << 48 for n, count, done in active]), (0x30, 4, finished)):
            inner = m.slot(m.slot(self.gate + at) + 0x10); a = m.slot(inner + 8)
            for i, v in enumerate(rows): m.write(m.element(a, i), size, v)
            m.write(inner + 0x10, 4, len(rows))
    def saved(self):
        q = self.progress(); return q['ids'], [(int(n, 16), a, b) for n, a, b in q['active']], [int(n, 16) for n in q['finished']]
    def progress(self):
        def rows(at, size):
            inner = m.slot(m.slot(self.gate + at) + 0x10); n = m.read(inner + 0x10, 4); a = m.slot(inner + 8)
            return [m.read(m.element(a, i), size) for i in range(n)]
        return dict(ids=(m.read(self.gate + 0x10, 4), m.read(self.gate + 0x14, 4)), active=[(hex(v & MASK32), v >> 32 & 0xFFFF, v >> 48) for v in rows(0x28, 8)], finished=[hex(v) for v in rows(0x30, 4)])

def parts_of(p):
    things = m.slot(m.slot(p.scope + 8) + 8); a = m.slot(things + 8)
    return [x for x in (m.slot(m.element(a, i)) for i in range(m.slot(a + 8) or 0)) if x]
def vcall(obj, slot, *a):
    m.frame = STACK; m.code, m.next, m.a, m.l, m.depth, m.stack = c, 0, 0, 0, 0, []
    code, cls, pairs = m.record(m.slot(obj)); page, start = cls.methods[slot]
    return m.run(code.other(page), start, [obj, *a])
def find(p, lib_, index, own=None):
    for x in parts_of(p):
        code, cls, pairs = m.record(m.slot(x))
        if m.slot(x) == number(lib_, index) or number(lib_, index) in pairs: return x
def start(p):
    vcall(p.runner, 18, 0)            # load the graph and the progress
    vcall(p.runner, 16)               # a new game's story may run
def ticks(p, n=8):
    ex = find(p, 'shared', 0x2efb)
    for _ in range(n):
        Game.now += 100
        vcall(p.state, 6); vcall(ex, 4); call('tick_graph')
def runs(node): return call('is_running', node)[0]
def running(p): return runs(AN_OLD_FRIEND)

FAILED = []
def expect(title, got, wanted):
    ok = got == wanted; FAILED.append(title) if not ok else None
    print(('ok    ' if ok else 'WRONG ') + title + ('' if ok else ': expected %s, got %s' % (wanted, got)))
def finish(p): m.write(m.read(STATICS['story_graph'], 8) + STORY_OVER, 4, 1)
STORY_OVER = 0x20                          # StoryGraph.is_friend_over: see fields below
NODES = {row.split('\t')[0]: int(row.split('\t')[1], 16) for row in open('../missions/nodes.tsv') if row.strip() and row[0] != '#'}
SAFE_HOUSES = [hex(NODES['P_' + name]) for name in ('NBMN', 'LNKV', 'HYCO', 'OCHE', 'WASH', 'VCPT', 'SKUM')]      # for sale from the beginning on: left out of what is looked at below
def active(p): return [n for n, _, _ in p.progress()['active']]
def state(p): return [n for n in active(p) if n not in SAFE_HOUSES], p.progress()['finished']
def offered(node): return call('is_offered', node)[0]
BACK_ALLEY_BRAWL, JURY_FURY, RIOT, SWINE, ROAD_KILL, FOUR_IRON = (NODES[t] for t in ('S_LAW_2', 'S_LAW_3', 'S_LAW_4', 'S_COL_1', 'S_JOB_1', 'S_TEX_1'))
OLD, PARTY, BRAWL = hex(AN_OLD_FRIEND), hex(THE_PARTY), hex(BACK_ALLEY_BRAWL)

new = Player(from_save=0); start(new); ticks(new)
expect('new game: An Old Friend runs', (running(new), state(new)), (1, ([OLD], [])))
in_the_middle = new.saved()
finish(new); ticks(new)
expect('after its end: it is kept as finished, and The Party is offered', (running(new), state(new)), (0, ([PARTY], [OLD])))
expect('and the seven safe houses are for sale', sorted(set(active(new)) & set(SAFE_HOUSES)), sorted(SAFE_HOUSES))
at_the_end = new.saved()
later = Player(from_save=1, saved=at_the_end); start(later); ticks(later)
expect('that save loaded: still finished, The Party still offered', (running(later), state(later)), (0, ([PARTY], [OLD])))
middle = Player(from_save=1, saved=in_the_middle); start(middle); ticks(middle)
expect('a save from the middle: it starts again', (running(middle), state(middle)), (1, ([OLD], [])))
finish(middle); ticks(middle); expect('and can be finished', (running(middle), state(middle)), (0, ([PARTY], [OLD])))
before = Player(from_save=1, saved=((0, 0), [], [])); start(before); ticks(before)
expect('a Vice City save from before the graph: finished, The Party is offered', (running(before), state(before)), (0, ([PARTY], [OLD])))
rockstars = Player(from_save=1, saved=((0x77, 0x1234), [(0x0f050de2, 1, 0), (0x5c26b547, 1, 0)], [0x11111111, 0x22222222])); start(rockstars); ticks(rockstars)
expect("a save of Rockstar's story: none of its missions, The Party is offered", (running(rockstars), state(rockstars)), (0, ([PARTY], [OLD])))
call('pass_node', THE_PARTY); ticks(rockstars)
expect('The Party passed: both are kept as finished, and Back Alley Brawl is offered', state(rockstars), ([BRAWL], [OLD, PARTY]))
both = Player(from_save=1, saved=rockstars.saved()); start(both); ticks(both)
expect('that save loaded: The Party is not offered again', (runs(THE_PARTY), state(both)), (0, ([BRAWL], [OLD, PARTY])))
before_brawl = Player(from_save=1, saved=(at_the_end[0], [], [AN_OLD_FRIEND, THE_PARTY])); start(before_brawl); ticks(before_brawl)
expect('a save from before it existed, with The Party passed: it is offered', (runs(BACK_ALLEY_BRAWL), state(before_brawl)), (1, ([BRAWL], [OLD, PARTY])))
call('pass_node', BACK_ALLEY_BRAWL); ticks(before_brawl)
expect('Back Alley Brawl passed: all three are kept, and Jury Fury is offered', state(before_brawl), ([hex(JURY_FURY)], [OLD, PARTY, BRAWL]))
after_brawl = Player(from_save=1, saved=(at_the_end[0], [], [AN_OLD_FRIEND, THE_PARTY, BACK_ALLEY_BRAWL])); start(after_brawl); ticks(after_brawl)
expect('a save from when Back Alley Brawl was the last: Jury Fury is offered', state(after_brawl), ([hex(JURY_FURY)], [OLD, PARTY, BRAWL]))
call('pass_node', JURY_FURY); ticks(after_brawl)
expect('Jury Fury passed: Riot and the first job by phone are offered, both', sorted(state(after_brawl)[0]), sorted([hex(RIOT), hex(ROAD_KILL)]))
call('pass_node', RIOT); ticks(after_brawl)
expect("Riot passed: Cortez' and Avery's first, and the job is still offered", sorted(state(after_brawl)[0]), sorted([hex(SWINE), hex(ROAD_KILL), hex(FOUR_IRON)]))
def pass_all(*titles):
    for title in titles: call('pass_node', NODES[title]); ticks(after_brawl)
CHASE, FASTEST_BOAT, PRINT_WORKS, BEANS = (NODES[t] for t in ('S_COK_1', 'S_COK_3', 'P_PRNT', 'S_CNT_1'))
pass_all('S_COL_1', 'S_COL_2', 'S_COL_3')
expect('Guardian Angels passed: The Chase is next, and The Fastest Boat waits for it', (runs(CHASE), runs(FASTEST_BOAT)), (1, 0))
early = Player(from_save=1, saved=(at_the_end[0], [(FASTEST_BOAT, 1, 0)], [AN_OLD_FRIEND] + [NODES[t] for t in ('S_LAW_1', 'S_LAW_2', 'S_LAW_3', 'S_LAW_4', 'S_COL_1', 'S_COL_2', 'S_COL_3')])); start(early); ticks(early)
expect('a save from when the graph linked past it: The Fastest Boat is not offered', (offered(FASTEST_BOAT), offered(CHASE)), (0, 1))
sale = Player(from_save=1, saved=(at_the_end[0], [], [AN_OLD_FRIEND, NODES['S_LAW_1'], NODES['S_ASS_1'], NODES['S_BUD_1']])); start(sale); ticks(sale)
expect('Shakedown passed: the print works are for sale, and Spilling the Beans waits for them', (offered(PRINT_WORKS), offered(BEANS)), (1, 0))
call('pass_node', PRINT_WORKS); ticks(sale)
expect('bought: they are no longer for sale, and Spilling the Beans is offered', (offered(PRINT_WORKS), call('is_finished', PRINT_WORKS)[0], offered(BEANS)), (0, 1, 1))
owner = Player(from_save=1, saved=sale.saved()); start(owner); ticks(owner)
expect('that save loaded: they are still his', (offered(PRINT_WORKS), call('is_finished', PRINT_WORKS)[0], offered(BEANS)), (0, 1, 1))
after_brawl = Player(from_save=1, saved=(at_the_end[0], [], [AN_OLD_FRIEND, THE_PARTY])); start(after_brawl); ticks(after_brawl)
passed = [THE_PARTY]
while active(after_brawl) and len(passed) <= len(NODES):
    passed.append(int(active(after_brawl)[0], 16)); call('pass_node', passed[-1]); ticks(after_brawl)
expect('whatever is offered is passed, one after the other: every node of the story comes, and each once', (len(set(passed)), sorted(set(state(after_brawl)[1]) & {hex(n) for n in NODES.values()}) == sorted(hex(n) for n in NODES.values())), (len(passed), True))
for what, begun, done in (('offered', [(SHORT_PARTY, 1, 0)], [AN_OLD_FRIEND]), ('passed', [], [AN_OLD_FRIEND, SHORT_PARTY])):
    short = Player(from_save=1, saved=(at_the_end[0], begun, done)); start(short); ticks(short)
    expect('a save with the short Party %s: the whole one is offered' % what, (runs(THE_PARTY), PARTY in state(short)[0]), (1, True))
print('ALL AS EXPECTED' if not FAILED else 'FAILED: %d' % len(FAILED))
sys.exit(bool(FAILED))
