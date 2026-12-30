"""Makes the scenes that a described mission needs (describe_mission.py): its cutscenes, the lines said in play, the animations of its people and the recorded drives of its cars.

A person's scene is made at 0, 0, 0 and has the ground a metre below, where GTA VI has a person's own place; the script moves it to him (move_scene in ../stdlib/scenes.scr).

usage: mission_scenes.py MISSION.toml KEY GAME SOURCES SCENES      GAME: Vice City NextGen's folder; SCENES: from export_scenes.py, with SCENES/audio;
  SOURCES: a folder with cuts (.cut and .wad), models (.wdr), anim (.wad of anim.img) and people (.wft of componentpeds.img)
"""
import os
import sys
import tomllib

import numpy as np

import export_scenes
import iv_animation
import iv_audio
import iv_cutscene
import iv_skeleton
import iv_text
from mission_sounds import Sounds
from scene_alley import CHEF, ankle_height, person, write_drive
from scene_arrival import FRAMES_PER_SECOND, MILLISECONDS, SOUND_RATE, read_recording, read_voice, resampled, write_scene

ANYBODY = "somebody-0"
FEET = -1.0                                       # metres from a person's own place to the ground
NOWHERE = (555.0, -285.0, 5.0)                    # a scene has a place; a voice alone is heard everywhere
FIRST_TAKE = "_01"
FLOATS_FOR, TURNS_IN, RISES, RISES_IN = 60.0, 3.0, 0.05, 2.0      # of what is to be picked up: seconds of its scene and of a turn; metres up and down, and seconds for that

OBJECT_SHOWN_FOR, OBJECT_RISES = 60.0, 0.004      # seconds, metres: too little to see


class Maker:
    def __init__(self, about, key, game, sources, scenes):
        self.about, self.game, self.sources, self.scenes = about, game, sources, scenes
        self.audio, self.texts, self.banks = os.path.join(scenes, "audio"), os.path.join(game, "common", "text", "american.gxt"), {}
        self.sounds = None
        with open(key, "rb") as f:
            self.key = f.read()

    def source(self, *path):
        return os.path.join(self.sources, *path)

    def sound_bank(self, archive, name):
        if (archive, name) not in self.banks:
            self.banks[archive, name] = iv_audio.read_member(os.path.join(self.game, "pc", "audio", "Sfx", archive + ".rpf"), self.key, name)
        return self.banks[archive, name]

    def cutscene(self, name):
        try:
            rate, samples = iv_audio.read_channels(self.sound_bank("cutscenes", name.upper()))[:2]
        except KeyError:                          # a scene without a sound of its own
            seconds = iv_cutscene.read(self.source("cuts", name + ".cut")).duration / MILLISECONDS
            rate, samples = SOUND_RATE, np.zeros((int(seconds * SOUND_RATE), 1), np.int16)
        iv_audio.save(os.path.join(self.audio, name.upper() + ".wav"), rate, samples)
        export_scenes.export(name, self.source("cuts"), self.source("models"), self.texts, self.scenes)

    def line(self, name, voice, label):
        rate, samples = iv_audio.read_wave(self.sound_bank("scripted_speech", voice.split("_")[0]), voice + FIRST_TAKE)
        iv_audio.save(os.path.join(self.audio, voice + ".wav"), rate, samples)
        heard = read_voice(self.audio, voice)
        seconds = len(heard) / SOUND_RATE
        subtitles = [{"id": label, "start_ms": 0, "length_ms": round(seconds * MILLISECONDS), "text": iv_text.read(self.texts, iv_text.MAIN, [label])[label]}] if label else []
        write_scene(self.scenes, name, seconds, [(0.0, heard)], {"offset": NOWHERE, "subtitles": subtitles, "actors": []}, {})

    def sound(self, scene, name):
        """All waves of a sound together, as loud as the loudest of them"""
        self.sounds = self.sounds or Sounds(self.game, self.key)
        heard = []
        for wave in self.sounds.waves_of(name):
            archive, bank = self.sounds.bank_waves()[wave]
            rate, samples = iv_audio.read_any_wave(iv_audio.read_member(archive, self.key, bank), wave)
            heard.append(resampled(samples, rate))
        if not heard:
            raise ValueError("no waves are known of it")
        whole = np.zeros(max(map(len, heard)))
        for samples in heard:
            whole[:len(samples)] += samples / len(heard)
        write_scene(self.scenes, scene, len(whole) / SOUND_RATE, [(0.0, whole)], {"offset": NOWHERE, "subtitles": [], "actors": []}, {})

    def pickup(self, scene, model):
        """It floats, turns and goes up and down; converters give it its border (iv_floating.c)"""
        seconds = np.arange(int(FLOATS_FOR * FRAMES_PER_SECOND) + 1) / FRAMES_PER_SECOND
        half = np.pi * seconds / TURNS_IN
        still = np.zeros_like(half)
        places = np.stack([still, still, RISES * np.sin(2 * np.pi * seconds / RISES_IN)], axis=1)[:, None]
        turns = np.stack([still, still, np.sin(half), np.cos(half)], axis=1)[:, None]
        actor = {"name": model + "-0", "model": model, "in_cast": True, "floats": True, "bones": [{"name": model, "id": 0, "parent": -1}]}
        write_scene(self.scenes, scene, FLOATS_FOR, [], {"offset": (0.0, 0.0, 0.0), "subtitles": [], "actors": [actor]}, {model + "-0/positions": places, model + "-0/rotations": turns})

    def object(self, scene, model):
        """Something that a script lays about or hangs on a car. It moves a little, as what stands would be part of a set"""
        frames = int(OBJECT_SHOWN_FOR * FRAMES_PER_SECOND) + 1
        places = np.zeros((frames, 1, 3))
        places[:, 0, 2] = np.linspace(0.0, OBJECT_RISES, frames)
        turns = np.tile([0.0, 0.0, 0.0, 1.0], (frames, 1, 1))
        actor = {"name": model + "-0", "model": model, "in_cast": True, "bones": [{"name": model, "id": 0, "parent": -1}]}
        write_scene(self.scenes, scene, OBJECT_SHOWN_FOR, [], {"offset": (0.0, 0.0, 0.0), "subtitles": [], "actors": [actor]}, {model + "-0/positions": places, model + "-0/rotations": turns})

    def animation(self, name, about):
        skeleton = iv_skeleton.read_fragment(self.source("people", CHEF + ".wft"))
        played = iv_animation.read(self.source("anim", about["wad"].lower() + ".wad"))[name]
        actor, arrays = person(skeleton, played, 0.0, ankle_height(self.source("models")), ANYBODY, CHEF, (0.0, 0.0), FEET)
        write_scene(self.scenes, about["scene"], (played.frames - 1) / FRAMES_PER_SECOND, [], {"offset": (0.0, 0.0, 0.0), "subtitles": [], "actors": [actor]}, arrays)

    def drive(self, number, about):
        recording = read_recording(os.path.join(self.game, "common", "data", "cdimages", "carrec.img"), self.key, "carrec%s.rrr" % number)
        write_drive(self.scenes, about["scene"], recording, about["car"], about["role"] + "-0", tuple(about["moved"]), about.get("speed", 1.0))

    def all(self):
        """[(what, why it could not be made)]. A scene that the description names without where it comes from is made by hand, by scene_alley.py"""
        jobs = [(self.cutscene, (name,)) for name in self.about.get("cutscenes", {})]
        jobs += [(self.line, (name, voice, label)) for name, (voice, label) in self.about.get("lines", {}).items()]
        jobs += [(self.line, ("t_" + voice.lower(), voice, label)) for voice, label in self.about.get("call", [])]
        jobs += [(self.sound, (about["scene"], name)) for name, about in self.about.get("sounds", {}).items()]
        jobs += [(self.pickup, (about["scene"], name)) for name, about in self.about.get("pickups", {}).items()]
        jobs += [(self.object, (about["scene"], name)) for name, about in self.about.get("objects", {}).items()]
        jobs += [(self.animation, pair) for pair in self.about.get("animations", {}).items() if "scene" in pair[1] and "wad" in pair[1]]
        jobs += [(self.drive, pair) for pair in self.about.get("drives", {}).items() if "car" in pair[1]]
        failed = []
        for make, given in jobs:
            try:
                make(*given)
            except (OSError, ValueError, KeyError, StopIteration, AttributeError, TypeError) as problem:
                failed.append((given[0], "%s: %s" % (type(problem).__name__, problem)))
        print("%s: %d of %d scenes made" % (self.about["name"], len(jobs) - len(failed), len(jobs)))
        return failed


def main(description, key, game, sources, scenes):
    with open(description, "rb") as f:
        about = tomllib.load(f)
    os.makedirs(os.path.join(scenes, "audio"), exist_ok=True)
    failed = Maker(about, key, game, sources, scenes).all()
    for name, why in failed:
        print("NOT MADE: %s, %s" % (name, why))
    raise SystemExit(bool(failed))


if __name__ == "__main__":
    if len(sys.argv) != 6:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
