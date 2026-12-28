"""What moves in Back Alley Brawl outside of its cutscenes, as scenes: the chef on the phone and putting it away, by the original's animations for people in the street,
and Lance's car as it was recorded, coming to the hotel and driving off. The script brings the chef and the car.

usage: scene_alley.py CARREC.img KEY ANIMATIONS PEOPLE MODELS SCENES      ANIMATIONS: amb@payphone.wad, from anim.img; PEOPLE: m_m_koreacook_01.wft, from componentpeds.img;
  MODELS: the cutscenes', for how high an ankle is; SCENES: from export_scenes.py; adds law_talk, law_out, law_come and law_go
"""
import os
import sys

import numpy as np

import iv_animation
import iv_skeleton
import vi_actor
from iv_resource import DRAWABLE, Resource
from scene_arrival import FRAMES_PER_SECOND, FRONT, MILLISECONDS, REAR, about, drive, read_recording, write_scene

CHEF, CHEF_AT, GROUND = "m_m_koreacook_01", (869.546, -37.984), 4.70      # LAWYER 0x570b; the ground by the feet in law_2c
TALKING, TURNED = 56.323, -15.994                 # degrees: his heading on the phone, and once he has seen Tommy
LIKE_HIM = "cs_chef"                              # a cutscene's cook, with the same shoes
PHONE, PHONE_BONE = "vc_mob_phone", "R_Hand"      # attached with these, metres and radians
PHONE_AT, PHONE_TURNED = (0.07, 0.052, 0.003), (3.3, 0.3, -0.45)
PHONE_GONE, NOWHERE = 1.0, (1.1, 1.1, -1.1)       # seconds after which the script puts it out of sight, and where
CAR, CAR_MOVED = "infernus", (0.0, 0.008, -0.128)                                             # the script plays both recordings with this
RECORDINGS = {"law_come": "carrec2994.rrr", "law_go": "carrec2995.rrr"}
# A person of the street has other bones than one of the cutscenes; these are the ones that vi_actor.py asks for
NAMES = {"Char": "Char", "Char_Pelvis": "Pelvis", "Char_Spine": "Spine", "Char_Spine3": "Spine1", "Char_Neck": "Neck", "Char_Head": "Head",
         "Char_L_Clavicle": "Bip01_L_Clavicle", "Char_R_Clavicle": "Bip01_R_Clavicle",
         **{"Char_%s_%s" % (side, theirs): "%s_%s" % (side, ours) for side in "LR" for theirs, ours in (
             ("UpperArm", "UpperArm"), ("Forearm", "Forearm"), ("Hand", "Hand"), ("Finger2", "Finger"), ("Thigh", "Thigh"), ("Calf", "Calf"), ("Foot", "Foot"), ("Toe0", "Toe0"))}}


def turned(axis, angle):
    return about(axis, np.array([angle]))[0]


def ankle_height(models):
    """Metres over the sole"""
    path = os.path.join(models, LIKE_HIM + ".wdr")
    skeleton = iv_skeleton.read(path)
    places, _ = iv_skeleton.place(skeleton.parents, skeleton.positions[None], skeleton.rotations[None])
    at = lambda name: places[0, skeleton.names.index(name)]
    up = vi_actor.nearest_axis(at("Head") - at("Spine"))
    return at("L_Foot") @ up - (np.array(Resource(path, DRAWABLE).read("3f", 0x20)) * up).sum()


def lowest_point(skeleton, ankle):
    """Under the soles of somebody of the street, as he is built"""
    built, _ = iv_skeleton.place(skeleton.parents, skeleton.positions[None], skeleton.rotations[None])
    at = lambda name: built[0, skeleton.names.index(name)]
    up = vi_actor.nearest_axis(at("Char_Head") - at("Char_Spine"))
    return (up * (at("Char_L_Foot") @ up - ankle)).tolist()


def person(skeleton, animation, heading, ankle, name, model, at, ground):
    """(his actor, his arrays), with the soles on the ground"""
    positions, rotations = iv_skeleton.pose(skeleton, animation)
    place, turn = animation.values(iv_animation.BODY_PLACE), animation.values(iv_animation.BODY_TURN)
    if place is not None:                        # else the root's own tracks have all of it
        positions[:, 0] = place
    if turn is not None:
        rotations[:, 0] = vi_actor.unit(turn)
    facing = turned(2, np.radians(heading))
    positions[:, 0] = iv_skeleton.rotate(facing[None], positions[:, 0])
    rotations[:, 0] = iv_skeleton.multiply(facing[None], rotations[:, 0])
    places, _ = iv_skeleton.place(skeleton.parents, positions, rotations)
    feet = [skeleton.names.index("Char_%s_Foot" % side) for side in "LR"]
    positions[:, 0] += [*at, ground + ankle - np.median(places[:, feet, 2].min(axis=1))]
    actor = {"name": name, "model": model, "in_cast": True, "lowest_point": lowest_point(skeleton, ankle),
             "bones": [{"name": NAMES.get(n, n), "id": i, "parent": p} for n, i, p in zip(skeleton.names, skeleton.ids, skeleton.parents)]}
    return actor, {name + "/positions": positions, name + "/rotations": rotations, name + "/built_positions": skeleton.positions, name + "/built_rotations": skeleton.rotations}


def phone(actor, arrays, until):
    """In his hand, until so many seconds have passed"""
    hand = [bone["name"] for bone in actor["bones"]].index(PHONE_BONE)
    places, turns = iv_skeleton.place([bone["parent"] for bone in actor["bones"]], arrays["chef-0/positions"], arrays["chef-0/rotations"])
    places, turns = places[:, hand] + iv_skeleton.rotate(turns[:, hand], np.array([PHONE_AT])), turns[:, hand]
    for axis in (2, 1, 0):
        turns = iv_skeleton.multiply(turns, turned(axis, PHONE_TURNED[axis])[None])
    places[np.arange(len(places)) >= until * FRAMES_PER_SECOND] = NOWHERE
    return {"name": PHONE + "-0", "model": PHONE, "in_cast": True, "bones": [{"name": PHONE, "id": 0, "parent": -1}]}, {
        PHONE + "-0/positions": places[:, None], PHONE + "-0/rotations": turns[:, None]}


def write_chef(scenes, name, skeleton, animation, heading, ankle, phone_until):
    actor, arrays = person(skeleton, animation, heading, ankle, "chef-0", CHEF, CHEF_AT, GROUND)
    held, its = phone(actor, arrays, phone_until)
    seconds = (animation.frames - 1) / FRAMES_PER_SECOND
    write_scene(scenes, name, seconds, [], {"offset": (*CHEF_AT, GROUND), "subtitles": [], "actors": [actor, held]}, {**arrays, **its})
    print("%s: %.2f s" % (name, seconds))


def write_drive(scenes, name, recording, car=CAR, actor=CAR + "-0", moved=CAR_MOVED, speed=1.0):
    """The car's own bone and its wheels, which are in this order in scene_vehicles.py too"""
    recorded = recording["time"] / MILLISECONDS / speed
    frames = int(recorded[-1] * FRAMES_PER_SECOND) + 1
    places, turns = drive(recording, frames, speed)
    places[:, 0] += moved
    bones = [car, *FRONT, *REAR]
    write_scene(scenes, name, (frames - 1) / FRAMES_PER_SECOND, [], {"offset": tuple(np.round(places[0, 0])), "subtitles": [], "actors": [
        {"name": actor, "model": car, "in_cast": True, "bones": [{"name": n, "id": i, "parent": -1 if i == 0 else 0} for i, n in enumerate(bones)]}]},
        {actor + "/positions": places, actor + "/rotations": turns})
    print("%s: %.2f s" % (name, recorded[-1]))


def main(carrec, key_path, animations, people, models, scenes):
    with open(key_path, "rb") as f:
        key = f.read()
    played, skeleton, ankle = iv_animation.read(animations), iv_skeleton.read_fragment(people), ankle_height(models)
    write_chef(scenes, "law_talk", skeleton, played["cellphone_talk"], TALKING, ankle, np.inf)
    write_chef(scenes, "law_out", skeleton, played["cellphone_out"], TURNED, ankle, PHONE_GONE)
    for name, recording in RECORDINGS.items():
        write_drive(scenes, name, read_recording(carrec, key, recording))


if __name__ == "__main__":
    if len(sys.argv) != 7:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
