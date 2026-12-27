"""What the people of a scene hold goes with their hands: a stand-in's arms have other lengths, so its hand is not always where the original's is.

A thing is held while it hardly moves in the original's hand. Then it is moved by as much as the stand-in's palm is off the original's; its turn
is the original's, as the hand's is. What rides on something held, such as glasses on a tray, goes with that.
"""
import numpy as np

import scene_things
import vi_actor
from iv_skeleton import rotate

REACH = 0.20                          # metres from the palm to what is held
STEADY = 0.004                        # metres a frame that it may move in the hand
RIDES_WITHIN = 0.35                   # metres from the middle of what it rides on
LONGEST_SLIP, FEWEST_HELD = 12, 5     # frames: a shorter pause in a hold is none, a shorter hold is none
EASE = 9                              # frames in which a hold begins and ends
CARRIERS = ("cs_svntray",)
HELD = CARRIERS + ("cs_drink", "cs_brfcase", "cs_delcase", "cs_colphon", "cs_plyphon", "cs_guncolt", "vc_mob_phone")      # not a chair, though a hand lies on its arm rest
# Parts that are one thing: a case's halves open, but stay together.
HALVES = {"cs_brfcase": {1: "a", 3: "a", 5: "a", 2: "b", 4: "b", 6: "b"}, "cs_delcase": {1: "a", 2: "a"}}


def runs(mask):
    """[(first, one after the last)] of the true stretches"""
    edges = np.flatnonzero(np.diff(np.concatenate([[False], mask, [False]]).astype(int)))
    return list(zip(edges[::2], edges[1::2]))


def held_part(mask):
    """0 to 1 in each frame, without short slips and touches, and eased"""
    mask = mask.copy()
    for start, end in runs(~mask):
        if 0 < start and end < len(mask) and end - start <= LONGEST_SLIP:
            mask[start:end] = True
    for start, end in runs(mask):
        if end - start < FEWEST_HELD:
            mask[start:end] = False
    padded = np.pad(mask.astype(float), EASE // 2, mode="edge")
    return np.convolve(padded, np.ones(EASE) / EASE, mode="valid")


def steady_in(places, carrier_places, carrier_turns, within):
    """Where a thing is near another one and hardly moves in its axes"""
    seen = rotate(vi_actor.inverse(carrier_turns), places - carrier_places)
    moved = np.linalg.norm(np.diff(seen, axis=0, append=seen[-1:]), axis=1)
    return (np.linalg.norm(seen, axis=1) < within) & (moved < STEADY)


def thing_of(part):
    return part.actor, HALVES.get(part.model, {}).get(part.bone, "")


def held_by_hands(parts, fittings):
    """How far a thing's parts go with the hands that hold it, in each frame"""
    total, moved = np.zeros(len(parts[0].places)), np.zeros_like(parts[0].places)
    for fitting in fittings:
        for side in vi_actor.SIDES:
            turns, palm = fitting.original.turn(side + "_Hand"), fitting.original_palm(side)
            held = held_part(np.any([steady_in(part.places, palm, turns, REACH) for part in parts], axis=0))
            total += held
            moved += held[:, None] * fitting.palm_moves(side)
    return moved / np.maximum(total, 1)[:, None]


def moves(parts, fittings):
    """{(actor, bone): metres that the part goes away from where the original's is}. fittings: {actor: Fitting}"""
    things, guns = {}, [part for part in parts if part.kind == scene_things.HUNG]
    for part in [part for part in parts if part.kind != scene_things.HUNG]:
        things.setdefault(thing_of(part), []).append(part)
    moved = {thing: held_by_hands(group, fittings.values()) if group[0].model in HELD else np.zeros_like(group[0].places) for thing, group in things.items()}
    for carrier in [part for part in parts if part.model in CARRIERS]:
        for thing, group in things.items():
            if group[0].model in CARRIERS or group[0].model not in HELD:
                continue
            rides = held_part(steady_in(group[0].places, carrier.places, carrier.turns, RIDES_WITHIN))[:, None]
            moved[thing] = moved[thing] * (1 - rides) + moved[thing_of(carrier)] * rides
    gone = {(part.actor, part.bone): moved[thing_of(part)] for part in parts if part.kind != scene_things.HUNG}
    gone.update({(gun.actor, gun.bone): fittings[gun.actor].palm_moves("R") for gun in guns})
    return gone
