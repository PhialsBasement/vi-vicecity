"""The things in the introduction's scenes: every part of a model that moves by itself, and where it is.

  Two scenes also animate a copy of Sonny's room that is not in their cast: the original does not show it, as the city has the room (vc_cut_int).
  A swivel chair's seat and base are one mesh on the base's bone, but the scenes turn and tilt the seat's own bone: the seat goes with that.
  The gunmen's guns are part of their bodies: they are cut out, as the stand-ins have none.
  Writes what the map converter reads: OUT/city.tsv with a line for each part (kinds: iv_pieces.h; the index is its bone), OUT/wdr with the models, and
  OUT/wtd with the same files, as each holds its own textures; OUT/lights.tsv with the scenes' lights, on the set they shine in.
  Cortez' yacht is a boat in GTA IV, which its script WORLD freezes at its berth. Here it stands there, as a set of its own that a script shows (SHIP).
usage: scene_things.py SCENES MODELS OUT      SCENES: from export_scenes.py
"""
import json
import os
import shutil
import sys
from dataclasses import dataclass, replace

import numpy as np

import described
import iv_skeleton
from scene_talk import TALKS

BY_HAND = ("int_a", "int_m", "int_d", "int_b", "int_r", "int_l", "law_1a", "law_1b", "law_2a", "law_2b", "law_2c", "law_r", "law_talk", "law_out", "law_come", "law_go", *TALKS,
          "t_passed")                  # int_r, int_l and law_r from scene_arrival.py, the next four from scene_alley.py
SCENES = BY_HAND + described.scenes(BY_HAND)
FEWEST_PERSON_BONES = 24
STILL = 0.002                          # metres, and as much of a quaternion: what a thing may move and count as standing
SHOWN_FROM = 300                       # metres
SHIP, SHIP_SEEN_FROM = "ship", 1200
STOCK_VEHICLES = ("cs_merced", "cs_chop", "admiral", "bobber", "infernus") + tuple(described.driven_cars()) + tuple(described.scene_cars())      # GTA VI's own in place of these (scene_vehicles.py); the plane stays the original
LIT = ("cs_mbtbemp",)                 # a light belongs to a model: Sonny's table, which the scene's one light hangs over
CHAIR, CHAIR_BASE, CHAIR_SEAT = "cs_schair", 1, 2        # its bones
WHOLE, LOWER, UPPER, HUNG, SOLID, FLOATING = "p", "l", "u", "h", "s", "f"           # kinds of parts; the last is whole, and as solid as it looks
ARMED = ("csassa", "csassb", "csassc")
BORDER = "vc_pinkk"                   # the texture of what floats, from make_border.py
GUN_HAND = "R_Hand"
SPOT, LIGHT_STRENGTH = 2, 11.2         # as the city's lamps indoors; the scene's own value has another measure
CONE, REACH, COLOUR, TARGET = "light 0x8c", "light 0x8e", "light colour", "light target"


@dataclass
class Part:
    actor: str
    model: str
    bone: int
    places: np.ndarray                 # (frames, 3) in the world
    turns: np.ndarray                  # (frames, 4) x, y, z, w
    kind: str = WHOLE

    @property
    def name(self):
        return "%s_%d%s" % (self.model, self.bone, "" if self.kind == WHOLE else self.kind)

    @property
    def stands(self):
        return max(np.ptp(self.places, axis=0).max(), np.ptp(self.turns, axis=0).max()) < STILL


def read_scene(folder, name):
    with open(os.path.join(folder, name + ".json"), encoding="utf-8") as f:
        return json.load(f), np.load(os.path.join(folder, name + ".npz"))


def is_person(actor):
    return len(actor["bones"]) >= FEWEST_PERSON_BONES and actor["model"] not in STOCK_VEHICLES      # a car of the street has as many


def one_way_round(turns):
    """q and -q are the same turn: each on the side of the first"""
    return np.where((turns @ turns[0])[:, None] < 0, -turns, turns)


def parts_of(actor, arrays):
    places, turns = iv_skeleton.place([bone["parent"] for bone in actor["bones"]], arrays[actor["name"] + "/positions"].astype(float),
                                      arrays[actor["name"] + "/rotations"].astype(float))
    parts = [Part(actor["name"], actor["model"], i, places[:, i], one_way_round(turns[:, i])) for i in range(len(actor["bones"]))]
    if actor.get("floats"):
        return [replace(parts[0], kind=FLOATING)]
    if actor["model"] == CHAIR:
        seat, base = parts[CHAIR_SEAT], parts[CHAIR_BASE]
        return [replace(base, kind=LOWER), Part(seat.actor, seat.model, CHAIR_BASE, seat.places, seat.turns, UPPER)]
    return parts


def gun_of(actor, arrays):
    """The gun in a gunman's hand. Its model is as in the body, so it is placed by how the hand has turned and gone from its modelled place"""
    names, parents = [bone["name"] for bone in actor["bones"]], [bone["parent"] for bone in actor["bones"]]
    hand, get = names.index(GUN_HAND), lambda name: arrays["%s/%s" % (actor["name"], name)].astype(float)
    places, turns = iv_skeleton.place(parents, get("positions"), get("rotations"))
    built, built_turns = iv_skeleton.place(parents, get("built_positions")[None], get("built_rotations")[None])
    turned = iv_skeleton.multiply(turns[:, hand], built_turns[:, hand] * [-1, -1, -1, 1])
    return Part(actor["name"], actor["model"], hand, places[:, hand] - iv_skeleton.rotate(turned, built[:, hand]), one_way_round(turned), HUNG)


def things(description, arrays):
    shown = [actor for actor in description["actors"] if actor["in_cast"]]
    parts = [part for actor in shown if not is_person(actor) and actor["model"] not in STOCK_VEHICLES for part in parts_of(actor, arrays)]
    return parts + [gun_of(actor, arrays) for actor in shown if actor["model"] in ARMED]


def city_line(scene, part, seen_from=SHOWN_FROM):
    """As iv_city writes it: the rotation is stored the other way round"""
    turn = part.turns[0] * [-1, -1, -1, 1]
    return "\t".join([scene, str(part.bone), part.model, part.model, part.kind, *("%.4f" % v for v in part.places[0]), *("%.6f" % v for v in turn), str(seen_from), "0", "0", "0"])


def light_line(light, holder):
    values = light["values"]
    place = np.array(values["translation"])
    towards = np.array(values[TARGET]) - place
    towards /= np.linalg.norm(towards)
    place = iv_skeleton.rotate(holder.turns[0] * [-1, -1, -1, 1], place - holder.places[0])
    half = values[CONE][0] / 2
    numbers = [*place, *towards, *(round(255 * c) for c in values[COLOUR]), LIGHT_STRENGTH, values[REACH][0], half / 2, half]
    return "\t".join([holder.name, str(SPOT), *("%g" % n for n in numbers)])


def ship():
    """The hull alone: the script turns off the one extra part, and the rest is under water. By the script it is at -3.0 metres, where the game then moves it up by what it takes
    for its size; by the feet and tables of law_1b, which are on its deck, it is at 2.0"""
    return Part("tuga-0", "tuga", 0, np.array([[54.0, -789.9, 2.0]]), np.array([[0.0, 0.0, 0.0, 1.0]]), SOLID)


def main(scenes, models, out):
    for folder in ("wdr", "wtd"):
        os.makedirs(os.path.join(out, folder), exist_ok=True)
    lines, lights, used = [], [], set()
    for name in SCENES:
        description, arrays = read_scene(scenes, name)
        parts = things(description, arrays)
        lines += [city_line(name, part) for part in parts]
        used |= {part.model for part in parts}
        lights += [light_line(light, next(part for part in parts if part.model in LIT)) for light in description["lights"]]
        print("%s: %d parts, %d of them stand" % (name, len(parts), sum(part.stands for part in parts)))
    lines.append(city_line(SHIP, ship(), SHIP_SEEN_FROM))
    os.makedirs(os.path.join(out, "wft"), exist_ok=True)
    shutil.copyfile(os.path.join(models, "tuga.wft"), os.path.join(out, "wft", "tuga.wft")), shutil.copyfile(os.path.join(models, "tuga.wtd"), os.path.join(out, "wtd", "tuga.wtd"))
    for model in used:
        kind = "wdr" if os.path.exists(os.path.join(models, model + ".wdr")) else "wft"
        shutil.copyfile(os.path.join(models, "%s.%s" % (model, kind)), os.path.join(out, kind, "%s.%s" % (model, kind)))
        own = os.path.join(models, model + ".wtd")               # a thing of the city has its textures beside it
        shutil.copyfile(own if os.path.exists(own) else os.path.join(models, "%s.%s" % (model, kind)), os.path.join(out, "wtd", model + ".wtd"))
    if any("\t%s\t" % FLOATING in line for line in lines):
        shutil.copyfile(os.path.join(models, BORDER + ".wtd"), os.path.join(out, "wtd", BORDER + ".wtd"))
    with open(os.path.join(out, "city.tsv"), "w") as f:
        f.write("file\tindex\tmodel\ttextures\tkind\tx\ty\tz\tqx\tqy\tqz\tqw\tdraw_distance\tfar_distance\thours\tflags\n" + "\n".join(lines) + "\n")
    with open(os.path.join(out, "lights.tsv"), "w") as f:
        f.write("".join(line + "\n" for line in lights))


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
