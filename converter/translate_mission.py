"""Translates a mission of a compiled GTA IV script into one of ours: iv_flow.py finds its code, iv_code.py writes it, and stdlib/iv does what GTA IV's natives did.

What cannot be read from the script is in a description of the mission (../missions/README.md). A native, somebody's part, a line, a drive or anything else that the
mission needs and nobody has given yet ends the translation, with a list of all of them.

usage: translate_mission.py [--test] MISSION.toml SCRIPTS KEY NATIVES OUT.scr [STAGE]     SCRIPTS: the folder with the .sco; KEY, NATIVES: as in iv_script.py;
       STAGE: for tests, a script that begins as if Retry had brought the player to this stage; --test: a build for the simulator, which may lack parts that nobody has cast yet, and scenes
The result has the original's script in it and must not be published.
"""
import glob
import os
import struct
import sys
import tomllib
from collections import Counter

import iv_script
from iv_code import OVER, Library, Part, Program, Steps, Untranslatable, Variables
from iv_flow import CALL, NATIVE, Flow, Override
from mission_tables import Tables, number

STDLIB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "stdlib")


def read_library():
    sources = []
    for path in sorted(glob.glob(os.path.join(STDLIB, "iv", "*.scr"))):
        with open(path) as f:
            sources.append(f.read())
    with open(os.path.join(STDLIB, "iv", "no_effect.tsv")) as f:
        return Library.read(sources, f.read())


def read_override(about):
    code = [line.strip() for line in about["code"].strip().splitlines()]
    goes = sorted({int(part.split("}")[0], 16) for line in code for part in line.split("{@")[1:]})
    return Override(about["from"], about.get("to", about["from"]), code, goes, about["why"])


class Translation:
    def __init__(self, about, script, natives, library):
        self.about, self.script = about, script
        self.program, self.steps, self.missing, self.to_do, self.calls = Program(script, natives, library), Steps(), [], [], Counter()
        self.overrides = [read_override(o) for o in about.get("overrides", [])]
        self.frame = self.program.registers.frame(about["function"], struct.unpack_from("<H", script.code, about["function"] + 2)[0])
        self.program.seen.first_local = self.frame
        self.body, self.variables = [], Variables()

    def count_natives(self):
        """All natives that the mission calls, also in its functions; those that nobody has made yet are missing"""
        waiting, seen = [Flow(self.script, self.about["start"], [self.about["end"]], self.overrides)], set()
        while waiting:
            flow = waiting.pop()
            for places in flow.called(NATIVE).values():
                self.calls[self.program.native_at(places[0])] += len(places)
            new = set(flow.called(CALL)) - seen
            seen |= new
            waiting += [Flow(self.script, function) for function in new]
        unknown = sorted(name for name in self.calls if not self.program.library.has(name))
        self.missing += ["native %s, called %d times" % (name, self.calls[name]) for name in unknown]

    def stop_if_missing(self):
        if self.missing:
            raise Untranslatable("%s needs %d things that are not there:\n  %s" % (self.about["name"], len(self.missing), "\n  ".join(self.missing)))

    def write_mission(self):
        start, end = self.about["start"], self.about["end"]
        flow = Flow(self.script, start, [end], self.overrides)
        if end not in {after for at in flow.reached for after in flow.after(at)}:
            raise Untranslatable("no way leads from 0x%x to 0x%x" % (start, end))
        checkpoints = {stage["at"]: stage["name"].upper() for stage in self.about["stages"][1:]}
        self.missing += ["the place of stage %s: 0x%x is not reached" % (name, at) for at, name in checkpoints.items() if at not in flow.reached]
        self.stop_if_missing()
        self.steps.number("start")
        self.body += ["    start:"]
        Part(self.program, flow, self.frame, self.body, self.variables, self.steps, "at", None, checkpoints).write()
        self.body += ["    at_%x:" % end, "    iv_mission_over(aget(r, %d));" % int(self.about["result"].removeprefix("own")), "    return %d;" % OVER]

    def write_retry(self, stage):
        """What has to be there before the script can go on at a stage: stretches of the original, and lines of our own"""
        prefix = "retry_" + stage["name"]
        self.steps.number(prefix)
        self.body.append("    %s:" % prefix)
        if stage.get("again"):
            self.body.append("    iv_skip_opening();")
        for k, need in enumerate(stage.get("needs", [])):
            if isinstance(need, str):
                Part(self.program, Flow(self.script, stage["at"], [stage["at"]]), self.frame, self.body, self.variables, self.steps).write_by_hand([need])
                continue
            start, stop = need
            Part(self.program, Flow(self.script, start, [stop], self.overrides), self.frame, self.body, self.variables, self.steps, "%s_%d" % (prefix, k)).write()
            self.body.append("    %s_%d_%x:" % (prefix, k, stop))
        self.body.append("    goto start;" if stage.get("again") else "    goto at_%x;" % stage["at"])

    def head(self, try_stage):
        """What the library asks every mission (stdlib/README.md, stdlib/iv/stages.scr)"""
        about, names = self.about, [stage["name"] for stage in self.about["stages"]]
        kept = [(register, value) for register, value in enumerate(self.script.statics) if value]
        retries = ["    if (stage == %s) {\n        return %d;\n    }" % (name.upper(), self.steps.number("retry_" + name)) for name in names[1:]]
        gives = lambda kind, name, value: "func %s %s { return %s; }" % (kind, name, value)
        return "\n".join([
            *("const int %s = 0x%08x;" % (name.upper(), number("%s/%s" % (about["name"], name))) for name in names),
            gives("int", "mission_hash()", "0x%08x" % number(about["name"])), gives("int", "mission_title()", "0x%08x" % number(about["title"])),
            gives("int", "mission_reward()", about["reward"]), gives("int", "first_stage()", (try_stage or names[0]).upper()), gives("int", "last_stage()", names[-1].upper()),
            gives("bool", "is_tried()", str(bool(try_stage)).lower()), gives("int", "register_count()", self.program.registers.count), gives("var", "make_stage(var stage)", "iv_make_stage(int(stage))"),
            "func void at_mission_end(Mission mission) { }",
            "func var mission_stages() {", "    var stages = stage_list(%d);" % len(names), *("    aset(stages, %d, %s);" % (k, name.upper()) for k, name in enumerate(names)), "    return stages;", "}",
            "func void set_registers() {", *("    iv_put(%d, %d);" % pair for pair in kept), "}",
            "func int retry_step(int stage) {", *retries, "    return 0;", "}"])

    def text(self, out, try_stage=None, is_test=False):
        self.count_natives()
        self.stop_if_missing()
        self.write_mission()
        for stage in self.about["stages"][1:]:
            self.write_retry(stage)
        tables = Tables(self.about, self.program.seen)
        told = tables.text()
        self.missing += tables.missing
        self.to_do = sorted(set(tables.to_do))
        if not is_test:
            self.missing += self.to_do
        self.stop_if_missing()
        library = os.path.relpath(STDLIB, os.path.dirname(os.path.abspath(out)))
        return "\n\n".join([
            "// Made by converter/translate_mission.py from GTA IV's %s: never change it here, and never publish it." % self.about["script"],
            'script "%s";' % self.about["name"], 'include "%s/mission.scr";\ninclude "%s/iv/iv.scr";' % (library, library),
            self.head(try_stage), told, *self.program.functions.values(),
            "func int run_mission(int step) {\n    var r = iv_registers();\n%s\n    return %d;\n%s\n}" % ("\n".join(self.variables.declared() + self.steps.dispatch()), OVER, "\n".join(self.body)),
            "func void main(var launched) { start_mission_script(launched); }\nentry main;\n"])


def main(is_test, description, scripts, key, natives, out, try_stage=None):
    with open(description, "rb") as f:
        about = tomllib.load(f)
    with open(key, "rb") as f:
        script = iv_script.Script(os.path.join(scripts, about["script"]), f.read(32))
    translation = Translation(about, script, iv_script.native_names(natives), read_library())
    try:
        text = translation.text(out, try_stage, is_test)
    except Untranslatable as problem:
        raise SystemExit(str(problem))
    with open(out, "w") as f:
        f.write(text)
    if translation.to_do:
        with open(out + ".todo", "w") as f:
            f.write("\n".join(translation.to_do) + "\n")
    unused = sum(name in translation.program.library.without_effect for name in translation.calls)
    print("%s: %d kinds of natives, %d of them without effect; %d overrides, %d stages, %d places to go on, %d registers" % (
        about["name"] + (", a test build that lacks %d things" % len(translation.to_do) if translation.to_do else ""), len(translation.calls), unused, len(translation.overrides), len(about["stages"]), len(translation.steps.labels), translation.program.registers.count))


if __name__ == "__main__":
    GIVEN = [argument for argument in sys.argv[1:] if argument != "--test"]
    if len(GIVEN) not in (5, 6):
        raise SystemExit(__doc__)
    main("--test" in sys.argv, *GIVEN)
