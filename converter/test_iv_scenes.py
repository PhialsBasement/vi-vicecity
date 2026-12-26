"""Checks of the introduction's four scenes: what the game's files say against what was exported.
usage: test_iv_scenes.py CUTS MODELS SCENES     CUTS has the .cut and .wad files, SCENES is export_scenes.py's OUT, with the voices in SCENES/audio
"""
import json
import os
import subprocess
import sys
import wave

import numpy as np

import iv_animation
import iv_cutscene
import iv_skeleton
from export_scenes import FRAMES_PER_SECOND, MILLISECONDS, SCENES
from iv_audio import LINES

SHORTEST_END = 5.0                  # seconds the first animation may end before the scene does; the chair of int_a stops 3.8 s early
CAMERA_END = 2.0                    # seconds between the camera's end and the scene's
VOICE_END = 1.5                     # seconds between the last sound and the scene's end
SILENCE = 60                        # of 32768; -55 dB
UNIT_ERROR = 0.01                   # the files keep three decimals
BIND_ERROR = 0.001                  # metres
L_THIGH, L_CALF, L_FOOT, R_THIGH, R_CALF, R_FOOT = 41, 42, 43, 51, 52, 53       # bone ids
PELVIS, HEAD = 1, 5
MOUTH = range(5009, 5021)           # bone ids: lips, corners of the mouth, jaw
STRAIGHT = 0.93                     # of a leg's length, from hip to ankle
BONE_ERROR = 0.05                   # metres a bone may be from its place on its parent; Sonny's arm was off by 0.39 before it was mended
STILL = 0.01                        # metres a frame
STANDING_FRAMES = 300               # an actor with fewer isn't one who stands
# Ankles over 0, 0, 0 of NextGen's world, metres: the map's own floor there and an ankle's 10 to 13 cm. int_b is in two rooms.
FLOORS = {"int_a": (20.29,), "int_m": (9.02,), "int_d": (6.62,), "int_b": (20.29, 21.13)}
FLOOR_ERROR = 0.10
IN_THE_CAR = {("int_d", "csken-0")}        # his feet are on the car's floor
STEP = 0.5                          # metres a frame: 54 km/h, faster than anybody runs
CUT_SLACK = 1                       # frames: int_d moves its actors a frame before two of the camera's cuts
# Frames where the game's own animations put somebody elsewhere without a cut: behind the car or out of the picture.
PUT_ELSEWHERE = {"int_d": {492, 505, 888, 1438, 1439}}
CAMERA_STEP, CAMERA_TURN = 1.0, 10.0       # metres and degrees a frame
SPEAKERS = {"int_m": {"csken-0": "ABCDEFGHIJ"}, "int_b": {"cstommy-0": "BEIKNOPT", "cssonny-0": "ACDFGHJLMQRSU"}}     # whose lines are whose
LIVELIER = 5                        # times as much movement of the mouth in one's own lines as out of them

failed = []


def check(what, good, result):
    print("%s  %s: %s" % ("PASS" if good else "FAIL", what, result))
    if not good:
        failed.append(what)


def turn(rotations):
    """degrees between each frame's rotation and the next's"""
    same = np.abs((rotations[1:] * rotations[:-1]).sum(axis=-1))
    return np.degrees(2 * np.arccos(np.clip(same, 0, 1)))


def steps(positions):
    """metres between each frame and the next"""
    return np.linalg.norm(np.diff(positions, axis=0), axis=-1)


class Actor:
    def __init__(self, described, arrays):
        self.name, self.ids = described["name"], [b["id"] for b in described["bones"]]
        parents = [b["parent"] for b in described["bones"]]
        self.local = arrays[self.name + "/rotations"].astype(float)
        self.off_parent = np.linalg.norm(arrays[self.name + "/positions"] - arrays[self.name + "/built_positions"], axis=2)[:, 2:]
        self.places, _ = iv_skeleton.place(parents, arrays[self.name + "/positions"].astype(float), self.local)

    def is_person(self):
        return {L_FOOT, R_FOOT, PELVIS, HEAD} <= set(self.ids)

    def bone(self, bone_id):
        return self.places[:, self.ids.index(bone_id)]


def planted_heights(actor):
    """the ankles' heights in the frames where a leg is straight and its foot rests"""
    heights = []
    for thigh, calf, foot in ((L_THIGH, L_CALF, L_FOOT), (R_THIGH, R_CALF, R_FOOT)):
        hip, knee, ankle = (actor.bone(i) for i in (thigh, calf, foot))
        length = np.linalg.norm(hip[0] - knee[0]) + np.linalg.norm(knee[0] - ankle[0])
        straight = np.linalg.norm(hip - ankle, axis=1) > STRAIGHT * length
        rests = np.append(steps(ankle) < STILL, False)
        heights.append(ankle[straight & rests, 2])
    return np.concatenate(heights)


def check_files(name, cutscene, animations, described):
    """what the game's files say, before anything is made of it"""
    end = cutscene.duration / MILLISECONDS
    ends = {a: animations[a].frames / FRAMES_PER_SECOND for _, a in cutscene.cast}
    first = min(ends, key=ends.get)
    check("%s: every animation lasts to the scene's end at %.1f s, or %.0f s short of it" % (name, end, SHORTEST_END),
          ends[first] > end - SHORTEST_END, "the first to end is %s at %.1f s" % (first, ends[first]))
    camera = animations[cutscene.camera].frames / FRAMES_PER_SECOND
    check("%s: the camera ends within %.0f s of the scene" % (name, CAMERA_END), abs(camera - end) < CAMERA_END, "%.1f s" % camera)
    turns = [t.values for a in animations.values() for t in a.tracks if t.kind in (iv_animation.ROTATION, iv_animation.CAMERA_ROTATION)]
    worst = max(np.abs(np.linalg.norm(v, axis=1) - 1).max() for v in turns)
    check("%s: rotations have length 1" % name, worst < UNIT_ERROR, "%d tracks, off by at most %.4f" % (len(turns), worst))
    strangers = [(a["name"], t.bone) for a in described["actors"] for t in animations[a["name"]].tracks
                 if t.bone not in [b["id"] for b in a["bones"]]]
    check("%s: every animated bone is in its actor's skeleton" % name, not strangers, strangers or "%d actors" % len(described["actors"]))


def check_subtitles(name, cutscene, described):
    wanted = [i for _, _, i in cutscene.subtitles]
    texts = {s["id"]: s["text"] for s in described["subtitles"]}
    check("%s: each subtitle of the .cut has its text" % name, list(texts) == wanted and all(texts.values()), "%d of %d" % (len(texts), len(wanted)))


def check_bind(name, cutscene, models):
    worst = 0.0
    for model, _ in cutscene.cast:
        skeleton = iv_skeleton.read(os.path.join(models, model + ".wdr"))
        joined, _ = iv_skeleton.place(skeleton.parents, skeleton.positions[None], skeleton.rotations[None])
        worst = max(worst, np.abs(joined[0] - skeleton.model_positions).max())
    check("%s: joining a model's bones gives the places its file has for them" % name, worst < BIND_ERROR, "off by at most %.4f mm" % (1000 * worst))


def check_floor(name, people):
    for actor in people:
        heights = planted_heights(actor)
        if len(heights) < STANDING_FRAMES or (name, actor.name) in IN_THE_CAR:
            continue
        low, middle, high = np.percentile(heights, (5, 50, 95))
        floor = min(FLOORS[name], key=lambda f: abs(f - middle))
        check("%s: %s stands with the ankles at %.2f m" % (name, actor.name, floor), abs(middle - floor) < FLOOR_ERROR,
              "%.2f m in the middle of %d frames, 90%% of them from %.2f to %.2f" % (middle, len(heights), low, high))


def check_joints(name, people):
    worst = max(people, key=lambda a: a.off_parent.max())
    check("%s: everybody's bones stay joined" % name, worst.off_parent.max() < BONE_ERROR, "%s, %.1f cm at most" % (worst.name, 100 * worst.off_parent.max()))


def check_jumps(name, people, arrays):
    cuts = np.flatnonzero(arrays["camera/first_of_shot"])
    near_cut = {int(c) + d for c in cuts for d in range(-CUT_SLACK, CUT_SLACK + 1)}
    allowed = near_cut | PUT_ELSEWHERE.get(name, set())
    jumps = [(a.name, f + 1) for a in people for f in np.flatnonzero(steps(a.bone(PELVIS)) > STEP).tolist() if f + 1 not in allowed]
    check("%s: nobody moves more than %.1f m in a frame, but at a cut" % (name, STEP), not jumps, jumps or "%d people" % len(people))
    moved = (steps(arrays["camera/position"]) > CAMERA_STEP) | (turn(arrays["camera/rotation"]) > CAMERA_TURN)
    stray = [f + 1 for f in np.flatnonzero(moved).tolist() if f + 1 not in near_cut]
    check("%s: the camera jumps only where its own track marks a cut" % name, len(cuts) > 0 and not stray, stray or "%d cuts" % len(cuts))


def check_mouths(name, people, described):
    """the time of the animation against the time of the lines"""
    for actor in people:
        lines = SPEAKERS.get(name, {}).get(actor.name)
        if not lines:
            continue
        mouth = [i for i, bone in enumerate(actor.ids) if bone in MOUTH]
        movement = turn(actor.local[:, mouth]).sum(axis=1)
        speaking = np.zeros(len(movement), bool)
        for subtitle in described["subtitles"]:
            if subtitle["id"][-1] in lines:
                start, stop = (int(ms / MILLISECONDS * FRAMES_PER_SECOND) for ms in (subtitle["start_ms"], subtitle["start_ms"] + subtitle["length_ms"]))
                speaking[start:stop] = True
        during, otherwise = movement[speaking].mean(), movement[~speaking].mean()
        check("%s: %s's mouth moves %d times as much in the own lines" % (name, actor.name, LIVELIER), during > LIVELIER * otherwise,
              "%.1f degrees a frame, otherwise %.1f" % (during, otherwise))


def probe(path):
    """(channels, seconds) as ffprobe finds them"""
    command = ["ffprobe", "-v", "error", "-show_entries", "stream=channels,duration", "-of", "json", path]
    stream = json.loads(subprocess.run(command, capture_output=True, check=True).stdout)["streams"][0]
    return stream["channels"], float(stream["duration"])


def check_voice(name, described, folder):
    path, end = os.path.join(folder, described["audio"]), described["duration_ms"] / MILLISECONDS
    channels, seconds = probe(path)
    with wave.open(path) as sound:
        rate = sound.getframerate()
        samples = np.frombuffer(sound.readframes(sound.getnframes()), "<i2").reshape(-1, channels).astype(int)
    last = np.flatnonzero(np.abs(samples).max(axis=1) > SILENCE)[-1] / rate
    check("%s: the voices end within %.1f s of the scene's %.1f s" % (name, VOICE_END, end), channels == 2 and seconds > end and abs(last - end) < VOICE_END,
          "last sound at %.1f s, then silence to %.1f s" % (last, seconds))


def check_scene(name, cuts, models, folder):
    cutscene = iv_cutscene.read(os.path.join(cuts, name + ".cut"))
    animations = iv_animation.read(os.path.join(cuts, name + ".wad"))
    with open(os.path.join(folder, name + ".json"), encoding="utf-8") as f:
        described = json.load(f)
    arrays = dict(np.load(os.path.join(folder, name + ".npz")))
    people = [a for a in (Actor(d, arrays) for d in described["actors"]) if a.is_person()]
    check_files(name, cutscene, animations, described)
    check_bind(name, cutscene, models)
    check_subtitles(name, cutscene, described)
    check_floor(name, people)
    check_joints(name, people)
    check_jumps(name, people, arrays)
    check_mouths(name, people, described)
    check_voice(name, described, folder)


def main():
    cuts, models, folder = sys.argv[1:4]
    for name in SCENES:
        check_scene(name, cuts, models, folder)
    for line in LINES:
        channels, seconds = probe(os.path.join(folder, "audio", line + ".wav"))
        check("%s is a spoken line" % line, channels == 1 and seconds > 0.5, "%.2f s" % seconds)
    print("%d failed" % len(failed) if failed else "all passed")
    sys.exit(bool(failed))


if __name__ == "__main__":
    main()
