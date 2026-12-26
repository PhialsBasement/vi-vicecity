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


def read_sections(path):
    text = open(path, encoding="ascii").read()
    return {name: [line.split() for line in body.splitlines() if line.strip()]
            for name, body in re.findall(r"\[(\w+)\]\n(.*?)\[/\1\]", text, re.S)}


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
        draw_distances=[numbers(words) for words in s["DRAW_DISTANCE"]],
        removed=[(numbers(words[:3]), words[3]) for words in s.get("REMOVE", [])])


if __name__ == "__main__":
    print(read(sys.argv[1]))
