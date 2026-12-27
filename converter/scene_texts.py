"""The texts of the introduction for build_scene_text.sh: the scenes' subtitles, and what the first mission shows, with GTA VI's marks for GTA IV's.

usage: scene_texts.py american.gxt SCENES LINES.json      SCENES: from export_scenes.py and scene_arrival.py
"""
import json
import re
import sys

import iv_text
import scene_things

MISSION_TEXTS = ("HELP42", "BRID_CL", "HELP44", "HELP16", "HELP19", "NEHELP1", "S_INT_B", "S_LAW_1", "LAW1_1", "LAW1_2", "LAW1_3", "LAW1_4", "NE_LAWYER", "NE_LEFT", "NECLOTH1", "NE_SHOP", "NE_POINT",
                 "S_LAW_2", "LAW2_6", "LAW2_7", "LAW2_10", "LAW2_11", "LAW2_12", "LAW2_15",
                 "NE_FIGHT", "NE_IN_CAR", "NE_LANCE", "NE_CAR", "MO_TARGET", "IN_VEH", "COK2_26")
FAILURES = {"VC_NO_MODELS": "Arrival left out: the car or Ken did not load.", "VC_NO_CAR": "Arrival left out: the car could not be made.",
            "VC_NO_OUTFIT": "Ken's clothes were not found.", "VC_NO_KEN": "Ken could not be made.",
            "VC_NO_ARRIVAL": "The scene of the arrival did not play."}       # ours; seen only if something is wrong
COLOURED = re.compile(r"~(?:COL_NET_12|m)~(.*?)\s*(?:~w~\s*|(?=[.]?$))")      # pink and mauve, up to white or the end
WHOLE = re.compile(r"~(?:COL_NET_12|r)~([^~]*)")                              # all of a text in one colour: an objective, a failure
MARK = re.compile(r"~(?!b~)\w+~")


def with_our_marks(text):
    """GTA VI's help boxes set such words in bold"""
    if WHOLE.fullmatch(text):
        return WHOLE.fullmatch(text)[1].strip()
    plain = COLOURED.sub(lambda m: "~b~%s~b~ " % m[1], text).replace("~b~ .", "~b~.").strip()
    if MARK.search(plain):
        raise ValueError("a mark that GTA VI may not know: " + plain)
    return plain


def main(texts, scenes, out):
    lines = {line["id"]: line["text"].removeprefix("~z~") for name in scene_things.SCENES for line in scene_things.read_scene(scenes, name)[0]["subtitles"]}
    lines.update({label: with_our_marks(text) for label, text in iv_text.read(texts, iv_text.MAIN, MISSION_TEXTS).items()})
    lines.update(FAILURES)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(lines, f, ensure_ascii=False, indent=1)
    print("%d texts" % len(lines))


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
