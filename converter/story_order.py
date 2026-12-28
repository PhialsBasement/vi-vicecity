"""The order of Vice City's story, read from the original's scripts: each contact keeps in a shared number how far its story is, and mob_phone.sco calls the player as numbers
get high enough. The missions are in it, the properties that the player can buy, and the jobs of the businesses. All of them, converted or not: what is not there yet has to stop what
follows it.

usage: story_order.py SCRIPTS KEY NATIVES      prints for each what it follows, and what is said on the phone before it
"""
import os
import sys
from collections import namedtuple

import iv_script
import property_sales
from describe_mission import all_missions, reader_of
from iv_code import CALL
from iv_script import TEXT
from shared_numbers import Step, stores, tests

PHONE, INTRO = "mob_phone.sco", "intro.sco"
LINE = "ADD_LINE_TO_CONVERSATION"
CALL_LENGTH = 14                                  # instructions at most from a call's words to the number that it raises
JOB = "J_%d_%d"                                   # what raises a number and is no mission of the story: a job of a business. By the number and its value

PhoneCall = namedtuple("PhoneCall", "gives needs lines")
Place = namedtuple("Place", "title after lines")


def given_by(reader, missions):
    """{Step: title}: all that a mission raises between its end and the next one's beginning; some open another contact's story too"""
    ends = [m.start for m in missions][1:] + [len(reader.script.code)]
    found = {}
    for mission, end in zip(missions, ends):
        for _, step in stores(reader, mission.end, end):
            found.setdefault(step, mission.title)
    return found


def lines_of(reader, function):
    """(voice, label) of all that a function says"""
    begin = reader.index[function]
    found = []
    for at, _ in reader.list[begin + 1:]:
        if reader.script.code[at] == iv_script.ENTER:
            break
        if reader.native(at) == LINE:
            words = [reader.text(p) for p, op in reader.list[reader.index[at] - 6:reader.index[at]] if op == TEXT]
            found.append(tuple(words[-2:]))
    return found


def phone_calls(reader):
    found, before = [], reader.function
    for at, step in stores(reader, reader.function, len(reader.script.code)):
        k = reader.index[at]
        said = [line for p, op in reader.list[k - CALL_LENGTH:k] if op == CALL for line in lines_of(reader, reader.script.u32(p + 1))]
        needs = [Step(register, value + (sign == ">")) for register, sign, value in tests(reader, before, at) if sign in (">", "==", "!=")]      # "!=": the call is passed over
        found.append(PhoneCall(step, needs, said))
        before = at
    return found


def opens_at(reader, mission):
    """The Step that a mission's own marker waits for: the last that the script tests before it"""
    waits = [Step(register, value) for register, sign, value in tests(reader, 0, mission.start) if sign == "!="]
    return waits[-1] if waits else None


class Story:
    def __init__(self, scripts, key, natives):
        read = lambda name: reader_of(os.path.join(scripts, name), key, natives)
        self.missions = all_missions(scripts, key, natives)
        self.readers = {script: read(script) for script in dict.fromkeys(m.script for m in self.missions)}
        self.gives = {}
        for script, reader in self.readers.items():
            self.gives.update(given_by(reader, [m for m in self.missions if m.script == script]))
        self.calls = {call.gives: call for call in reversed(phone_calls(read(PHONE)))}
        self.properties = property_sales.read(scripts, key, natives)
        self.sold = {one.step: one.title for one in self.properties}
        intro = read(INTRO)
        self.begun = {step for _, step in stores(intro, 0, len(intro.script.code))}      # so far it is as the first mission is over
        self.jobs = {}

    def before(self, step, title):
        """What has to be over until a shared number is so far. Calls on the phone wait for each other: each is looked at once"""
        found, waiting, seen = set(), [step], set()
        while waiting:
            step = waiting.pop()
            if step.value == 0 or step in self.begun or step in seen:
                continue
            seen.add(step)
            if step in self.gives:
                found.add(self.gives[step])
            elif step in self.sold:
                found.add(self.sold[step])
            elif step in self.calls:
                waiting += self.calls[step].needs
            else:
                found.add(self.job(step))
        return found - {title}

    def job(self, step):
        name = JOB % step
        if name not in self.jobs:
            self.jobs[name] = set()               # known from here on: numbers may wait for each other
            self.jobs[name] = self.before(Step(step.register, step.value - 1), name)
        return name

    def places(self):
        found = []
        for mission in self.missions:
            step = opens_at(self.readers[mission.script], mission)
            found.append(Place(mission.title, sorted(self.before(step, mission.title)), self.calls[step].lines if step in self.calls else []))
        for one in self.properties:
            found.append(Place(one.title, sorted(set().union(*(self.before(need, one.title) for need in one.needs))), []))
        return found + [Place(name, sorted(after), []) for name, after in self.jobs.items()]


def places(scripts, key, natives):
    return Story(scripts, key, natives).places()


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    with open(sys.argv[2], "rb") as f:
        KEY = f.read(32)
    for place in places(sys.argv[1], KEY, iv_script.native_names(sys.argv[3])):
        print(place.title, "after", place.after, "phone" if place.lines else "")
