"""The original's cutscenes in one place each: OUT/NAME.npz has the arrays, OUT/NAME.json the rest. Metres, in GTA IV's world.

  frames are 1/30 s apart, from 0 to the scene's duration; who has a shorter animation stays in its last frame. All rotations x, y, z, w.
  The game's own frame 0 has everybody as modelled, at some other place; here it is the same as frame 1
  arrays   camera/position (frames, 3), camera/rotation (frames, 4): it looks along its +Y, with +Z up
           camera/field_of_view (frames) degrees, from top to bottom; camera/first_of_shot (frames) true where the picture cuts
           ACTOR/positions (frames, bones, 3): the root's in the world, any other bone's from its parent; ACTOR/rotations (frames, bones, 4)
           from the parent, the root's in the world; ACTOR/built_positions (bones, 3), ACTOR/built_rotations (bones, 4) the pose as modelled
usage: export_scenes.py CUTS MODELS american.gxt OUT     the voices are in OUT/audio, from iv_audio.py
"""
import json
import os
import sys

import numpy as np

import iv_animation
import iv_cutscene
import iv_skeleton
import iv_text
import scene_alley

SCENES = ("int_a", "int_m", "int_d", "int_b", "law_1a", "law_1b", "law_2a", "law_2b", "law_2c")
# The building site and the factory as they blow up: hundreds of parts that fly, too many for a scene. The map's own are there, and change in the blast (../stdlib/blasts.scr)
LEFT_OUT = ("cs_destrbuild", "cs_smoke", "cs_destr2builddam", "cs_destr2buildnorm")
MILLISECONDS = 1000.0
FRAMES_PER_SECOND = iv_animation.FRAMES_PER_SECOND


def fill(values, frames):
    """the scene's frames out of an animation's: without its frame 0, and with its last one held"""
    return values[np.clip(np.arange(frames), 1, len(values) - 1)]


def export_camera(animation, offset, frames):
    get = lambda kind: fill(animation.values(kind), frames)
    rotations = get(iv_animation.CAMERA_ROTATION)
    before_cut = animation.values(iv_animation.LAST_BEFORE_CUT)[:, 0] > 0
    before_cut[-1] = False                                          # the end is marked as well
    return {"position": get(iv_animation.CAMERA_POSITION) + offset,
            "rotation": rotations / np.linalg.norm(rotations, axis=1, keepdims=True),
            "field_of_view": get(iv_animation.FIELD_OF_VIEW)[:, 0],
            "first_of_shot": fill(np.roll(before_cut, 1), frames)}


def export_actor(skeleton, animation, offset, frames):
    positions, rotations = iv_skeleton.pose(skeleton, animation)
    positions[:, 0] += offset
    return {"positions": fill(positions, frames), "rotations": fill(rotations, frames),
            "built_positions": skeleton.positions, "built_rotations": skeleton.rotations}


def common_names(names):
    """One of the people, Cortez, has other names for the bones that all others have"""
    if "Root_Pelvis" not in names:
        return names
    others = {"Root_%s_%s" % (side, his): theirs % side for side in "LR" for his, theirs in (("Clavicle", "Bip01_%s_Clavicle"), ("Finger0", "%s_Finger"), ("Finger01", "Root_%s_Finger01"))}
    return [others.get(name, name.removeprefix("Root_")) for name in names]


def describe_actor(model, name, skeleton, animation, in_cast):
    bones = [{"name": n, "id": i, "parent": p} for n, i, p in zip(common_names(skeleton.names), skeleton.ids, skeleton.parents)]
    return {"name": name, "model": model, "in_cast": in_cast, "animated_frames": animation.frames, "bones": bones}


def skeleton_of(models, model):
    """Of a prop or a person of the cutscenes, or else of somebody or a car of the street that is in one"""
    path = os.path.join(models, model + ".wdr")
    if os.path.exists(path):
        return iv_skeleton.read(path)
    return iv_skeleton.read_fragment(street_person(models, model) or os.path.join(os.environ["VC_VEHICLES"], model + ".wft"))


def street_person(models, model):
    """The path of his model beside those of the cutscenes, None for anything else"""
    path = os.path.join(models, "..", "people", model + ".wft")
    return path if os.path.exists(path) else None


def describe_light(animation, name, offset):
    first = {t.kind: t.values[0] for t in animation.tracks}
    for kind in (iv_animation.TRANSLATION, iv_animation.LIGHT_TARGET):
        first[kind] = first[kind] + offset
    return {"name": name, "values": {kind: np.round(v, 4).tolist() for kind, v in first.items()}}


def describe(scene, texts, frames):
    keys = ("effect", "actor", "bone_id", "start_ms", "end_ms", "position", "rotation")
    effects = [dict(zip(keys, e)) for e in scene.effects]
    for effect in effects:
        effect["actor"] = scene.cast[effect["actor"]][1]
    return {"name": scene.name, "frames": frames, "frames_per_second": FRAMES_PER_SECOND, "duration_ms": scene.duration,
            "offset": scene.offset, "audio": "audio/%s.wav" % scene.name.upper(),
            "subtitles": [{"id": i, "start_ms": start, "length_ms": length, "text": texts[i]} for start, length, i in scene.subtitles],
            "effects": effects, "draw_distances": scene.draw_distances, "removed_from_map": scene.removed}


def animations_of(path, scene):
    """Those of a long scene are in several files, the first with a 0: its header says at which frame each begins"""
    if os.path.exists(path + ".wad"):
        return iv_animation.read(path + ".wad")
    starts = scene.parts[:-1]
    return iv_animation.join_parts([iv_animation.read("%s-%d.wad" % (path, k)) for k in range(len(starts))], starts)


def export(name, cuts, models, text_file, out):
    scene = iv_cutscene.read(os.path.join(cuts, name + ".cut"))
    animations = animations_of(os.path.join(cuts, name), scene)
    offset = np.array(scene.offset)
    frames = int(scene.duration / MILLISECONDS * FRAMES_PER_SECOND) + 1
    # The set is animated too, though the cast doesn't have it.
    known = {animation for _, animation in scene.cast} | {scene.camera, *scene.lights}
    others = [(a.rsplit("-", 1)[0], a) for a in animations if a not in known]
    arrays = {"camera/" + k: v for k, v in export_camera(animations[scene.camera], offset, frames).items()}
    texts = iv_text.read(text_file, name.upper(), [i for _, _, i in scene.subtitles]) if scene.subtitles else {}
    described = describe(scene, texts, frames)
    described["actors"] = []
    for model, animation in scene.cast + others:
        if model.startswith(LEFT_OUT):
            continue
        skeleton = skeleton_of(models, model)
        actor = export_actor(skeleton, animations[animation], offset, frames)
        arrays.update({"%s/%s" % (animation, k): v for k, v in actor.items()})
        about = describe_actor(model, animation, skeleton, animations[animation], (model, animation) in scene.cast)
        if street_person(models, model):
            about["lowest_point"] = scene_alley.lowest_point(skeleton, scene_alley.ankle_height(models))
            for bone in about["bones"]:
                bone["name"] = scene_alley.NAMES.get(bone["name"], bone["name"])
        described["actors"].append(about)
    described["lights"] = [describe_light(animations[light], light, offset) for light in scene.lights]
    np.savez_compressed(os.path.join(out, name + ".npz"), **{k: v if v.dtype == bool else v.astype(np.float32) for k, v in arrays.items()})
    with open(os.path.join(out, name + ".json"), "w", encoding="utf-8") as f:
        json.dump(described, f, indent=1, ensure_ascii=False)
    print("%s: %d frames, %d actors, %d subtitles" % (name, frames, len(described["actors"]), len(described["subtitles"])))


def main():
    cuts, models, text_file, out = sys.argv[1:5]
    os.makedirs(out, exist_ok=True)
    for name in SCENES:
        export(name, cuts, models, text_file, out)


if __name__ == "__main__":
    main()
