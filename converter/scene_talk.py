"""What is said in a mission while the player plays, as scenes of nothing but a voice and its subtitle: GTA IV's scripts have each line as a "conversation".
The tune at a mission's end is one as well.

usage: scene_talk.py american.gxt SCENES      SCENES: from export_scenes.py, with the voices in SCENES/audio
"""
import sys

import iv_text
from scene_arrival import MILLISECONDS, SOUND_RATE, read_sound, read_voice, write_scene

# The scene: (voice, label of its text); the original has no text for Tommy's remark after Ken's scene
TALKS = {"law_t_suit": ("R14_VR", None),
         "law_t_nice": ("R1_BE", "LAW1_12"),
         "law_t_bike": ("R1_BE_XXX1", "LAW1_13"),
         "law_t_like": ("R1_BE_XXX2", "NE_BIKE"),
         "law_t_work": ("R1_BE_XXX3", "LAW1_5"),
         "law_t_may1": ("R1_BF", "LAW1_6"),
         "law_t_hand": ("R1_BF_XXX2", "LAW1_7"),
         "law_t_may2": ("R1_BF", "LAW1_8"),
         "law_t_dad": ("R1_BF_XXX1", "LAW1_9"),
         "law_t_bye": ("R1_BG", "LAW1_10"),
         "law_t_sure": ("R1_BH", "LAW1_11"),
         # Back Alley Brawl
         "law_t_look": ("R1_BH_XXX2", "LAW2_1"),
         "law_t_talk": ("R1_BI", "LAW2_2"),
         "law_t_make": ("R1_BI_XXX1", "LAW2_3"),
         "law_t_way": ("R1_BI_XXX2", "LAW2_4"),
         "law_t_heat": ("R1_BI_XXX3", "LAW2_16"),
         "law_t_shop": ("R1_BJ", "LAW2_17"),
         "law_t_watch": ("R1_BK", "LAW2_5")}
TUNE = "passed"                                  # at the end of a mission
NOWHERE = (555.0, -285.0, 5.0)                   # a scene has a place; a voice alone is heard everywhere


def main(texts, scenes):
    lines = iv_text.read(texts, iv_text.MAIN, [label for _, label in TALKS.values() if label])
    for name, (voice, label) in TALKS.items():
        samples = read_voice(scenes + "/audio", voice)
        seconds = len(samples) / SOUND_RATE
        subtitles = [{"id": label, "start_ms": 0, "length_ms": round(seconds * MILLISECONDS), "text": lines[label]}] if label else []
        write_scene(scenes, name, seconds, [(0.0, samples)], {"offset": NOWHERE, "subtitles": subtitles, "actors": []}, {})
    tune = read_sound(scenes + "/audio", TUNE.upper())
    write_scene(scenes, "t_" + TUNE, len(tune) / SOUND_RATE, [(0.0, tune)], {"offset": NOWHERE, "subtitles": [], "actors": []}, {})
    print("%d lines that are said in play" % len(TALKS))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
