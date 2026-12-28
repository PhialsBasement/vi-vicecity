"""Checks the finished pack of scenes by what its archives hold: whatever a scene names has to be there.

usage: test_scene_pack.py PACK SCENES GAME_MODELS GAME_LOOKS.json MODELS SKELETON.json      MODELS: the original's; GAME_LOOKS: {model: {look: ..}} of the game's kitped_definitions, by joaat; PACK: .../pack/vicecity_scenes; SCENES: from export_scenes.py; GAME_MODELS: a list of the
  64-bit names of the people and vehicles that the game has, one a line. Needs VICERPF and RPF9_EXE.
"""
import glob
import json
import os
import struct
import subprocess
import sys
import tempfile

import numpy as np

import build_map_pack as city
import build_scene_pack
import cast
import rpf9_anim
import rpf9_animscene
import rpf9_sounds
import scene_holds
import scene_sounds
import scene_things
import scene_vehicles
import vi_actor
from rpf9_anim_write import MOVER_POSITION
from rpf9_namehash import name_hash
from pres_decode import ParsedResource
from rpf9_rename import joaat
from test_rpf9_anim_write import Resource

PLACE_ROUNDING = 0.001            # metres
HOLD_ROUNDING = 0.01              # metres
DRIVE_ROUNDING = 0.05             # metres: the way turns with the car, so its lower origin leans with it
TWO_HANDS = {"cs_delcase": 0.04}  # metres: held at both ends, it lies between the hands
NEAR_A_HAND = 0.6                 # metres
FULLY = 0.999                     # of a hold: not in the frames in which it begins or ends
HELICOPTER, ENGINE_EVENT = "cs_chop", "0xb95efa8b"


def extracted(archive, folder):
    subprocess.run([os.environ["VICERPF"], "extract", "--exe", os.environ["RPF9_EXE"], archive, "-o", folder], check=True, capture_output=True)
    return {os.path.basename(p): p for p in glob.glob(folder + "/**/*", recursive=True) if os.path.isfile(p)}


def stored(name):
    return name_hash(name)[::-1].hex()


def check(title, wrong):
    print("%s  %s%s" % ("FAIL" if wrong else "PASS", title, ": " + str(wrong[:4]) if wrong else ""))
    return not wrong


class Pack:
    def __init__(self, root, folder):
        files = lambda path: extracted(os.path.join(root, path), os.path.join(folder, os.path.basename(path)))
        prefix = "levels/" + build_scene_pack.PACK
        read = lambda path: open(path, "rb").read()
        self.scenes = {name: rpf9_animscene.read(read(path))[None] for name, path in files(prefix + "_scenes.rpf").items()}
        self.clips = {name: self.clip_names(read(path)) for name, path in files(prefix + "_clips.rpf").items()}
        self.models = {name.split(".")[0] for name in files(prefix + "_models.rpf")}
        self.movable = set().union(*(movable_models(read(path)) for name, path in files(prefix + "_metadata.rpf").items() if name.endswith(".ztyp")))
        self.maps = {name.split(".")[0] for name in files(prefix + "_metadata.rpf") if name.endswith(".zmap")}
        plain = lambda path: {name.split(".")[0]: file for name, file in files(path).items()}        # the extractor adds an ending
        self.waves = set(plain("audio/sfx/%s.rpf" % scene_sounds.WAVES))
        table = plain("audio/vicecity.metadata.rpf")
        self.sounds = rpf9_sounds.read(read(table[stored("config/%s.dat166.rel" % scene_sounds.TABLE)]))
        self.has_chunk_list = stored("config/chunklist.txt") in table

    @staticmethod
    def clip_names(data):
        resource = Resource(data, len(data))
        return {joaat(os.path.basename(a.name).removesuffix(".anim")): a for a in rpf9_anim.animations(resource)}


def scene_file(pack, name, has_clips=True):
    return pack.scenes[stored("vicecity@" + name) + ".zas"], pack.clips[stored("vicecity@" + name) + ".zcd"] if has_clips else {}


def number(text):
    return int(str(text), 16) if str(text).startswith("0x") else joaat(text)


def played_clips(scene):
    found = []
    for event in scene.events():
        for played in [event, *event.children]:
            clip = played.data.get("clip")
            if clip and number(clip["clipName"]):
                found.append((number(clip["clipDictionaryName"]), number(clip["clipName"])))
    return found


def check_helicopters(name, scene, clips, description):
    """Their engines run from the start, and their clips leave the rotors to the game: only then do these turn"""
    helicopters = [build_scene_pack.role_of(actor["name"]) for actor in description["actors"] if actor["model"] == HELICOPTER]
    if not helicopters:
        return True
    started = {number(e.entity) for e in scene.events() if e.data["_type"] == ENGINE_EVENT and e.start == 0.0}
    rotors = {joaat("rotor_main"), joaat("rotor_rear")}
    wrong = [h for h in helicopters if joaat(h) not in started or rotors & {track.bone for track in clips[joaat(h)].tracks}]
    return check("%s: the game turns the rotors of its %d helicopters" % (name, len(helicopters)), wrong)


def check_drive(name, scene, clips, description, arrays):
    """Ken's car goes the recorded way, 0.12 m lower as it is another model, and stands long before he gets out"""
    car = build_scene_pack.role_of(description["actors"][0]["name"])
    lower = np.array(scene_vehicles.STAND_INS["admiral"].origin)
    recorded = arrays[description["actors"][0]["name"] + "/positions"][:, 0] + lower
    animation = clips[joaat(car)]
    ours = animation.evaluate()[next(i for i, t in enumerate(animation.tracks) if t.kind == MOVER_POSITION)][:, :3] + np.array(description["offset"])
    off = np.linalg.norm(ours - recorded, axis=1).max()
    ok = check("%s: Ken's car goes the recorded way, %.1f m, at most %.3f m off" % (name, np.linalg.norm(np.diff(ours, axis=0), axis=1).sum(), off), [off] if off > DRIVE_ROUNDING else [])
    stands_from = int(scene_vehicles.STAND_INS["admiral"].drives_for * build_scene_pack.FRAMES_PER_SECOND)
    moved = np.ptp(ours[stands_from:], axis=0).max()
    ok &= check("%s: it stands when the game gets it back" % name, [moved] if moved > PLACE_ROUNDING * 10 else [])
    role = next(e for r, e in scene.entities.items() if number(r) == joaat(car))
    wanted = (0, struct.unpack("<Q", name_hash(scene_vehicles.STAND_INS["admiral"].model))[0])
    found = (role["createEntity"], int(role["modelHash64"], 16))
    return ok & check("%s: the script brings the car, and the scene names its model" % name, [] if found == wanted else [found])


def check_scene(pack, name, description, arrays, game_models, originals, skeleton_file):
    scene, clips = scene_file(pack, name, bool(description["actors"]) or "camera/position" in arrays)
    title = joaat("vicecity@" + name)
    played = played_clips(scene)
    ok = check("%s: all %d clips that it plays are in its file" % (name, len(played)), [c for c in played if c[0] != title or c[1] not in clips])
    made = {role: entity["modelHash64"] for role, entity in scene.entities.items() if entity.get("createEntity")}
    known = pack.models | game_models
    ok &= check("%s: all %d models that it makes exist" % (name, len(made)), [m for m in made.values() if "%016x" % int(m, 16) not in known])
    objects = {m for role, m in made.items() if scene.entities[role]["_type"] == "fwAnimSceneObjectData"}
    ok &= check("%s: all %d objects are things that can move" % (name, len(objects)), [m for m in objects if "%016x" % int(m, 16) not in pack.movable])
    sounds = [number(e["SoundSetName"]) for e in scene.entities.values() if "SoundSetName" in e]
    is_heard = description.get("is_heard", True)
    ok &= check("%s: it has %s" % (name, "one sound" if is_heard else "no sound, as nothing is heard in it"), [] if len(sounds) == is_heard else [len(sounds)])
    ok &= check("%s: its sound is in the table" % name, [hex(sound) for sound in sounds if sound not in pack.sounds.index])
    ok &= check("%s: its waves are in the archive" % name, [] if stored(name + ".awc") in pack.waves else [name])
    lines = [e.data["textLabel"] for e in scene.events() if "textLabel" in e.data]
    ok &= check("%s: it shows all %d subtitles" % (name, len(lines)), sorted(set(l["id"] for l in description["subtitles"]) ^ set(lines)))
    length = (description["frames"] - 1) / build_scene_pack.FRAMES_PER_SECOND
    ok &= check("%s: it lasts %.2f s, as the original" % (name, length), [] if abs(scene.length() - length) < PLACE_ROUNDING else [scene.length()])
    ok &= check_helicopters(name, scene, clips, description)
    if name == "int_r":
        ok &= check_drive(name, scene, clips, description, arrays)
    if not any(scene_things.is_person(actor) for actor in description["actors"]):
        return ok
    return ok & check_props(name, clips, description, arrays, originals, skeleton_file)


def movable_models(types):
    """{64-bit names of the models that are things of their own}"""
    resource = ParsedResource(types, {}, len(types))
    layout = resource.structs[city.MODEL_TYPE]
    at, found = {struct.unpack("<IIHHI", m)[0]: struct.unpack("<IIHHI", m)[1] for m in layout["members"]}, set()
    for block in resource.blocks:
        if block["type"] != city.MODEL_TYPE:
            continue
        for start in range(block["pos"], block["pos"] + block["size"], layout["size"]):
            if types[start + at[city.CLASS]] == city.THING:
                found.add("%016x" % struct.unpack_from("<Q", types, start + at[city.MODEL_NAME])[0])
    return found


def places_in(clips, part, origin):
    animation = clips[joaat(build_scene_pack.part_role(part))]
    track = next(i for i, t in enumerate(animation.tracks) if t.kind == MOVER_POSITION)
    return animation.evaluate()[track][:, :3] + origin


def held_in(parts, fitting, side):
    """0 to 1 in each frame: whether a hand holds a thing of these parts"""
    palm, turns = fitting.original_palm(side), fitting.original.turn(side + "_Hand")
    return scene_holds.held_part(np.any([scene_holds.steady_in(part.places, palm, turns, scene_holds.REACH) for part in parts], axis=0))


def check_props(name, clips, description, arrays, originals, skeleton_file):
    """What a hand holds is as far from the stand-in's palm as the original's was from its own; what nobody holds is where the original's is"""
    skeleton, origin = vi_actor.read_skeleton(skeleton_file), np.array(description["offset"])
    by_actor = {actor["name"]: build_scene_pack.fit_person(actor, arrays, skeleton, originals) for actor in description["actors"] if scene_things.is_person(actor)}
    fittings = list(by_actor.values())
    wrong, held_frames = [], 0
    parts = [part for part in scene_things.things(description, arrays) if joaat(build_scene_pack.part_role(part)) in clips]
    for part in parts:
        ours, free = places_in(clips, part, origin), np.ones(len(part.places), bool)
        if part.kind == scene_things.HUNG:                       # a gun, in the right hand all the time
            fitting = by_actor[part.actor]
            if np.abs(ours - part.places - fitting.palm_moves("R")).max() > PLACE_ROUNDING:
                wrong.append((part.name, "is not in the hand"))
            continue
        together = [other for other in parts if scene_holds.thing_of(other) == scene_holds.thing_of(part)]
        hands = [(f, s) for f in fittings for s in vi_actor.SIDES]
        held = [held_in(together, fitting, side) for fitting, side in hands]
        for (fitting, side), hold in zip(hands, held):
            palm = fitting.original_palm(side)
            near = np.linalg.norm(part.places - palm, axis=1) < NEAR_A_HAND
            free &= ~near
            others_near = np.any([np.linalg.norm(part.places - f.original_palm(s), axis=1) < NEAR_A_HAND for f, s in hands if (f, s) != (fitting, side)], axis=0)
            only_near = (held_in([part], fitting, side) > FULLY) & ~others_near
            only_held = near & (hold > FULLY) & (np.sum(held, axis=0) - hold <= 0)
            alone = only_near | only_held                        # in this hand and in no other
            held_frames += alone.sum()
            off = np.linalg.norm((ours - palm - fitting.palm_moves(side)) - (part.places - palm), axis=1)
            if part.model in scene_holds.HELD and alone.any() and np.percentile(off[alone], 95) > TWO_HANDS.get(part.model, HOLD_ROUNDING):
                wrong.append((part.name, side, float(off[alone].max())))
        lying = free & (np.linalg.norm(np.diff(part.places, axis=0, append=part.places[-1:]), axis=1) == 0)
        if free.all():                                           # it never comes near a hand: nobody could hold it, so it is compared in every frame
            held_frames += len(ours)
        if part.model not in scene_holds.HELD or free.all():
            lying = np.ones(len(ours), bool)
        if lying.any() and np.median(np.linalg.norm(ours - part.places, axis=1)[lying]) > PLACE_ROUNDING:
            wrong.append((part.name, "lies elsewhere"))
    if any(part.model in scene_holds.HELD for part in parts) and not held_frames:       # furniture is held by nobody, and compared above
        wrong.append("nothing is held, so nothing was checked")
    return check("%s: %d props are in the hands that hold them (%d frames looked at)" % (name, len(parts), held_frames), wrong)


def check_looks(pack, game_looks):
    """Everybody whom a scene makes has a look of their model's by name: without one the game picks another every time"""
    wrong, people = [], {}
    for file, scene in pack.scenes.items():
        for role, entity in scene.data["entities"].items() if isinstance(scene.data["entities"], dict) else enumerate(scene.data["entities"]):
            if entity["_type"] != "fwAnimScenePedData" or not entity["createEntity"]:
                continue
            model, look = int(str(entity["modelHash64"]), 16), "%08x" % number(entity["outfit"])
            people.setdefault(file, []).append((model, look))
    looks = {int(name_hash(name)[::-1].hex(), 16): game_looks["%08x" % joaat(name)] for name, _ in cast.CAST.values()}
    changed = {(int(name_hash(name)[::-1].hex(), 16), "%08x" % joaat(look)) for name, look in (cast.CAST[role] for role in cast.CHANGED)}
    for file, seen in people.items():
        wrong += [(file, hex(model), look) for model, look in seen if look not in looks.get(model, {})]
        wrong += [(file, "twice the same person", person) for person in set(seen) - changed if seen.count(person) > 1]
    if not people:
        wrong.append("no people were found, so nothing was checked")
    return check("all %d people that scenes make have a look of their own" % sum(map(len, people.values())), wrong)


def main(root, scenes, game_models, game_looks, originals, skeleton_file):
    with open(game_models) as f:
        known = {line.strip() for line in f}
    with tempfile.TemporaryDirectory() as folder:
        pack = Pack(root, folder)
        ok = check("the list of sound tables is there", [] if pack.has_chunk_list else ["config/chunklist.txt"])
        with open(game_looks) as f:
            ok &= check_looks(pack, json.load(f))
        for name in scene_things.SCENES:
            ok &= check_scene(pack, name, *scene_things.read_scene(scenes, name), known, originals, skeleton_file)
    print("ALL OK" if ok else "NOT OK")
    return not ok


if __name__ == "__main__":
    if len(sys.argv) != 7:
        raise SystemExit(__doc__)
    sys.exit(main(*sys.argv[1:]))
