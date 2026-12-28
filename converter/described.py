"""What all described missions of the game need in the packs: read from the folder VC_DESCRIPTIONS (describe_mission.py), nothing without it. The lists of the missions made by
hand are in scene_things.py, scene_talk.py, scene_texts.py and build_offers.py, and come before these."""
import glob
import os
import tomllib

import iv_skeleton

WHEEL_RADIUS = 0.34                               # metres, of GTA IV's cars, within 0.03
FRONT_WHEEL = "wheel_lf"
CAR_LIST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "parked_cars.tsv")


def read_all(*pattern):
    found = []
    for path in sorted(glob.glob(os.path.join(os.environ.get("VC_DESCRIPTIONS", os.devnull), *pattern))):
        with open(path, "rb") as f:
            found.append(tomllib.load(f))
    return found


def missions():
    return read_all("*.toml")


def everything():
    """The missions, and what is described like one but is none: the properties for sale (property_sales.py)"""
    return missions() + read_all("sales", "*.toml")


def scenes_of(about):
    """All scenes of a mission, each once"""
    names = [*about.get("cutscenes", {}), *about.get("lines", {}), *("t_" + voice.lower() for voice, _ in about.get("call", []))]
    return names + [one["scene"] for table in ("animations", "drives", "sounds", "pickups", "objects") for one in about.get(table, {}).values() if "scene" in one]


def scenes(known):
    """All that are not known yet"""
    return tuple(name for name in dict.fromkeys(name for about in everything() for name in scenes_of(about)) if name not in known)


def texts():
    return tuple(dict.fromkeys(text for about in everything() for text in about.get("texts", [])))


def own_texts():
    """{label: text}: the original's with a number put in, which our texts cannot take"""
    return {label: text for about in everything() for label, text in about.get("own_texts", {}).items()}


def pictures():
    return {"vc_" + name: picture for about in everything() for name, picture in about.get("pictures", {}).items()}


def scene_cars():
    """{GTA IV's car in a cutscene: GTA VI's in its place}"""
    return {slot: car for about in everything() for slot, car in about.get("scene_cars", {}).items()}


def driven_cars():
    """{GTA IV's car in a recorded drive: GTA VI's in its place}"""
    return {drive["car"]: about["cast"][drive["car"]]["car"] for about in missions() for drive in about.get("drives", {}).values() if drive.get("car")}


def skeleton_of(slot):
    return iv_skeleton.read_fragment(os.path.join(os.environ["VC_VEHICLES"], slot + ".wft"))


def has_wheels(slot):
    """Not a boat"""
    return FRONT_WHEEL in skeleton_of(slot).names


def height_of(slot):
    """Metres from the road to a GTA IV car's origin"""
    skeleton = skeleton_of(slot)
    places, _ = iv_skeleton.place(skeleton.parents, skeleton.positions[None], skeleton.rotations[None])
    return WHEEL_RADIUS - places[0, skeleton.names.index(FRONT_WHEEL), 2]


def origins():
    """{GTA IV's car: (GTA VI's, metres from GTA IV's origin up to its own)}; a boat has it at the water in both"""
    with open(CAR_LIST) as f:
        heights = {row[2]: float(row[3]) for row in (line.split("\t") for line in f if line[0] != "#")}
    return {slot: (model, heights[model] - height_of(slot) if has_wheels(slot) else 0.0) for slot, model in {**driven_cars(), **scene_cars()}.items()}
