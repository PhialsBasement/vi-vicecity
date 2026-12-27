"""Checks that Cortez' yacht is solid where it has to be: under the feet of the people on it.

usage: test_ship.py MODEL.zdr SCENES      MODEL: tuga_0s from convert_models; SCENES: from export_scenes.py
Reads the collision out of the finished model, by the layout in vi_collision.c."""
import struct
import sys

import numpy as np

import scene_things
from test_iv_scenes import L_CALF, L_FOOT, L_THIGH, R_CALF, R_FOOT, R_THIGH, STILL, STRAIGHT, Actor, steps

SCENE = "law_1b"
PAGE_BASE = 0x50000000
MODEL_COLLISION = 0xC8
CHILDREN, CHILD_COUNT = 0x70, 0x98
ROWS, STEP, MIDDLE, VERTICES, VERTEX_COUNT, ROW_COUNT = 0x88, 0x90, 0xA0, 0xB0, 0xD0, 0xD4
ANKLE = (0.05, 0.25)              # metres over the ground: bare feet to high heels
LOOKED_BELOW = 1.0                # metres
STAIRS = ((52.7, 55.3), (-794.7, -788.5))        # x and y of the stairwell (t_yt_steps): the original has Diaz and his men wait in it, not quite on the steps
SUNK = "cs_dgoonb-0"                            # the original's animation has him some 10 cm in the deck
LEAST_RIGHT = 0.95                # of the places where a foot stands


def triangles_of(path):
    with open(path, "rb") as f:
        data = f.read()
    get = lambda form, at: struct.unpack_from("<" + form, data, at)
    pointer = lambda at: get("Q", at)[0] - PAGE_BASE
    root, found = pointer(MODEL_COLLISION), []
    children = pointer(root + CHILDREN)
    for i in range(get("H", root + CHILD_COUNT)[0]):
        mesh = pointer(children + 8 * i)
        corners = np.frombuffer(data, "<i2", 3 * get("I", mesh + VERTEX_COUNT)[0], pointer(mesh + VERTICES)).reshape(-1, 3)
        places = corners * np.array(get("3f", mesh + STEP)) + np.array(get("3f", mesh + MIDDLE))
        rows = np.frombuffer(data, "<u2", 8 * get("I", mesh + ROW_COUNT)[0], pointer(mesh + ROWS)).reshape(-1, 8)
        found.append(places[rows[:, 2:5]])
    return np.concatenate(found)


def height_over(triangles, place):
    """From a place down to the first triangle under it, or None"""
    a, b, c = (triangles[:, i] for i in range(3))
    area = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (b[:, 1] - a[:, 1])
    flat = np.abs(area) > 1e-9
    a, b, c, area = a[flat], b[flat], c[flat], area[flat]
    u = ((place[0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (place[1] - a[:, 1])) / area
    v = ((b[:, 0] - a[:, 0]) * (place[1] - a[:, 1]) - (place[0] - a[:, 0]) * (b[:, 1] - a[:, 1])) / area
    under = (u >= 0) & (v >= 0) & (u + v <= 1)
    drop = place[2] - (a[:, 2] + u * (b[:, 2] - a[:, 2]) + v * (c[:, 2] - a[:, 2]))[under]
    drop = drop[(drop > 0) & (drop < LOOKED_BELOW)]
    return drop.min() if len(drop) else None


def standing_feet(actor):
    """One place for each time that a foot rests with its leg straight, but for those on the stairs: who sits or is in the middle of a step has them in the air"""
    for thigh, calf, foot in ((L_THIGH, L_CALF, L_FOOT), (R_THIGH, R_CALF, R_FOOT)):
        hip, knee, ankle = actor.bone(thigh), actor.bone(calf), actor.bone(foot)
        length = np.linalg.norm(hip[0] - knee[0]) + np.linalg.norm(knee[0] - ankle[0])
        stands = (np.linalg.norm(hip - ankle, axis=1) > STRAIGHT * length) & np.append(steps(ankle) < STILL, False)
        for begin in np.flatnonzero(stands & ~np.append(False, stands[:-1])):
            if not all(low < v < high for v, (low, high) in zip(ankle[begin], STAIRS)):
                yield ankle[begin]


def main(model, scenes):
    triangles = triangles_of(model) + scene_things.ship().places[0]
    description, arrays = scene_things.read_scene(scenes, SCENE)
    people = [Actor(a, arrays) for a in description["actors"] if scene_things.is_person(a) and a["name"] != SUNK]
    print("%d triangles, %d people" % (len(triangles), len(people)))
    right, looked_at, misses = 0, 0, []
    for actor in people:
        heights = [height_over(triangles, place) for place in standing_feet(actor)]
        good = sum(h is not None and ANKLE[0] < h < ANKLE[1] for h in heights)
        some = [h for h in heights if h is not None]
        print("%-14s %3d of %3d standing feet on the deck, median %s m" % (actor.name, good, len(heights), "%.2f" % np.median(some) if some else "-"))
        for h, place in zip(heights, standing_feet(actor)):
            if h is None or not ANKLE[0] < h < ANKLE[1]:
                misses.append((actor.name, h and round(float(h), 2), [round(float(v), 1) for v in place]))
        right, looked_at = right + good, looked_at + len(heights)
    passed = looked_at > 0 and right >= LEAST_RIGHT * looked_at
    print("%s  who stands has the solid deck underfoot: %d of %d" % ("PASS" if passed else "FAIL", right, looked_at))
    for miss in misses[:20]:
        print("      not on it: %s, %s m over it, at %s" % miss)
    return passed


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    sys.exit(not main(*sys.argv[1:]))
