"""Writes Story000's functions, without the story, as source. usage: port.py OUT.scr      (see README.md)"""
import collections
import json
import os
import re
import sys

import lift
from lift import *
from libraries import Libraries
from vmdecode import Script, VmConfig
import render

ARCHIVE, CFG, TOOLS = os.environ["RPF9_SCRIPT_ARCHIVE"], os.environ["RPF9_VM_CFG"], os.path.join(os.environ["OPENVI"], "tools")
STORY = os.path.join(ARCHIVE, "0x2bdd000.bin")
HERE = os.path.dirname(os.path.abspath(__file__))
LISTING, DECOMPILED = os.environ["STORY_LISTING"], os.environ.get("STORY_DECOMPILED")        # Story000 through scrasm_dis, and through scrdec
FUNCTIONS, STORY_ONLY, LIBRARIES, KNOWN, NATIVE_NAMES = (
    os.path.join(HERE, f) for f in ("functions.json", "story.json", "libraries.tsv", "names.tsv", "native_names.tsv"))
STATICS_MADE = 0x5ad5c        # fills the statics; the game calls it by the script's header
# Where Vice City's story takes the place of Rockstar's (story.scr has what they call)
VICE_CITY = {
    0x4BC06: {r"f_3eccf\(.*\)": "0",                                   # the steps of the story
              r"shared::func_9c2e89\((\w+), [^,]+, [^,]+, (\w+), (\w+), [^,]+, [^,]+, (\w+), .*\)": r"run_story(\1, \2, \3, \4)",
              r"f_4347a\(": "vice_city_missions(",
              r"^((\w+) = gamemodes::func_2e075f\((\w+), \w+, \w+, \w+, (\w+), .*\);)$": r"\1\n    make_mission_launcher(\3, \4);",
              r"^((\w+) = s151c000::func_2b90cc\((\S+), \S+, \S+, \S+, (\S+), .*\);)$": r"\1\n    \2.ref_8 = vice_city_respawns(\3, \4);",      # after a death or an arrest
              r"^((\w+) = shared::func_810209\(.*\);)$": r"\1\n    autosaver = \2.u64_0;",         # for the bed
              r"^(gamemodes::func_157e20\((\w+), \w+, (\w+), .*\);)$": r"\1\n    players_object = \3;",         # the player, with the money
              r"^(gamemodes::func_203040\(.*\);)$": r"plain_wheel = \1",             # the two weapon wheels
              r"^(gamemodes::func_1b3469\(.*\);)$": r"trunk_wheel = \1",
              r"new gamemodes\[0x13fb\]\(\)": "new ViceCityFees()",       # what a death or an arrest costs
              r"s2049000::func_2b042\(PLAYER_LUCIA\)": "s2049000::func_2b042(PLAYER_JASON)",      # whom a new game starts with
              r"^(shared::func_5bb5c1\(.*\);)$": "from_save = l0.u32_48 != 1;\n    if (from_save) {                            // not at one of Rockstar's places (3) or missions (4), in Leonida\n        l0.u32_48 = 2;                          // to go on where the player was\n    }\n    \\1"},
    0x27E8A: {r"return (s151c000::func_2b8d8e\(.*\));": r"return with_vice_city_respawns(\1);"},      # where a loaded save goes on
    0x33530: {r"_SAVE_GET_PLAYER_RESPAWN_COORDS\(\)": "start_position()",
              r"vec3\(-1782\.7, -1913\.0, 5\.5\)": "vec3(START_X, START_Y, START_Z)"},
}


# What the main parts are called in our source
OUR_NAMES = {0x5AD5C: "make_statics", 0x307D3: "set_state_relations", 0x4BC06: "make_services"} if "--vice-city" in sys.argv else {}


class Names:
    """Names of numbers, and what methods without code return, by the decompiled text"""
    def __init__(self):
        text = open(DECOMPILED).read() if DECOMPILED else ""
        self.hashes = {int(h, 16): n for h, n in (line.split() for line in open(KNOWN))}
        self.used = {}
        self.lines = text.split("\n")
        self.element_slots = 4
        self.returned = collections.defaultdict(set)
        for line in self.lines:
            for m in re.finditer(r"(?:C([0-9a-f]+)|E(\d+))_m(\d+)\(", line):
                key = (int(m[1], 16) if m[1] else ENGINE_ROOT | int(m[2]), int(m[3]))
                self.returned[key].add(0 if re.match(r"\s*[\w>.-]+(\(.*\))?->$", line[:m.start()]) or
                                       re.match(r"\s*\S+->" + re.escape(m[0]), line) else 1)
        self.engine_table = {}
        for line in open(os.path.join(TOOLS, "engine_methods.tsv")):
            p = line.split("\t")
            if p[0].isdigit():
                self.engine_table[int(p[0]), int(p[1])] = int(p[2]), int(p[3])

    def constant(self, value):
        name = self.hashes.get(value)
        if not name or value < 0x10000:
            return None
        name = name.upper()
        self.used[name] = value
        return name

    def real(self, v):
        text = repr(round(v, 4))
        return text if struct.pack("<f", float(text)) == struct.pack("<f", v) else repr(v)

    def func(self, at):
        return OUR_NAMES.get(at) or "f_%05x" % at

    def cls(self, cid):
        return "Class_%02x" % cid

    def returns(self, cid, slot, program):
        found = program.implementers(cid, slot) if program else set()
        if len(found) == 1:
            return next(iter(found))
        got = self.returned.get((cid, slot))
        if not got or len(got) != 1:
            raise ValueError("what method %d of class %x returns is not clear: %s" % (slot, cid, got))
        return next(iter(got))

    def engine_returns(self, etype, slot):
        return self.returns(ENGINE_ROOT | etype, slot, None)

    def engine(self, etype, method):
        return self.engine_table[etype, method]


def natives_by_address():
    out = {}
    for line in open(os.path.join(TOOLS, "natives_catalog.tsv")):
        p = line.split("\t")
        if line.startswith("0x") and re.match(r"\w+$", p[4]):
            out[int(p[0], 16)] = p[4]
    with open(NATIVE_NAMES) as f:                 # the names that our scripts call them by go before the catalog's
        out.update({int(address, 16): name for address, name in (line.split() for line in f if line[0] != "#")})
    return out


def main(out):
    cfg = VmConfig(CFG)
    libraries = Libraries(ARCHIVE, cfg)
    names = Names()
    aliases = {}
    for name in re.findall(r"\w+", "shared gamemodes s151c000 s2a7e000 scriptbase headerdata native"):
        aliases[name] = name
    data = open(STORY, "rb").read()
    program = Program(STORY, LISTING, cfg, Script(data, cfg), libraries, PAGE_NAMES, natives_by_address(), names)
    functions, bad = {}, collections.Counter()
    for start in program.wanted(json.load(open(FUNCTIONS)) + [STATICS_MADE], set(json.load(open(STORY_ONLY)))):
        try:
            functions[start] = Lifter(program, start).lift()
        except Exception as err:
            if "-v" in sys.argv and start == int(sys.argv[3], 16):
                raise
            bad[str(err)] += 1
            print("%x: %s: %s" % (start, type(err).__name__, err))
    print(len(functions), "functions lifted")
    render.write(out, program, functions, VICE_CITY if "--vice-city" in sys.argv else {})


PAGE_NAMES = {}
for line in open(LIBRARIES):
    number, name = line.split()
    PAGE_NAMES[int(number, 16)] = name
if __name__ == "__main__":
    main(sys.argv[1])
