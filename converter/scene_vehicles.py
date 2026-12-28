"""GTA VI's own vehicles in the place of the scenes' cars and helicopter: the way of each, and how its doors and wheels turn.

Both games model a car along +y, and the moving parts' bones have the car's axes in both, so a part's turn is taken as it is."""
from dataclasses import dataclass

import numpy as np

import described
import scene_things
from iv_skeleton import rotate

DRIVEN = "car-0"                 # in a recorded drive of a described mission: the car is the scene's until its end
DOORS_AND_WHEELS = {"door_lf": "door_dside_f", "door_rf": "door_pside_f", "door_lr": "door_dside_r", "door_rr": "door_pside_r",
                    "whel_lf": "wheel_lf", "whel_rf": "wheel_rf", "whel_lr": "wheel_lr", "whel_rr": "wheel_rr"}


@dataclass
class StandIn:
    model: str
    origin: tuple                  # metres, in the original's axes from its origin: where the stand-in's origin is
    bones: dict                    # {the original's: the stand-in's}
    engine_runs: bool              # turns a helicopter's rotors: the game takes them from no clip
    preset: int                    # its paint and parts: one that Rockstar's own scenes give this model; what the name is, is not known
    is_made: bool = True           # by the scene; else the script puts a car of its own into the role
    drives_for: float = None       # seconds, after which the game has the car back; None for all of the scene


STAND_INS = {
    "cs_merced": StandIn("schafter3", (0.0, 1.796, 0.234), DOORS_AND_WHEELS, False, 0xCD4BD5B8),       # the front and rear doors' hinges lie around the original's
    "cs_chop": StandIn("maverick", (0.0, 0.606, -1.095), {}, True, 0x780CCCC7),                   # the main rotor is where the original's is
    "admiral": StandIn("schafter3", (0.0, 0.0, -0.12), DOORS_AND_WHEELS, False, 0, False, 4.5),      # its origin is 0.69 m over the road, the stand-in's 0.57
    "bobber": StandIn("nightblade2", (0.0, 0.0, 0.05), {}, False, 0, False),                      # 0.50 and 0.55 m
    "infernus": StandIn("infernus2", (0.0, 0.0, 0.05), DOORS_AND_WHEELS, False, 0, False)}      # Lance's: 0.49 and 0.54 m

TAXI_PAINT = 0x56C55834          # of stanierg2: the one that parked_cars.py gives cabs, not the police's
for SLOT, MODEL in described.scene_cars().items():
    STAND_INS[SLOT] = StandIn(MODEL, (0.0, 0.0, described.origins()[SLOT][1]), DOORS_AND_WHEELS, False, TAXI_PAINT)
for SLOT, (MODEL, UP) in described.origins().items():
    STAND_INS.setdefault(SLOT, StandIn(MODEL, (0.0, 0.0, UP), DOORS_AND_WHEELS if described.has_wheels(SLOT) else {}, False, 0, False))


@dataclass
class Vehicle:
    actor: str
    model: str
    places: np.ndarray
    turns: np.ndarray
    bones: dict
    engine_runs: bool
    preset: int
    is_made: bool
    drives_for: float


def in_scene(description, arrays):
    found = []
    for actor in description["actors"]:
        if actor["model"] not in STAND_INS:
            continue
        stand_in, names = STAND_INS[actor["model"]], [bone["name"] for bone in actor["bones"]]
        body = scene_things.parts_of(actor, arrays)[0]
        own = arrays[actor["name"] + "/rotations"].astype(float)
        bones = {theirs: scene_things.one_way_round(own[:, names.index(ours)]) for ours, theirs in stand_in.bones.items() if ours in names}
        places = body.places + rotate(body.turns, np.array([stand_in.origin]))
        found.append(Vehicle(actor["name"], stand_in.model, places, body.turns, bones, stand_in.engine_runs, stand_in.preset, stand_in.is_made, None if actor["name"] == DRIVEN else stand_in.drives_for))
    return found
