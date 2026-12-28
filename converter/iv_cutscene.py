"""GTA IV cutscene descriptions (.cut): text in [SECTIONS]; times in milliseconds, places in metres.
usage: iv_cutscene.py FILE.cut     prints it
"""
import re
import sys
from dataclasses import dataclass


@dataclass
class Cutscene:
    name: str                  # of its animations, voices and texts
    cast: list                 # (model, animation), in the order the effects count them
    lights: list               # animations
    camera: str                # animation
    subtitles: list            # (start, length, text id)
    offset: tuple              # where the scene's 0, 0, 0 is in the world
    duration: float
    effects: list              # (effect, cast member, bone id, start, end, position, rotation in radians)
    draw_distances: list       # (start, end, metres)
    removed: list              # (position, model): what the map has in the way
    parts: list                # the frames at which its files of animations begin, and one after its end


FRAMES_PER_SECOND, MILLISECONDS = 30, 1000


def read_sections(path):
    """The longest scenes have some sections once for each of their parts: then the people of all parts, and the time from the first part's beginning to the last one's end"""
    text = open(path, encoding="ascii").read()
    found = {}
    for name, body in re.findall(r"\[(\w+)\]\n(.*?)\[/\1\]", text, re.S):
        found.setdefault(name, []).append([line.split() for line in body.splitlines() if line.strip()])
    sections = {name: each[0] for name, each in found.items()}
    if len(found["MODELS"]) > 1:
        last_begins = int(sections["CUTSCENE_HEADER"][0][-2]) * MILLISECONDS / FRAMES_PER_SECOND
        sections["MODELS"] = list({words[2]: words for part in reversed(found["MODELS"]) for words in part}.values())
        sections["DURATION"] = [[str(last_begins + float(found["DURATION"][-1][0][0]))]]
        sections["ANIM"] = [[sections["ANIM"][0][0].rsplit("-", 1)[0]]]
    return sections


def numbers(words):
    return tuple(float(w) for w in words)


def read_effect(words):
    name, member, bone, start, end, *place = words
    return name, int(member), int(bone), int(start), int(end), numbers(place[:3]), numbers(place[3:6])


def read(path):
    s = read_sections(path)
    if numbers(s["ORIENT"][0]) != (0.0,):
        raise ValueError("%s: a turned scene is not handled" % path)
    return Cutscene(
        name=s["ANIM"][0][0],
        cast=[(model, animation) for _, model, animation in s["MODELS"]],
        lights=[words[0] for words in s["LIGHTS"]],
        camera=s["CAMERA"][0][0],
        subtitles=[(int(start), int(length), text) for start, length, text in s["TEXT"]],
        offset=numbers(s["OFFSET"][0]),
        duration=float(s["DURATION"][0][0]),
        effects=[read_effect(words) for words in s["EFFECTS"]],
        draw_distances=[numbers(words) for words in s.get("DRAW_DISTANCE", [])],
        removed=[(numbers(words[:3]), words[3]) for words in s.get("REMOVE", [])],
        parts=[int(word) for word in s["CUTSCENE_HEADER"][0]])


if __name__ == "__main__":
    print(read(sys.argv[1]))
