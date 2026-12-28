"""A mission's script and the main one together, on the libraries' real code, from the launch at Ken's office on. The engine's scheduler of a script's
parts and the messages between scripts are imitated here, and what a mission finds in the game (World); how the script ends itself when asked, and Retry, are not.
A test sets MISSION, MISSION_NODE and MISSION_TITLE, and imports all of this."""
import glob
import json
import math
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
OURS = classes_of('../vicecity.scr')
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
    in_hand = 0                                       # the weapon that he holds
    def __init__(self):
        self.things = {self.PLAYER: dict(at=G.pos, car=0, dead=False, frozen=0, model=0)}; self.scenes = {}; self.played = []; self.shown = []; self.clock = (12, 0); self.clocks = []
        self.is_black = False; self.cameras = set(); self.tasks = []; self.blips = 0; self.blips_made = 0; self.looks = {}; self.icons = []; self.pictures = []; self.weathers = []; self.ipls = set()
    def new(self, model, at): self.made = getattr(self, 'made', len(self.things) + 99) + 1; n = self.made; self.things[n] = dict(at=at, car=0, dead=False, frozen=0, model=model); return n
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
def note_hand(at, a):
    """What the player holds: a cutscene, and an end to all that he does, leave nothing in his hand"""
    if at == 0x04a8eca0 and a[0] == G.world.PLAYER: G.world.in_hand = a[2] & 0xFFFFFFFF
    if at == 0x044bd5c0 and a[0] == G.world.PLAYER: G.world.in_hand = 0
def world_natives(self, at, a, count):
    note_hand(at, a)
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
    if at == 0x044c56c0: W.put(a[0], place(self.read(a[2] + 8, 8), self.read(a[2] + 16, 8))); return []           # walks there: is there
    if at == 0x044c78b0: W.tasks.append(('follows', a[0], a[2])); return []
    if at == 0x044c4990: W.tasks.append(('fights', a[0], a[2])); return []
    if at == 0x04bf6260: return [int(W.things[a[0]]['car'] != 0)]
    if at == 0x04bf5050: return [W.things[a[0]]['car'], 0]
    if at == 0x04bf62c0: return [int(W.things[a[0]]['car'] == a[2] != 0)]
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
    if at == 0x03e85ab0: return [bits(math.atan2(-floating(a[0]), floating(a[1])) % (2 * math.pi))]      # the heading of a direction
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
    if slot == 26 and any(who == G.world.PLAYER for _, who in scene['bound']): G.world.in_hand = 0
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

OFFICE, FAR = (552.0, 14906.0, 4.0), (600.0, 14906.0, 4.0)
NAME = joaat(os.environ['MISSION'])                                    # of its script
NODE, ENTRY = int(os.environ['MISSION_NODE'], 16), joaat(os.environ['MISSION_TITLE'].lower())     # in the graph, and the name of its entry on the map
FRAME, FAILED = 50, []
def expect(title, got, wanted):
    if got != wanted: FAILED.append(title)
    print(('ok    ' if got == wanted else 'WRONG ') + title + ('' if got == wanted else ': expected %s, got %s' % (wanted, got)))
def play(frames):
    for _ in range(frames): G.now += FRAME; m.steps = 0; tick_party(); tick_all(game_parts); tick_contact()
def is_passed(): return m.read(m.slot(contact + 0x40) + 0x10, 4)      # Contact.launch, Launch.is_passed

game_parts = scope()
loader = libcall('gamemodes', 0x36e66, game_parts, m.allocate(16, CLASS + OURS.index('Class_45')))[8]
call('make_mission_launcher', game_parts, loader); step = m.allocate(96, CLASS + OURS.index('MissionStep')); m.write(step + 8, 4, NODE)       # as the graph has it when it offers the mission
graph = m.allocate(64, CLASS + OURS.index('StoryGraph')); m.memory[graph + 8] = step; m.memory[statics(c, '../vicecity.scr')['story_graph']] = graph
contact = call('make_contact', *(bits(v) for v in OFFICE), NODE, ENTRY, NAME)[0]; entries.clear()
def tick_contact(is_free=1): call('tick_contact', contact, is_free)
G.pos = FAR; tick_contact()
# The call before the mission, if there is one (stdlib/phone.scr)
ANSWER, DECLINE, PHONE_BUTTONS, RINGING, CALL_WAITS = 0xc7b5340a, 0x156f7119, 0x04bcf600, 1, 0
pressed = [0]; without_buttons = G.natives
G.natives = lambda self, at, a, count: [int((a[1] & 0xFFFFFFFF) == pressed[0])] if at == PHONE_BUTTONS and not THREAD[0] else without_buttons(self, at, a, count)
def phone(field): return m.read(m.slot(contact + 0x48 + 8) + 8 + 8 * field, 4)      # Contact.call: its fields in their order
def wait_for_phone(seconds):
    for _ in range(int(seconds * 1000 / FRAME)): G.now += FRAME; m.steps = 0; tick_contact()
LINES_LEFT, STATE = 1, 3
if phone(LINES_LEFT):
    G.are_loaded = True
    wait_for_phone(7); expect('7 s after the last mission nobody has called yet', phone(STATE), CALL_WAITS)
    wait_for_phone(2); expect('9 s after it the phone rings, and the map has no entry', (phone(STATE), entries), (RINGING, []))
    pressed[0] = DECLINE; wait_for_phone(1); pressed[0] = 0; expect('declined: it stops', phone(STATE), CALL_WAITS)
    wait_for_phone(26); expect('it rings again 25 s later', phone(STATE), RINGING)
    wait_for_phone(16); expect('not answered for 15 s: it stops', phone(STATE), CALL_WAITS)
    wait_for_phone(26); pressed[0] = ANSWER; wait_for_phone(3); pressed[0] = 0; expect('answered and heard: the mission is on the map', entries, [(ENTRY, 1)])
    entries.clear(); G.are_loaded = False; m.write(contact + 0x38, 4, 0); G.pictures[1:] = []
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
