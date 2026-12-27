"""The Party's script and the main one together, on the libraries' real code: launch, first stage, passed, closed. The engine's scheduler of a script's
parts and the messages between scripts are imitated here; how the script ends itself when asked, and Retry, are not.

usage: as test_story.py, and MISSION_BIN=vc_the_party.bin MISSION_ASM=vc_the_party.sasm BLIPS_JSON=blips.json python3 test_mission.py"""
import glob
import json
import os
import struct
os.chdir(os.path.dirname(os.path.abspath(__file__)))
from alive import *

def joaat(name):
    h = 0
    for c in name.encode(): h = (h + c) * 1025 & 0xFFFFFFFF; h ^= h >> 6
    h = h * 9 & 0xFFFFFFFF; h ^= h >> 11
    return h * 32769 & 0xFFFFFFFF

class G(Alive):
    now=1000; log=[]
    def natives(self, at, args, count):
        if at in (0x03e87e10,0x03e857d0): return [self.now]
        if at == 0x04468ff0: return [5]
        if at == 0x03ddf140: return [(args[0] * 2654435761 >> 7) & 0xFFFFFFFFFFFF]            # a number for each type
        if at == 0x029cc670: self.launched = args[0]; return [args[0]]
        if at == 0x04469a40: return [1]                                                       # the thread runs
        if at == 0x03e86be0: return [1]
        if at == 0x03ddf420: self.log.append(('START SCRIPT',[hex(a) for a in args])); return [77]
        if at == 0x04461230: self.log.append(('load script',[hex(a) for a in args])); return [self.task(1)]
        self.natives_seen[hex(at)] = self.natives_seen.get(hex(at), 0) + 1
        return [0]*count
m,c,P=alive(G); m.natives_seen.clear()
def number(l,i): h=next(h for h,n in K.PAGE_NAMES.items() if n==l); return CLASS+(h<<24)+i
def lib(n): return m.code_of(next(h for h,x in K.PAGE_NAMES.items() if x==n))
m.code, m.a, m.l, m.depth, m.next, m.stack = c,0,0,0,0,[]
def call(f,*a): m.frame=STACK; return m.run(c,P[f],list(a))
def scope():
    s=m.allocate(16,0); p=m.allocate(16,0); t=m.allocate(96,number('scriptbase',0x187)); m.memory[t+8]=m.make('array',ROOT,0); m.memory[s+8]=p; m.memory[p+8]=t; return s
OURS=[n for f in 'game/start.scr game/respawn.scr stdlib/money.scr game/fees.scr vicecity.scr stdlib/clothes.scr stdlib/buttons.scr stdlib/shop.scr stdlib/wardrobe.scr stdlib/bed.scr game/ammunation.scr game/intro.scr game/ride.scr game/parking.scr game/parked_spots.scr game/story.scr game/graph.scr game/hotel_room.scr game/launch.scr game/services.scr'.split() for n in re.findall(r'^class (\w+) :', open('../' + f).read(), re.M)]
def libcall(l,at,*a): m.frame=STACK; m.code, m.a, m.l, m.depth, m.next, m.stack = c,0,0,0,0,[]; return m.run(lib(l),at,list(a))
def tick_all(s):
    done=0; things=m.slot(m.slot(s+8)+8); a=m.slot(things+8)
    for x in [m.slot(m.element(a,i)) for i in range(m.read(things+0x10,4))]:
        k=m.slot(x)
        if not isinstance(k,int) or k<1<<33: continue
        code,cl,pairs=m.record(k); at=pairs.get(number('scriptbase',0x177))
        if at is None: continue
        page,start=cl.methods[at]
        if page==0xff: continue
        m.frame=STACK; m.run(code.other(page),start,[x]); done+=1
    return done
# --- a second script: The Party. Its libraries' statics are its own, as each thread's are in the game.
PARTY=0x99; G.pos=(552.0,14906.0,4.0); THREAD=[0]
def static_place(self,page,at):
    key=(self.owner(page),THREAD[0]); P_=Code.places
    if THREAD[0]==0: key=self.owner(page)
    return M.STATIC+P_.setdefault(key,len(P_))*STATIC_SPAN+at
Code.static_place=static_place
def table_place(self,page,at):                          # shared between scripts
    kept=THREAD[0]; THREAD[0]=0
    try: return self.code.static_place(page,0)+STATIC_SPAN//2+at
    finally: THREAD[0]=kept
Alive.table_place=table_place
pd=open(os.environ['MISSION_BIN'],'rb').read(); cf=VmConfig(CFG); party=Code(pd,cf,c.all['program'].libraries if hasattr(c.all['program'],'libraries') else Libraries(ARCHIVE,cf),PARTY)
party.all,party.names,party.engine=c.all,c.names,c.engine
old_code_of=Alive.code_of
Alive.code_of=lambda self,o: party if o==PARTY else old_code_of(self,o)
PF,at={},0
for line in open(os.environ['MISSION_ASM']):
    if line.startswith('F_'): PF[line.strip()[2:-1]]=at
    elif re.match(r'    op\d+',line): at+=party.script.insn(at)[2]
class Thread:
    tick=None; ended=False; asked=False
def in_party(f):
    THREAD[0]=1; kept=m.a,m.l,m.code,m.depth,m.next,m.stack,m.frame
    m.code,m.a,m.l,m.depth,m.next,m.stack=party,0,0,0,0,[]
    try: return f()
    finally: THREAD[0]=0; m.a,m.l,m.code,m.depth,m.next,m.stack,m.frame=kept
def fill_party():
    done=set(); m.lenient=True
    def fill(code):
        if code.name in done: return
        done.add(code.name)
        for p in code.pages[1:]: fill(m.code_of(p[1]))
        st=u32(code.data,0xBC)
        if st!=0xFFFFFFFF: m.frame=STACK+(1<<40); m.call(code,st,[])
    fill(party); m.lenient=False
G.pictures, G.are_loaded = [], False                   # the texture dictionaries asked for, and whether they are there yet
asked={}; told=[]; entries=[]                             # entries: (name, on or off) of the map
flags={7, 9}                                              # of the entry; as if it had these before
base=G.natives
def faces(x):
    k=m.slot(x)
    return (None,None,{}) if not isinstance(k,int) or k<1<<33 else m.record(k)
def send(x,face,*a):
    code,cl,pairs=faces(x); at=pairs.get(number('scriptbase',face))
    if at is None: return False
    page,start=cl.methods[at]
    if page!=0xff: m.run(code.other(page),start,[x,*a])
    return True
MISSIONS=0x1ce04f7f; runners={}
def WE(i): return CLASS+(0xbab1b2fb<<24)+i
def send_to(x,kind,*a):
    code,cl,pairs=faces(x); at=pairs.get(kind)
    if at is None: return
    page,start=cl.methods[at]
    if page!=0xff: m.run(code.other(page),start,[x,*a])
def run_parts(self,at,slot,args):
    if slot!=0: return
    r=runners[at]; a=r['array']; parts=[m.slot(m.element(a,i)) for i in range(m.slot(a+8))]
    if r['kind']==MISSIONS:
        if args[1]:
            for x in parts: send_to(x,number('scriptbase',(0,0x177,0x184)[args[1]]))
        return
    if not r['started']:
        r['started']=True
        for x in parts: send_to(x,number('scriptbase',0x562))
        for x in parts: send_to(x,number('scriptbase',0x1a4),0)
        for x in parts: send_to(x,number('scriptbase',0x7d2))
    for face in (0x177,0x184):
        for x in parts: send_to(x,number('scriptbase',face))
def natives(self,at,args,count):
    if THREAD[0]:
        asked[hex(at)]=asked.get(hex(at),0)+1
        if at==0x03ddf310:
            Thread.tick=args[0]
            if not args[0]: print('    THE SCRIPT ENDS', trace(m))
            return []
        if at==0x04468ff0: return [77]
        if at==0x29cc220: r=m.allocate(16,'runner'); runners[r]=dict(array=args[0],kind=args[2],started=False); return [r]
    if at==0x029cc430:                                   # a function of another script's thread: the receiver of messages in shared
        assert args[1]==0x08841bd6; to=1 if args[0]==77 else 0; kept=THREAD[0],self.a,self.l,self.code,self.depth,self.next,self.stack,self.frame
        THREAD[0]=to; self.frame+=0x100000
        try: self.run(lib('shared'),0x44313d,[args[2]])
        finally: THREAD[0],self.a,self.l,self.code,self.depth,self.next,self.stack,self.frame=kept
        return [0]
    if at==0x03e85700: return [G.now//50]
    if at==0x03c09d00: x,y,z=G.pos; return [bits(x)|bits(y)<<32,bits(z)]
    shown={0x044bbfe0:'blip',0x044c2080:'blip gone',0x045043d0:'route',0x044fcf20:'route gone',0x044c1970:'help box'}
    if THREAD[0] and at in shown: told.append(shown[at]); return [9]*count
    if at==0x03cd8a00: flags.add(args[1]); return []
    if at==0x03cce580: flags.discard(args[1]); return []
    if at==0x03cd6c10: entries.append((args[0] & 0xFFFFFFFF, args[1])); return []
    if at==0x044c2420: G.pictures.append(args[0]); return []
    if at==0x044bfb00: return [int(args[0] in G.pictures and G.are_loaded)]
    if at==0x04461290: Thread.asked=True; told.append('asked to end'); return []
    if at==0x04460600: return [int(bool(THREAD[0]) and Thread.asked)]
    if at==0x03e85810: return [G.now]
    if at==0x04469a40: return [int(not Thread.ended)]
    if at==0x04468ff0: return [5]
    return base(self,at,args,count)
G.natives=natives

class World:
    """What the mission finds in the game: people and cars, scenes that last as long as the pack's, a clock, a black screen, cameras"""
    PLAYER = 1
    def __init__(self):
        self.things = {self.PLAYER: dict(at=G.pos, car=0, dead=False, frozen=0, model=0)}; self.scenes = {}; self.played = []; self.shown = []; self.clock = (12, 0); self.clocks = []
        self.is_black = False; self.cameras = set(); self.tasks = []; self.blips = 0; self.blips_made = 0; self.looks = {}; self.icons = []; self.pictures = []; self.weathers = []; self.ipls = set()
    def new(self, model, at): n = len(self.things) + 100; self.things[n] = dict(at=at, car=0, dead=False, frozen=0, model=model); return n
    def at(self, n):
        thing = self.things[n]; return self.things[thing['car']]['at'] if thing['car'] else G.pos if n == self.PLAYER else thing['at']
    def put(self, n, at):
        if n == self.PLAYER: G.pos = at
        self.things[n]['at'] = at
    def get_in(self, n, car): self.things[n]['car'] = car
    def by_model(self, model): return next((n for n, t in self.things.items() if t['model'] == model), None)

LENGTHS = {joaat('vicecity@' + os.path.basename(p)[:-5]): json.load(open(p))['duration_ms'] for p in glob.glob(os.path.join(os.environ['SCENES'], '*.json'))}
NAMES = {joaat('vicecity@' + os.path.basename(p)[:-5]): os.path.basename(p)[:-5] for p in glob.glob(os.path.join(os.environ['SCENES'], '*.json'))}
LABELS = {joaat(label.lower()): label for label in json.load(open(os.environ['LINES']))}
place = lambda lo, hi: (floating(lo), floating(lo >> 32), floating(hi))
def floating(v): return struct.unpack('<f', struct.pack('<I', v & 0xFFFFFFFF))[0]
def whole(v): v &= 0xFFFFFFFF; return v - (1 << 32) if v >> 31 else v
def made_task(self, n): t = self.task(); self.memory[t + 0x28], self.memory[t + 0x30] = n, 0; return [t]
def world_natives(self, at, a, count):
    W = G.world
    if at == 0x04504480: return [W.PLAYER, 0]
    if at == 0x03c07510: return [int(a[0] in W.things)]
    if at == 0x044695e0: return [1]
    if at == 0x04a80260: return made_task(self, W.new(a[0], place(a[4], a[5])))
    if at == 0x03e8f5e0: return made_task(self, a[1] & 0xFFFFFFFF)          # the look as the outfit
    if at == 0x03e8bfd0: return [int(a[0] != 0)]
    if at == 0x04bc8cf0: W.looks[a[0]] = a[8]; return made_task(self, W.new(a[0], place(a[1], a[2])))
    if at == 0x03c09d00: x, y, z = W.at(a[0]); return [bits(x) | bits(y) << 32, bits(z)]
    if at == 0x03c135b0: W.put(a[0], place(a[2], a[3])); return []
    if at == 0x04bf8ea0: W.get_in(a[0], a[2]); return []
    if at == 0x04bfa020: W.tasks.append(('gets in', a[0], a[2], whole(a[5]))); W.get_in(a[0], a[2]); return []
    if at in (0x044bd5c0, 0x044c7440): W.get_in(a[0], 0); return []
    if at == 0x044c78b0: W.tasks.append(('follows', a[0], a[2])); return []
    if at == 0x044c4990: W.tasks.append(('fights', a[0], a[2])); return []
    if at == 0x04bf6260: return [int(W.things[a[0]]['car'] != 0)]
    if at == 0x04bf5050: return [W.things[a[0]]['car'], 0]
    if at == 0x04bf5a80: return [int(W.things[a[0]]['car'] == a[2] != 0)]
    if at == 0x04bd0030: return [int(W.things[a[0]]['dead'])]
    if at == 0x03c08a00: W.things[a[0]]['frozen'] = a[2]; return []
    if at == 0x04bf3120: n = self.allocate(16, 'scene'); W.scenes[n] = dict(name=a[0] & 0xFFFFFFFF, began=None, bound=[]); return [n]
    if at == 0x03cd0e10: return [W.clock[0]]
    if at == 0x03cd0e60: return [W.clock[1]]
    if at == 0x03cd69a0: W.clock = (a[0], a[1]); W.clocks.append(W.clock); return []
    if at == 0x03cd38f0: W.is_black = True; return []
    if at == 0x03cd6350: W.is_black = False; return []
    if at == 0x03ccfee0: n = len(W.cameras) + len(W.tasks) + G.now; W.cameras.add(n); return [n]
    if at == 0x03cd00e0: W.cameras.discard(a[0]); return []
    if at == 0x04469f30: W.ipls.add(a[0]); return []
    if at == 0x04469d40: W.ipls.discard(a[0]); return []
    if at == 0x03e835f0: return [1]
    if at in (0x03e841c0, 0x03e829c0): return [self.task()]
    if at == 0x037589b0 and self.code is party and (a[1] & 0xFFFFFFFF) in LABELS: W.shown.append(LABELS[a[1] & 0xFFFFFFFF]); return [self.task()]
    if at == 0x044bbfe0: W.blips += 1; W.blips_made += 1; return [9]
    if at == 0x03c07b10: W.pictures.append((G.now, a[1] & 0xFFFFFFFF, [round(floating(v), 4) for v in a[2:6]])); return []
    if at == 0x044c29c0: W.icons.append(a[1] & 0xFFFFFFFF); return []
    if at == 0x03e920d0: W.weathers.append(a[0] & 0xFFFFFFFF); return []
    if at == 0x03e83470: W.weathers.append('as it was'); return []
    if at == 0x044c2080: W.blips -= 1; return []
    return natives(self, at, a, count)
G.natives = lambda self, at, a, count: world_natives(self, at, a, count) if THREAD[0] else natives(self, at, a, count)
def scene_method(at, slot, args):
    scene = G.world.scenes[at]
    if slot == 2: return [1]
    if slot == 26: scene['began'] = G.now; G.world.played.append(NAMES.get(scene['name'], hex(scene['name']))); return []
    if slot == 56: scene['bound'].append((args[1] & 0xFFFFFFFF, args[2])); return []
    if slot == 31: return [int(scene['began'] is not None and G.now - scene['began'] >= LENGTHS[scene['name']])]
    return []
ARGS=number('s2049000',0); meth=Alive.method
Alive.method=lambda self,at,kind,slot,args,count: (run_parts(self,at,slot,args) or [0]*count) if self.slot(at)=='runner' else (scene_method(at,slot,args) or [0]*count)[:count] if self.slot(at)=='scene' else [self.launched] if kind==ARGS and slot==0 else meth(self,at,kind,slot,args,count)
AWARD = 35                                            # the method of the player's awards that gives one (shared 0x6945)
answer = Alive.method; m.paid = []
def watched_method(self, at, kind, slot, args, count):
    if self.code is party and slot == AWARD:
        award, factors = args[1], args[2]              # after the object itself
        factor = self.slot(self.element(self.slot(factors + 8), 0))
        m.paid.append((self.read(award + 0xC, 4) & 0xFFFFFFFF, floating(self.read(factor + 0xC, 4))))
    return answer(self, at, kind, slot, args, count)
Alive.method = watched_method
def start_party(arg): in_party(lambda: (fill_party(), setattr(m,'frame',STACK+(1<<40)), m.run(party,PF['main'],[arg])))
def tick_party():
    if not Thread.tick: Thread.ended=True; return
    def f():
        m.frame=STACK+(1<<40); return m.invoke(Thread.tick,[],1)
    return in_party(f)

NAME, OFFICE, SHOP, FAR = 0xcc9ae798, (552.0, 14906.0, 4.0), (527.3, 14598.3, 3.7), (600.0, 14906.0, 4.0)
THE_PARTY, ENTRY = 0x5ec70003, joaat('s_law_1')                         # its node, and the name of its entry on the map
FRAME, FAILED = 50, []
def expect(title, got, wanted):
    if got != wanted: FAILED.append(title)
    print(('ok    ' if got == wanted else 'WRONG ') + title + ('' if got == wanted else ': expected %s, got %s' % (wanted, got)))
def play(frames):
    for _ in range(frames): G.now += FRAME; m.steps = 0; tick_party(); tick_all(game_parts); tick_contact()
def is_passed(): return m.read(m.slot(contact + 0x40) + 0x10, 4)      # Contact.launch, Launch.is_passed

game_parts = scope()
loader = libcall('gamemodes', 0x36e66, game_parts, m.allocate(16, CLASS + OURS.index('Class_45')))[8]
call('make_mission_launcher', game_parts, loader); step = m.allocate(96, CLASS + OURS.index('MissionStep')); m.write(step + 8, 4, THE_PARTY)       # as the graph has it when it offers the mission
graph = m.allocate(64, CLASS + OURS.index('StoryGraph')); m.memory[graph + 8] = step; m.memory[statics(c, '../vicecity.scr')['story_graph']] = graph
contact = call('make_contact', *(bits(v) for v in OFFICE), THE_PARTY, ENTRY, NAME)[0]; entries.clear()
def tick_contact(is_free=1): call('tick_contact', contact, is_free)
G.pos = FAR; tick_contact()
expect('the icons are asked for', G.pictures, [json.load(open(os.environ['BLIPS_JSON']), object_hook=lambda d: int(d['dictionary'], 16))]); expect('the map has no entry before they are loaded', entries, [])
G.are_loaded = True; tick_contact(); tick_contact()
expect('then the entry of the mission is on, once', entries, [(ENTRY, 1)])
STORY_FLAG = 8; expect('it is under Story, with no flag that hides it', flags, {STORY_FLAG})
entries.clear(); tick_contact(is_free=0); expect('it is off while something else of the story runs', entries, [(ENTRY, 0)])
entries.clear(); tick_contact(); expect('and on again after it', entries, [(ENTRY, 1)])
expect('nothing starts from afar', m.log, [])
entries.clear(); G.pos = OFFICE; tick_contact()
expect('at the office the entry goes off', entries, [(ENTRY, 0)])
starts = [x for x in m.log if x[0] == 'START SCRIPT']
expect('the launcher starts the script by its name', [x[1][0] for x in starts], [hex(NAME)])
G.pos = OFFICE; G.world = W = World(); start_party(int(starts[0][1][1], 16))
def until(is_so, seconds):
    """Plays on until something is so; whether that came in time"""
    for _ in range(int(seconds * 1000 / FRAME)):
        if is_so(): return True
        play(1)
    return is_so()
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
