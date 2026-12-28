"""Tests the translator of GTA IV's scripts (iv_flow.py, iv_code.py) on small scripts made up here: each is translated, compiled and run by the game's libraries' machine
(../port/alive.py), and must leave the numbers that GTA IV would leave.

usage: SCRCC=folder of scrcc.py BIN=folder with scrasm python3 test_translate_mission.py WORK      WORK: a folder for its files; needs the variables that ../port/test_story.py needs
"""
import os
import struct
import subprocess
import sys

from iv_code import OVER, Library, Part, Program, Steps, Untranslatable, Variables
from iv_flow import Flow, Override
from translate_mission import Translation

PORT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "port")
NATIVES = {1: "WAIT", 2: "NOTE", 3: "GIVE_SEVEN", 4: "WRITE_NINE", 5: "NOTE_REAL", 6: "SLOW", 7: "NOTHING", 8: "NOT_MADE_YET"}
NUMBERS = {name: number for number, name in NATIVES.items()}
# The library of these tests: what is noted is kept in a list
LIBRARY = """
static var registers;
static var notes;
static int note_count;
static int slow_frames;
func var iv_registers() { return registers; }
func void iv_NOTE(int number) { aset(notes, note_count, number); note_count = note_count + 1; }
func void iv_NOTE_REAL(float number) { iv_NOTE(int(number * 100.0)); }
func int iv_GIVE_SEVEN() { return 7; }
func void iv_WRITE_NINE(int into) { aset(registers, into, 9); }
func void iv_SLOW() { slow_frames = 3; }
func bool iv_SLOW_goes_on() { slow_frames = slow_frames - 1; return slow_frames > 0; }
func void iv_WAIT(int milliseconds) { iv_NOTE(milliseconds); }
"""
STATICS, FRAMES_AT_MOST, FAILED = 8, 50, []


class Code:
    """Puts together a script of GTA IV: each method adds one instruction, or the few that its compiler always writes together"""
    def __init__(self):
        self.code, self.places, self.wanted = b"", {}, []

    def add(self, *numbers):
        self.code += bytes(numbers)
        return self

    def number(self, value): return self.add(41, *struct.pack("<i", value))
    def real(self, value): return self.add(42, *struct.pack("<f", value))
    def local(self, n): return self.number(n).add(62)
    def static(self, n): return self.number(n).add(63)
    def get(self, n): return self.local(n).add(49)
    def get_static(self, n): return self.static(n).add(49)
    def put(self, n): return self.local(n).add(50)             # what is on the stack
    def put_static(self, n): return self.static(n).add(50)
    def native(self, name, takes, gives=0): return self.add(45, takes, gives, *struct.pack("<I", NUMBERS[name]))
    def note(self): return self.native("NOTE", 1)
    def wait(self, milliseconds=0): return self.number(milliseconds).native("WAIT", 1)
    def enter(self, takes=0, size=16): return self.add(47, takes, *struct.pack("<H", size))
    def leave(self, takes=0, gives=0): return self.add(48, takes, gives)

    def place(self, name):
        self.places[name] = len(self.code)
        return self

    def to(self, op, name):
        self.wanted.append((len(self.code) + 1, name))
        return self.add(op, 0, 0, 0, 0)

    def jump(self, name): return self.to(34, name)
    def jump_if_not(self, name): return self.to(35, name)
    def call(self, name): return self.to(46, name)

    def script(self):
        code = bytearray(self.code)
        for at, name in self.wanted:
            struct.pack_into("<I", code, at, self.places[name])
        return Script(bytes(code))


ADD, SUBTRACT, DIVIDE, LESS, ADD_REAL, DIVIDE_REAL, LESS_REAL = 1, 2, 4, 12, 14, 17, 24


class Script:
    """As iv_script.Script, without a file"""
    def __init__(self, code):
        from iv_script import Script as Read
        self.code, self.statics, self.u32, self.size = code, (0,) * STATICS, lambda at: Read.u32(self, at), lambda at: Read.size(self, at)


def translated(script, overrides=(), checkpoints=None):
    """The functions of ours for a script that begins at 0"""
    program, steps, lines, variables = Program(script, NATIVES, Library.read([LIBRARY], "NOTHING\tfor this test")), Steps(), ["    start:"], Variables()
    steps.number("start")
    Part(program, Flow(script, 0, (), overrides), program.registers.frame(0, 16), lines, variables, steps, "at", "over", checkpoints).write()
    body = ["func int run_NAME(int step) {", "    var r = iv_registers();", *variables.declared(), *steps.dispatch(), "    return %d;" % OVER, *lines, "    over:", "    return %d;" % OVER, "}"]
    return program.functions, body, program.registers.count


CASES = []


def case(title, code, expected, frames, overrides=lambda places: ()):
    """expected: the numbers noted, in order; frames: how many calls it takes until it is over"""
    CASES.append((title, code, expected, frames, overrides))


case("a branch goes where its condition says", Code().enter().number(3).number(5).add(LESS).jump_if_not("no").number(1).note().jump("end").place("no").number(2).note().place("end").leave(),
     [1], 1)

THREE_ROUNDS = Code().enter().number(0).put(4).place("again").wait().get(4).note().get(4).number(1).add(ADD).put(4).get(4).number(3).add(LESS).jump_if_not("end").jump("again").place("end").leave()
case("a wait in a loop: one round in each frame, and its counter is kept", THREE_ROUNDS, [0, 1, 2], 4)

case("a loop without a wait takes a frame for each round, as GTA VI would stop otherwise",
     Code().enter().number(0).put_static(2).place("again").get_static(2).number(1).add(ADD).put_static(2).get_static(2).note().get_static(2).number(3).add(LESS).jump_if_not("end").jump("again").place("end").leave(),
     [1, 2, 3], 3)

case("whole numbers are divided as whole ones, real ones as real ones",
     Code().enter().number(7).number(2).add(DIVIDE).note().real(7.0).put(5).get(5).real(2.0).add(DIVIDE_REAL).native("NOTE_REAL", 1).leave(), [3, 350], 1)

case("two registers with real numbers are added as real ones",
     Code().enter().real(1.5).put_static(1).real(2.25).put_static(2).get_static(1).get_static(2).add(ADD_REAL).native("NOTE_REAL", 1).leave(), [375], 1)

case("a native writes into the register whose address it gets", Code().enter().local(6).native("WRITE_NINE", 1).get(6).note().leave(), [9], 1)

case("a value read before its register changes stays what it was", Code().enter().number(5).put_static(3).get_static(3).put(7).number(6).put_static(3).get(7).note().get_static(3).note().leave(), [5, 6], 1)

case("a value that a register only carries is there again after a wait", Code().enter().number(8).put(9).wait(20).get(9).note().leave(), [20, 8], 2)

WAITS_TWICE = Code().enter().number(30).call("pause").number(1).note().number(40).call("pause").number(2).note().leave().place("pause").enter(1).get(0).put(3).get(3).native("WAIT", 1).get(3).note().leave(1)
case("a function that waits, called twice, goes on behind each call", WAITS_TWICE, [30, 30, 1, 40, 40, 2], 3)

GIVES_SUM = Code().enter().number(4).number(6).call("sum").note().leave().place("sum").enter(2).get(0).get(1).add(ADD).leave(2, 1)
case("a function that does not wait gives its result at once", GIVES_SUM, [10], 1)

case("a native that takes some frames is waited for", Code().enter().native("SLOW", 0).number(1).note().leave(), [1], 3)
case("a native without effect is left out, and what follows is not", Code().enter().number(1).native("NOTHING", 1).native("GIVE_SEVEN", 0, 1).note().leave(), [7], 1)

REPLACED = Code().enter().place("from").number(1).note().place("to").number(2).note().place("last").number(3).note().leave()
case("lines by hand take the place of a stretch, and can wait and go elsewhere", REPLACED, [50, 3], 2,
     lambda places: [Override(places["from"], places["to"], ["wait;", "iv_NOTE(50);", "goto {@%x};" % places["last"]], [places["last"]], "a test")])
case("lines by hand before an instruction leave it as it is", REPLACED, [60, 1, 2, 3], 1, lambda places: [Override(places["from"], places["from"], ["iv_NOTE(60);"], [], "a test")])


def expect(title, got, wanted):
    if got != wanted:
        FAILED.append(title)
    print("ok    " + title if got == wanted else "WRONG %s: expected %s, got %s" % (title, wanted, got))


def compile_cases(work):
    parts, registers = ['script "translator_test";\nimport 0x48391b87 as s2049000;\n' + LIBRARY], 0
    for k, (_, code, _, _, overrides) in enumerate(CASES):
        functions, body, count = translated(code.script(), overrides(code.places))
        registers = max(registers, count)
        text = "\n".join([*functions.values(), *body]).replace("run_NAME", "run_%d" % k)
        for function in functions:                # each case has functions of its own
            text = text.replace("f_%x(" % function, "f_%d_%x(" % (k, function))
        parts.append(text)
    parts.append("func void begin() {\n    registers = box(s2049000[0xf84], %d);\n    notes = box(s2049000[0xf84], 100);\n    note_count = 0;\n}\nfunc int get_count() { return note_count; }\n"
                 "func int get_note(int i) { return aget(notes, i); }\nfunc void main() { begin(); }\nentry main;" % registers)
    base = os.path.join(work, "translator_test")
    with open(base + ".scr", "w") as f:
        f.write("\n".join(parts))
    subprocess.run([sys.executable, os.path.join(os.environ["SCRCC"], "scrcc.py"), "--bin", os.environ["BIN"], base + ".scr", base + ".sasm"], check=True, timeout=300)
    subprocess.run([os.path.join(os.environ["BIN"], "scrasm"), os.environ["RPF9_VM_CFG"], base + ".sasm", base + ".bin"], check=True, timeout=60, stdout=subprocess.DEVNULL)
    return base


def run_cases(base):
    os.environ.update(STORY_BIN=base + ".bin", STORY_ASM=base + ".sasm")
    sys.path.insert(0, PORT)
    from alive import alive
    from machine import signed
    machine, code, places = alive()
    call = lambda name, *given: machine.run(code, places[name], list(given))
    for k, (title, _, expected, frames, _) in enumerate(CASES):
        call("begin")
        step, taken = 0, 0
        while step != OVER and taken < FRAMES_AT_MOST:
            step, taken = signed(call("run_%d" % k, step)[0]), taken + 1
        noted = [signed(call("get_note", i)[0]) for i in range(call("get_count")[0])]
        expect(title, (noted, taken), (expected, frames))


def refusal(does):
    try:
        does()
    except Untranslatable as problem:
        return str(problem)
    return "nothing was refused"


def test_refusals():
    code = Code().enter().number(1).native("NOT_MADE_YET", 1).native("NOT_MADE_YET", 0).leave().place("end")
    about = {"name": "a_test", "function": 0, "start": 0, "end": code.places["end"], "stages": [], "result": "own0"}
    told = refusal(lambda: Translation(about, code.script(), NATIVES, Library.read([LIBRARY], "")).text("out.scr"))
    expect("a native that nobody has made stops the translation, by its name and how often it is called", "native NOT_MADE_YET, called 2 times" in told, True)
    told = refusal(lambda: translated(Code().enter().number(1).number(2).native("NOTE", 2).leave().script()))
    expect("a native called with another number of values than the library's is refused", "NOTE takes 2" in told, True)
    told = refusal(lambda: translated(Code().enter().number(1).add(39).leave().script()))
    expect("an instruction that the translator does not know is refused", "instruction 39 is not known" in told, True)


def main(work):
    os.makedirs(work, exist_ok=True)
    test_refusals()
    run_cases(compile_cases(os.path.abspath(work)))
    print("ALL AS EXPECTED" if not FAILED else "FAILED: %d" % len(FAILED))
    return bool(FAILED)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    sys.exit(main(sys.argv[1]))
