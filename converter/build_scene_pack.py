"""Puts the introduction's scenes into a pack of GTA VI: their clips, their scene files, and the models of their sets and props.

  A scene is called vicecity@NAME, as its clips are. What stands still in one is a map that a script asks for by the name vicecity_scenes_NAME;
  what moves is made by the scene, as its people are. Only the player's role is left for the script: cstommy.
The waves and the subtitles come from build_scene_sound.sh and build_scene_text.sh, and are in TEMPLATES: vicecity.scenes.rpf, text/LANGUAGE_scenes.rpf.
usage: build_scene_pack.py SCENES THINGS MODELS TEMPLATES OUT      MODELS: the original's; THINGS: from scene_things.py, with what convert_models and convert_textures made of it in
  THINGS/out; TEMPLATES: skeleton.json, scene_template.zas, stock_clips.rpf, stock_scenes.rpf and sound_template.rpf; writes OUT/pack/vicecity_scenes
"""
import glob
import json
import os
import shutil
import sys

import numpy as np

import build_map_pack as city
import cast
import map_lights
import scene_holds
import scene_sounds
import scene_things
import scene_vehicles
import vi_actor
from iv_resource import DRAWABLE, Resource
from rpf9_anim_write import actor_clip, camera_clip, clip_dictionary
from rpf9_animscene_write import SceneWriter

PACK = "vicecity_scenes"
FRAMES_PER_SECOND = 30
MILLISECONDS = 1000
MOVED_FLAGS = 0x1D20000                   # of a thing that scenes move: 16 of the 36 plain models that stock scenes make have these, and all 36 the class THING
TEXT_TABLE = "vcint"
LOWEST_CORNER = 0x20                      # of a drawable's box
PLAYER = "cstommy"
def role_of(actor):
    return actor.replace("-0", "").lower()


def shots(first_of_shot):
    """[(first frame, frame after the last)]"""
    starts = sorted({0, *np.flatnonzero(first_of_shot).tolist()})
    return list(zip(starts, starts[1:] + [len(first_of_shot) - 1]))


def with_last_held(values, start, end):
    """A shot's frames up to the next one's first, for which its own last stands: the game goes evenly from frame to frame"""
    return np.concatenate([values[start:end], values[end - 1:end]])


def camera_clips(arrays, origin):
    camera = [arrays["camera/" + k].astype(float) for k in ("position", "rotation", "field_of_view")]
    camera[0] = camera[0] - origin
    return [camera_clip("shot_%d" % i, *(with_last_held(v, start, end) for v in camera), FRAMES_PER_SECOND)
            for i, (start, end) in enumerate(shots(arrays["camera/first_of_shot"]))]


def fit_person(actor, arrays, skeleton, originals):
    lowest = actor.get("lowest_point") or Resource(os.path.join(originals, actor["model"] + ".wdr"), DRAWABLE).read("3f", LOWEST_CORNER)
    lowest = np.array(lowest)
    return vi_actor.Fitting(vi_actor.Original(actor, arrays, lowest), skeleton).fit()


def part_role(part):
    return "%s_%d%s" % (role_of(part.actor), part.bone, "" if part.kind == scene_things.WHOLE else part.kind)


def make_scene(name, description, arrays, skeleton, models, movers, originals, template):
    """(clips' file, scene's file)"""
    title, origin = "vicecity@" + name, np.array(description["offset"])
    length = (description["frames"] - 1) / FRAMES_PER_SECOND
    scene = SceneWriter(template)
    scene.set_origin(tuple(origin + city.SEA_SPOT))
    has_camera = "camera/position" in arrays
    clips = camera_clips(arrays, origin) if has_camera else []
    people = [actor for actor in description["actors"] if scene_things.is_person(actor)]
    missing = [actor["name"] for actor in people if actor["in_cast"] and cast.is_missing(actor)]
    if missing:
        raise SystemExit("%s: nobody plays %s; see cast.py" % (name, ", ".join(missing)))
    fittings = [fit_person(actor, arrays, skeleton, originals) for actor in people]
    for actor, fitting in zip(people, fittings):
        clips.append(actor_clip(role_of(actor["name"]), *vi_actor.tracks(fitting, origin), FRAMES_PER_SECOND))
        scene.add_actor(role_of(actor["name"]), title, length, model=cast.model(actor), outfit=cast.look(actor))
    moving = [part for part in scene_things.things(description, arrays) if part.name in movers and part.name in models]
    held = scene_holds.moves(moving, {actor["name"]: fitting for actor, fitting in zip(people, fittings)})
    for part in moving:
        clips.append(actor_clip(part_role(part), {}, {}, part.places + held[part.actor, part.bone] - origin, part.turns, FRAMES_PER_SECOND))
        scene.add_actor(part_role(part), title, length, model=models[part.name].name, kind="object")
    for vehicle in scene_vehicles.in_scene(description, arrays):
        clips.append(actor_clip(role_of(vehicle.actor), vehicle.bones, {}, vehicle.places - origin, vehicle.turns, FRAMES_PER_SECOND))
        scene.add_actor(role_of(vehicle.actor), title, min(vehicle.drives_for or length, length), model=vehicle.model, is_made=vehicle.is_made, kind="vehicle",
                        preset=vehicle.preset if vehicle.is_made else None)
        if vehicle.engine_runs:
            scene.add_running_engine(role_of(vehicle.actor), 0.0, length)
    for line in description["subtitles"]:
        start = line["start_ms"] / MILLISECONDS
        scene.add_subtitle(start, min(start + line["length_ms"] / MILLISECONDS, length), TEXT_TABLE.upper(), line["id"], "")
    if description.get("is_heard", True):         # each sound takes channels of the game's, a silent one too: twenty people's animations left none for anything else
        scene.add_sound(scene_sounds.sound_name(name), 0.0, length)
    for i, (start, end) in enumerate(shots(arrays["camera/first_of_shot"]) if has_camera else []):
        scene.add_shot("shot_%d" % i, title, start / FRAMES_PER_SECOND, end / FRAMES_PER_SECOND)
    return clip_dictionary(title, clips) if clips else None, scene.finish(length)


def standing(parts, models, movers, is_inside=True):
    """What stands in a scene and moves in no other, as the map's things"""
    return [city.Thing(part.name, models[part.name], [float(p + s) for p, s in zip(part.places[0], city.SEA_SPOT)],
                       [float(v) for v in part.turns[0] * [-1, -1, -1, 1]], is_inside) for part in parts if part.name not in movers and part.name in models]


def moved_definition(types, model):
    """As a thing of its own: a part of the city stays where it is made, whatever its clip says"""
    record = city.definition(types, PACK, model)
    record.put(city.CLASS, "B", city.THING), record.put(city.KIND_FLAGS, "Q", MOVED_FLAGS), record.put(city.FLAGS, "I", MOVED_FLAGS)
    return record


def metadata(templates, models, sets, lights):
    """{file name: content}: the definitions of all models, and each scene's set as a map"""
    stand = {thing.source for things in sets.values() for thing in things}
    types = city.Template(os.path.join(templates, city.TYPES_FILE), city.MODEL_TYPE)
    plain = [city.definition(types, PACK, model) if source in stand else moved_definition(types, model) for source, model in models.items() if source not in lights]
    files = {PACK + "_types.ztyp": types.file(city.TYPES_LIST, plain)}
    files.update(city.special_files(templates, types, PACK, [(s, m) for s, m in models.items() if s in lights], lights, set(lights)))
    maps = city.Template(os.path.join(templates, city.MAP_FILE), city.ENTITY_TYPE)
    for name, things in sets.items():
        if things:
            state = "%s_%s" % (PACK, name)
            files[state + ".zmap"] = city.map_file(maps, PACK, state, things, state)
    return files


def with_sizes(files):
    return [(file, city.sized(data, len(data))) for file, data in files.items()]


ITEM = '''    <Item>
      <filename>$(root)/{file}</filename>
      <fileType>{kind}</fileType>
      <flags>Persistent</flags>
      <contents>{contents}</contents>
    </Item>
'''


def add_sound_and_text(templates, root, lengths):
    """Puts their archives into the pack, and gives the change set's items for them"""
    os.makedirs(os.path.join(root, "audio", "sfx"), exist_ok=True), os.makedirs(os.path.join(root, "data", "lang"), exist_ok=True)
    waves, table = "audio/sfx/%s.rpf" % scene_sounds.WAVES, "audio/vicecity.metadata.rpf"
    shutil.copyfile(os.path.join(templates, os.path.basename(waves)), os.path.join(root, waves))
    city.write_archive(os.path.join(templates, "sound_template.rpf"), scene_sounds.files(lengths).items(), os.path.join(root, table))
    items = [ITEM.format(file=waves, kind="AUDIO_RPF_FILE", contents="CONTENTS_AUDIO_WAVEDATA"),
             ITEM.format(file=table, kind="AUDIO_RPF_FILE", contents="CONTENTS_AUDIO_METADATA")]
    for path in sorted(glob.glob(os.path.join(templates, "text", "*.rpf"))):
        file = "data/lang/" + os.path.basename(path)
        shutil.copyfile(path, os.path.join(root, file))
        items.append(ITEM.format(file=file, kind="TEXTFILE_METAFILE", contents="CONTENTS_DEFAULT"))
    return "".join(items)


def main(scenes, things, originals, templates, out):
    models = city.read_models(os.path.join(things, "out", "models.tsv"))
    skeleton = vi_actor.read_skeleton(os.path.join(templates, "skeleton.json"))
    with open(os.path.join(templates, "scene_template.zas"), "rb") as f:
        template = f.read()
    clips, scene_files, sets, lengths = {}, {}, {}, {}
    os.makedirs(out, exist_ok=True)
    movers = {part.name for name in scene_things.SCENES for part in scene_things.things(*scene_things.read_scene(scenes, name)) if not part.stands}
    for name in scene_things.SCENES:
        description, arrays = scene_things.read_scene(scenes, name)
        title, lengths[name] = "vicecity@" + name, description["duration_ms"]
        made, scene_files[title + ".zas"] = make_scene(name, description, arrays, skeleton, models, movers, originals, template)
        if made:
            clips[title + ".zcd"] = made
        sets[name] = standing(scene_things.things(description, arrays), models, movers)
        print("%s: %d kB of clips, %d kB of scene, %d things stand in it" % (name, len(made or b"") >> 10, len(scene_files[title + ".zas"]) >> 10, len(sets[name])))
    with open(os.path.join(out, "sets.json"), "w") as f:
        json.dump([name for name, things in sets.items() if things], f)      # for mission_tables.py: which scenes have a set to show
    sets[scene_things.SHIP] = standing([scene_things.ship()], models, movers, is_inside=False)
    lights = map_lights.read_lights([(os.path.join(things, "lights.tsv"), False)])
    stock = os.path.join(things, "template")
    more_items = add_sound_and_text(templates, os.path.join(out, "pack", PACK), {name: int(length) for name, length in lengths.items()})
    city.write_pack(PACK, out, os.path.join(things, "out"), {
        PACK + "_models.rpf": (os.path.join(stock, "models.rpf"), city.model_files(os.path.join(things, "out"), models.values())),
        PACK + "_clips.rpf": (os.path.join(templates, "stock_clips.rpf"), with_sizes(clips)),
        PACK + "_scenes.rpf": (os.path.join(templates, "stock_scenes.rpf"), with_sizes(scene_files)),
        PACK + "_metadata.rpf": (os.path.join(stock, "metadata.rpf"), with_sizes(metadata(stock, models, sets, lights)))}, more_items)


if __name__ == "__main__":
    if len(sys.argv) != 6:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
