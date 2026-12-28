"""The texts of the introduction for build_scene_text.sh: the scenes' subtitles, and what the first mission shows, with GTA VI's marks for GTA IV's.

usage: scene_texts.py american.gxt SCENES LINES.json      SCENES: from export_scenes.py and scene_arrival.py
"""
import json
import re
import sys

import iv_text
import described
import scene_things

MISSION_TEXTS = ("NE_M_CALL", "HELP42", "BRID_CL", "HELP44", "HELP16", "HELP19", "NEHELP1", "S_INT_B", "S_LAW_1", "LAW1_1", "LAW1_2", "LAW1_3", "LAW1_4", "NE_LAWYER", "NE_LEFT", "NECLOTH1", "NE_SHOP", "NE_POINT",
                 "S_LAW_2", "LAW2_6", "LAW2_7", "LAW2_10", "LAW2_11", "LAW2_12", "LAW2_15",
                 "LAW3_11", "LAW3_12", "LAW3_13", "LAW3_14", "HELP46", "HELP47",
                 "NE_FIGHT", "NE_IN_CAR", "NE_LANCE", "NE_CAR", "MO_TARGET", "IN_VEH", "COK2_26")
BUTTONS = "~n~~INPUT_MOVE_LEFT_ONLY~ ~INPUT_MOVE_RIGHT_ONLY~ Look around~n~~INPUT_FRONTEND_ACCEPT~ Buy~n~~INPUT_FRONTEND_CANCEL~ Leave"
SHOP = {"VC_SHOP_COLT": "Colt .45  ~b~$100~b~" + BUTTONS, "VC_SHOP_MAC": "Mac-10  ~b~$300~b~" + BUTTONS, "VC_SHOP_SHOTGUN": "Shotgun  ~b~$500~b~" + BUTTONS,
        "VC_SHOP_RUGER": "Ruger  ~b~$1,000~b~" + BUTTONS, "VC_SHOP_VEST": "Body Armor  ~b~$200~b~" + BUTTONS, "VC_SHOP_POOR": "You can't afford that."}      # ours
WEAR = "~n~~INPUT_MOVE_LEFT_ONLY~ ~INPUT_MOVE_RIGHT_ONLY~ Change~n~~INPUT_FRONTEND_ACCEPT~ Wear~n~~INPUT_FRONTEND_CANCEL~ Leave"
ICONS = {"vc_radar_safehouse": "Safe House", "vc_radar_weapons": "Ammu-Nation"}                 # by the icons' own names
ROOM = {"VC_FIT_CLASSIC": "~b~Classic Tommy~b~" + WEAR, "VC_FIT_PARTY": "~b~Soiree outfit~b~" + WEAR, "VC_FIT_GOLF": "~b~Country Club~b~" + WEAR, "VC_BED": "~INPUT_FRONTEND_ACCEPT~ Sleep and save"}
FAILURES = {"VC_NO_MODELS": "Arrival left out: the car or Ken did not load.", "VC_NO_CAR": "Arrival left out: the car could not be made.",
            "VC_NO_OUTFIT": "Ken's clothes were not found.", "VC_NO_KEN": "Ken could not be made.",
            "VC_NO_ARRIVAL": "The scene of the arrival did not play."}       # ours; seen only if something is wrong
COLOURED = re.compile(r"~(?:COL_NET_12|m)~(.*?)\s*(?:~w~\s*|(?=[.]?$))")      # pink and mauve, up to white or the end
WHOLE = re.compile(r"~(?:COL_NET_12|r)~([^~]*)")                              # all of a text in one colour: an objective, a failure
MARK = re.compile(r"~(\w+)~")
KNOWN_MARK = re.compile(r"b|1|INPUT_\w+")                                    # ~1~: a number, which stdlib/iv/hud.scr draws itself
AGAIN = re.compile(r"(?<=.)~COL_NET_12~")                                      # an objective's colour, given again after a word in bold
PLACE = re.compile(r"~[yp]~([^~]*)~COL_NET_12~")                             # a place in yellow or a person in purple, in an objective
AT_THE_END = re.compile(r"(?<=.)~COL_NET_3~([^~]*)$")                          # the same at its end
WHOLE_GREEN = re.compile(r"~g~([^~]*)")
# The buttons that our shops have in the place of the original's
BUTTON_FOR = {"~INPUT_KB_LEFT~": "~INPUT_MOVE_LEFT_ONLY~", "~INPUT_KB_RIGHT~": "~INPUT_MOVE_RIGHT_ONLY~",
              "~INPUT_PHONE_ACCEPT~": "~INPUT_FRONTEND_ACCEPT~", "~PAD_LB~": "~INPUT_FRONTEND_ACCEPT~", "~INPUT_PHONE_CANCEL~": "~INPUT_FRONTEND_CANCEL~"}


def with_our_marks(text):
    """GTA VI's help boxes set such words in bold"""
    for theirs, ours in BUTTON_FOR.items():
        text = text.replace(theirs, ours)
    text = re.sub(r"\s*~n~$", "", text)
    if "~h~" in text:
        text = AGAIN.sub("", text.replace("~h~", ""))
    if WHOLE_GREEN.fullmatch(text):
        return WHOLE_GREEN.fullmatch(text)[1]
    if AT_THE_END.search(text):
        return AT_THE_END.sub(r"~b~\1~b~", text).removeprefix("~COL_NET_12~")
    if PLACE.search(text):
        return PLACE.sub(r"~b~\1~b~", text).removeprefix("~COL_NET_12~")
    if WHOLE.fullmatch(text):
        return WHOLE.fullmatch(text)[1].strip()
    plain = COLOURED.sub(lambda m: "~b~%s~b~ " % m[1], text).replace("~b~ .", "~b~.").replace("~w~", "").strip()
    if not all(map(KNOWN_MARK.fullmatch, MARK.findall(plain))):
        raise ValueError("a mark that GTA VI may not know: " + plain)
    return plain


def main(texts, scenes, out):
    lines = {line["id"]: line["text"].removeprefix("~z~") for name in scene_things.SCENES for line in scene_things.read_scene(scenes, name)[0]["subtitles"]}
    lines.update({label: with_our_marks(text) for label, text in iv_text.read(texts, iv_text.MAIN, [*dict.fromkeys(MISSION_TEXTS + described.texts())]).items()})
    lines.update({label: with_our_marks(text) for label, text in described.own_texts().items()})
    lines.update(FAILURES)
    lines.update(SHOP)
    lines.update(ROOM)
    lines.update(ICONS)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(lines, f, ensure_ascii=False, indent=1)
    print("%d texts" % len(lines))


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
