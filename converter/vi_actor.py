"""A GTA IV actor's movements for a GTA VI skeleton, whose bones have other lengths, axes and a pose of their own.

  Every bone turns away from its modelled pose as the original's does. The feet stand where the original's stand; the hips are as high
  as the legs' lengths ask. A hand of a bent arm goes where the original's is, one of a straight arm hangs from the shoulder; palm_moves()
  says how far its palm is off the original's, for what it holds. The owner has seen people this way and wants them so.
  Left out: the face. GTA IV's fingers are one piece; GTA VI's four follow it together, and the thumb stays as modelled.
"""
import json

import numpy as np

import iv_skeleton
from iv_skeleton import multiply, rotate

GROUND_BELOW_ORIGIN = 1.0             # metres, of a GTA VI person as modelled
ORIGIN_BELOW_HIPS = 0.05              # metres, about as in stock scenes
PALM = 0.6                            # of the way from the wrist to the knuckles
STRAIGHT, BENT = 0.95, 0.80           # of an arm's length, from shoulder to hand
FULL_STRETCH = 0.9995                 # of a limb's length: a knee never quite locks
HINGE_WEIGHT = 0.02                   # metres; a limb bent less than this bends as its hinge would
END_JOINT_CURL = np.radians(20)       # GTA IV has no last finger joint
UP = np.array([0.0, 0.0, 1.0])
SIDES = {"L": 1.0, "R": -1.0}

# Part of the way from one GTA IV bone's turn to the next one's: GTA VI has more joints in the back and neck.
BACK = (("SKEL_Spine0", "Hips", "Spine", 0.5), ("SKEL_Spine1", "Spine", "Spine1", 0.0), ("SKEL_Spine2", "Spine", "Spine1", 0.0),
        ("SKEL_Spine3", "Spine", "Spine1", 1 / 3), ("SKEL_Spine4", "Spine", "Spine1", 2 / 3), ("SKEL_Spine5", "Spine", "Spine1", 1.0),
        ("SKEL_Spine6", "Spine", "Spine1", 1.0), ("SKEL_Neck0", "Spine1", "Neck", 1 / 3), ("SKEL_Neck1", "Spine1", "Neck", 2 / 3),
        ("SKEL_Neck2", "Neck", "Head", 0.0), ("SKEL_Head", "Neck", "Head", 1.0))


def unit(v):
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


def inverse(q):
    return q * np.array([-1.0, -1.0, -1.0, 1.0])


def turn_of(columns):
    """The quaternions of rotation matrices (..., 3, 3)"""
    m = np.asarray(columns)
    d = np.stack([m[..., 0, 0], m[..., 1, 1], m[..., 2, 2]], axis=-1)
    whole = d.sum(axis=-1)
    squares = np.concatenate([2 * d - whole[..., None], whole[..., None]], axis=-1) + 1       # 4 x², 4 y², 4 z², 4 w²
    xy, xz, yz = (m[..., b, a] + m[..., a, b] for a, b in ((0, 1), (0, 2), (1, 2)))
    x, y, z = m[..., 2, 1] - m[..., 1, 2], m[..., 0, 2] - m[..., 2, 0], m[..., 1, 0] - m[..., 0, 1]
    rows = np.stack([np.stack(row, axis=-1) for row in ((squares[..., 0], xy, xz, x), (xy, squares[..., 1], yz, y),
                                                       (xz, yz, squares[..., 2], z), (x, y, z, squares[..., 3]))], axis=-2)
    largest = squares.argmax(axis=-1)
    return unit(np.take_along_axis(rows, largest[..., None, None], axis=-2)[..., 0, :])


def frame(first, second):
    """The turn whose x axis is `first`, and whose y axis is `second` as far as it is square to it"""
    x = unit(np.asarray(first, float))
    y = np.broadcast_to(np.asarray(second, float), x.shape)
    y = unit(y - (y * x).sum(axis=-1, keepdims=True) * x)
    return turn_of(np.stack([x, y, np.cross(x, y)], axis=-1))


def between(a, b, part):
    """Turns on the way from a to b"""
    b = np.where((a * b).sum(axis=-1, keepdims=True) < 0, -b, b)
    return unit(a + (b - a) * part)


def smooth_step(part):
    part = np.clip(part, 0, 1)
    return part * part * (3 - 2 * part)


def nearest_axis(v):
    axis = np.zeros(3)
    axis[np.abs(v).argmax()] = np.sign(v[np.abs(v).argmax()])
    return axis


class Original:
    """Where a GTA IV actor's bones are, and how each has turned away from its modelled pose"""

    def __init__(self, actor, arrays, lowest_point):
        """actor, arrays: from export_scenes.py. lowest_point: (3,) the smallest coordinates of the model"""
        get = lambda name: arrays["%s/%s" % (actor["name"], name)].astype(float)
        parents = [bone["parent"] for bone in actor["bones"]]
        self.names = {bone["name"]: i for i, bone in enumerate(actor["bones"])}
        self.places, turns = iv_skeleton.place(parents, get("positions"), get("rotations"))
        built, built_turns = iv_skeleton.place(parents, get("built_positions")[None], get("built_rotations")[None])
        self.built = built[0]
        self.turned = unit(multiply(turns, inverse(built_turns)))
        self.left = nearest_axis(self.built_at("L_Thigh") - self.built_at("R_Thigh"))
        self.up = nearest_axis(self.built_at("Head") - self.built_at("Spine"))
        self.forward = np.cross(self.left, self.up)
        ankle = self.built_at("L_Foot") @ self.up
        self.ankle_height = ankle - (lowest_point * self.up).sum()                            # up is an axis in its positive direction

    def built_at(self, bone):
        return self.built[self.names[bone]]

    def at(self, bone):
        return self.places[:, self.names[bone]]

    def turn(self, bone):
        return self.turned[:, self.names[bone]]

    def direction(self, bone, axis):
        """where an axis of the model points, by a bone's turn"""
        return rotate(self.turn(bone), axis[None])


class Skeleton:
    """A GTA VI skeleton as modelled: it looks along -y, with its left at +x"""
    left, up, forward = np.array([1.0, 0, 0]), UP, np.array([0, -1.0, 0])

    def __init__(self, bones):
        self.bones = {bone["name"]: bone for bone in bones}
        self.order = [bone["name"] for bone in bones]

    def parent(self, name):
        parent = self.bones[name]["parent"]
        return None if parent is None else self.order[parent]

    def built_at(self, name):
        return np.array(self.bones[name]["bind_place"], float)

    def built_turn(self, name):
        return np.array(self.bones[name]["bind_rotation"], float)

    def place_from_parent(self, name):
        return np.array(self.bones[name]["position"], float)

    def length(self, a, b):
        return np.linalg.norm(self.built_at(a) - self.built_at(b))


def read_skeleton(path, kind="male"):
    with open(path) as f:
        return Skeleton(json.load(f)[kind]["bones"])


class Fitting:
    """Goes from the hips outwards, so that a bone's parent is always there before it"""

    def __init__(self, original, skeleton):
        self.original, self.skeleton = original, skeleton
        self.frames = len(original.places)
        self.places, self.turns = {}, {}
        self.same_body = multiply(frame(original.left, original.up), inverse(frame(skeleton.left, skeleton.up)))

    # --- one bone

    def add(self, name, turn_from_built):
        """turn_from_built: how the bone has turned away from GTA VI's modelled pose"""
        parent = self.skeleton.parent(name)
        self.places[name] = self.places[parent] + rotate(self.turns[parent], self.skeleton.place_from_parent(name)[None])
        self.turns[name] = unit(multiply(turn_from_built, self.skeleton.built_turn(name)[None]))

    def add_like(self, name, turn):
        self.add(name, multiply(turn, self.same_body[None]))

    # --- the body

    def hips(self):
        o, s = self.original, self.skeleton
        line = unit(o.at("L_Thigh") - o.at("R_Thigh"))
        turn = multiply(frame(line, o.direction("Pelvis", o.up)), inverse(frame(o.left, o.up))[None])
        from_built = multiply(turn, self.same_body[None])
        root = s.built_at("SKEL_ROOT")
        joints = (s.built_at("SKEL_L_Thigh") + s.built_at("SKEL_R_Thigh")) / 2
        middle = (o.at("L_Thigh") + o.at("R_Thigh")) / 2 + UP * self.hips_raised()[:, None]
        self.places["SKEL_ROOT"] = middle + rotate(from_built, (root - joints)[None])
        self.turns["SKEL_ROOT"] = unit(multiply(from_built, s.built_turn("SKEL_ROOT")[None]))
        for bone in ("SKEL_Pelvis", "SKEL_Spine_Root"):
            self.add(bone, from_built)
        return turn

    def leg_length(self, side):
        thigh, calf, foot = ("SKEL_%s_%s" % (side, part) for part in ("Thigh", "Calf", "Foot"))
        return self.skeleton.length(thigh, calf) + self.skeleton.length(calf, foot)

    def ankle(self, side):
        """Where the ankle goes, for the sole to be where the original's is"""
        o, foot = self.original, side + "_Foot"
        height = self.skeleton.built_at("SKEL_%s_Foot" % side)[2] + GROUND_BELOW_ORIGIN
        return o.at(foot) + o.direction(foot, o.up) * (height - o.ankle_height)

    def hips_raised(self):
        """Metres, for the knees to be as bent as the original's"""
        o, raised = self.original, []
        for side in SIDES:
            thigh, calf, foot = (o.built_at("%s_%s" % (side, part)) for part in ("Thigh", "Calf", "Foot"))
            longer = self.leg_length(side) / (np.linalg.norm(thigh - calf) + np.linalg.norm(calf - foot))
            leg = o.at(side + "_Thigh") - o.at(side + "_Foot")
            raised.append((self.ankle(side) - o.at(side + "_Foot") + leg * (longer - 1))[:, 2])
        return np.mean(raised, axis=0)

    def back(self, hips):
        turns = {name: self.original.turn(name) for name in ("Spine", "Spine1", "Neck", "Head")}
        turns["Hips"] = hips
        for bone, first, second, part in BACK:
            self.add_like(bone, between(turns[first], turns[second], part))

    # --- arms and legs

    def limb(self, upper, lower, end, goal, original_joints, built_hinge, hinge):
        """Bends a limb so that its end is at the goal, in the original's plane. hinge: the axis that it bends about"""
        s = self.skeleton
        start = self.places[upper]
        a, b = s.length(upper, lower), s.length(lower, end)
        way = goal - start
        distance = np.clip(np.linalg.norm(way, axis=1), abs(a - b) * 1.01, (a + b) * FULL_STRETCH)[:, None]
        along = unit(way)
        first, joint, last = original_joints
        line = unit(last - first)
        side = (joint - first) - ((joint - first) * line).sum(axis=1, keepdims=True) * line + HINGE_WEIGHT * np.cross(line, hinge)
        side = unit(side - (side * along).sum(axis=1, keepdims=True) * along)
        forward = (a * a - b * b + distance ** 2) / (2 * distance)
        bend = start + along * forward + side * np.sqrt(np.maximum(a * a - forward ** 2, 0))
        axis = np.cross(side, along)
        for bone, following, from_, to in ((upper, lower, start, bend), (lower, end, bend, start + along * distance)):
            built = frame(s.built_at(following) - s.built_at(bone), built_hinge)
            self.add(bone, multiply(frame(to - from_, axis), inverse(built)[None]))

    def leg(self, side):
        o, s = self.original, self.skeleton
        thigh, calf, foot, toe = ("%s_%s" % (side, part) for part in ("Thigh", "Calf", "Foot", "Toe0"))
        self.add_joint_place("SKEL_" + thigh)
        self.limb("SKEL_" + thigh, "SKEL_" + calf, "SKEL_" + foot, self.ankle(side), (o.at(thigh), o.at(calf), o.at(foot)), s.left, o.direction(thigh, o.left))
        self.add_like("SKEL_" + foot, o.turn(foot))
        self.add_like("SKEL_" + toe, o.turn(toe))

    def add_joint_place(self, name):
        """limb() has to know where its first joint is before it can turn it"""
        parent = self.skeleton.parent(name)
        self.places[name] = self.places[parent] + rotate(self.turns[parent], self.skeleton.place_from_parent(name)[None])

    def hand_goal(self, side):
        o, s = self.original, self.skeleton
        upper, fore, hand = ("%s_%s" % (side, part) for part in ("UpperArm", "Forearm", "Hand"))
        length = np.linalg.norm(o.built_at(upper) - o.built_at(fore)) + np.linalg.norm(o.built_at(fore) - o.built_at(hand))
        ours = s.length("SKEL_" + upper, "SKEL_" + fore) + s.length("SKEL_" + fore, "SKEL_" + hand)
        reach = o.at(hand) - o.at(upper)
        bent = smooth_step((STRAIGHT - np.linalg.norm(reach, axis=1) / length) / (STRAIGHT - BENT))[:, None]
        hanging = self.places["SKEL_" + upper] + reach * ours / length
        return hanging + (o.at(hand) - hanging) * bent

    def original_palm(self, side):
        wrist = self.original.at(side + "_Hand")
        return wrist + (self.original.at(side + "_Finger") - wrist) * PALM

    def hand_shape(self, side):
        """(from the wrist to the knuckles, from the little finger's to the first one's) as modelled"""
        at = lambda finger: self.skeleton.built_at("SKEL_%s_Finger%d1" % (side, finger))
        return (at(2) + at(3)) / 2 - self.skeleton.built_at("SKEL_%s_Hand" % side), at(1) - at(4)

    def hand_turn(self, side):
        """How the hand has turned away from GTA VI's modelled pose. Palms are modelled downwards in GTA IV, with the thumb's side in front"""
        o = self.original
        fitted = multiply(frame(SIDES[side] * o.left, o.forward), inverse(frame(*self.hand_shape(side))))
        return multiply(o.turn(side + "_Hand"), fitted[None])

    def palm_from_wrist(self, side):
        return rotate(self.hand_turn(side), self.hand_shape(side)[0][None] * PALM)

    def palm_moves(self, side):
        """Metres that the palm is off the original's"""
        return self.places["SKEL_%s_Hand" % side] + self.palm_from_wrist(side) - self.original_palm(side)

    def arm(self, side):
        o, s = self.original, self.skeleton
        upper, fore, hand = ("%s_%s" % (side, part) for part in ("UpperArm", "Forearm", "Hand"))
        self.add_like("SKEL_%s_Clavicle" % side, o.turn("Bip01_%s_Clavicle" % side))
        self.add_joint_place("SKEL_" + upper)
        a, b, c = (s.built_at("SKEL_" + bone) for bone in (upper, fore, hand))
        # GTA IV's arms are modelled stretched out sideways: an elbow behind the arm bends about the vertical
        hinge = o.direction(upper, -SIDES[side] * o.up)
        self.limb("SKEL_" + upper, "SKEL_" + fore, "SKEL_" + hand, self.hand_goal(side), (o.at(upper), o.at(fore), o.at(hand)), np.cross(b - a, c - b), hinge)
        self.hand(side)

    def hand(self, side):
        bone = lambda finger, joint: "SKEL_%s_Finger%d%d" % (side, finger, joint)
        self.add("SKEL_%s_Hand" % side, self.hand_turn(side))
        self.fingers(side, bone, SIDES[side] * self.original.left, self.hand_shape(side)[1])

    def fingers(self, side, bone, outwards, across):
        o, s = self.original, self.skeleton
        from_hand = multiply(self.turns["SKEL_%s_Hand" % side], inverse(s.built_turn("SKEL_%s_Hand" % side))[None])
        first, second = side + "_Finger", "Root_%s_Finger01" % side
        second = second if second in o.names else first
        directions = [self.finger_direction(first, second, outwards), self.finger_direction(second, "Bip01_%s_Finger0Nub" % side, outwards)]
        curl = rotate(np.append(np.sin(END_JOINT_CURL / 2) * o.forward * -SIDES[side], np.cos(END_JOINT_CURL / 2)), directions[1])
        for finger in (1, 2, 3, 4):
            self.add(bone(finger, 0), from_hand)
            for joint, source, direction in ((1, first, directions[0]), (2, second, directions[1]), (3, second, curl)):
                end = min(joint + 1, 3)
                built = frame(s.built_at(bone(finger, end)) - s.built_at(bone(finger, end - 1)), across)
                self.add(bone(finger, joint), multiply(o.turn(source), multiply(frame(direction, o.forward), inverse(built))[None]))

    def finger_direction(self, start, end, otherwise):
        """as modelled; the thin models lack the end"""
        o = self.original
        if start == end or end not in o.names:
            return otherwise
        return unit(o.built_at(end) - o.built_at(start))

    # --- all

    def fit(self):
        self.back(self.hips())
        for side in SIDES:
            self.leg(side)
            self.arm(side)
        return self


def heading_of(forward):
    """The turn about the vertical that a direction asks for; a GTA VI person looks along +y"""
    angle = np.unwrap(np.arctan2(-forward[:, 0], forward[:, 1])) / 2
    return np.stack([0 * angle, 0 * angle, np.sin(angle), np.cos(angle)], axis=1)


def tracks(fitting, origin):
    """What actor_clip takes: {bone: turns from the parent}, {the root: places}, the places and turns of the person's own origin"""
    heading = heading_of(fitting.original.direction("Pelvis", fitting.original.forward))
    places = fitting.places["SKEL_ROOT"] - UP * ORIGIN_BELOW_HIPS
    parent_turn = lambda name: fitting.turns.get(fitting.skeleton.parent(name), heading)
    turns = {name: unit(multiply(inverse(parent_turn(name)), turn)) for name, turn in fitting.turns.items()}
    root = {"SKEL_ROOT": np.tile(UP * ORIGIN_BELOW_HIPS, (fitting.frames, 1))}
    return turns, root, places - origin, heading
