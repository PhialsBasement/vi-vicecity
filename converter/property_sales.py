"""The businesses and safe houses that Vice City sells, read from the original's business_sale.sco: where each has its sign, its price and texts, and what is shown as it is bought.
stdlib/business.scr plays them, game/sales.scr has them in the story's graph.

usage: property_sales.py SCRIPTS KEY NATIVES GAME CUTS OUT.toml      OUT: what they need in the packs, for described.py; as describe_mission.py writes it for a mission
"""
import os
import sys
from collections import namedtuple

import iv_cutscene
import iv_script
import iv_text
from describe_mission import PLAYERS, reader_of, toml_text
from iv_code import REAL, SHARED, STORE
from iv_flow import LOCAL, STATIC, number_at
from iv_script import BINARY, CALL, JUMP, JUMP_FALSE, JUMP_TRUE, NATIVE, TEXT
from shared_numbers import Step, stores, tests

SCRIPT = "business_sale.sco"
DOES = {NATIVE, CALL, STORE, JUMP, JUMP_FALSE, JUMP_TRUE}      # instructions that use up what was put on the stack
REGISTERS = {LOCAL, STATIC, SHARED}               # each has its number before it
FOR_SALE, NOT_YET = "stend_prodano", "stend_prodano2"      # the original's two signs
SIGN_NEAR = 3.0                                   # metres from where one buys it
A_LOOK = 100                                      # milliseconds: a shorter shot only loads the place
CARS = {"taxi2": "stanierg2"}                     # of a cutscene, by the names of GTA IV: GTA VI's own
COLOUR = [93, 200, 252, 255]                      # of the words with its name and price
NO_CASH, ON_MISSION = "NE_NO_BUY", "NE_MISSION_NO"
SAVES = "NESAVINGHELP"                            # at the beds in them (save_places.py)
PRICE = "~COL_NET_3~$~1~"

Shot = namedtuple("Shot", "place target text milliseconds")
Property = namedtuple("Property", "title step needs price sign reach offer too_soon headline stands heading cutscene clock weather shots after")


def constant(reader, at):
    if reader.script.code[at] == REAL:
        return round(reader.real(at), 3)
    return reader.text(at) if reader.script.code[at] == TEXT else number_at(reader.script, at)


def given(reader, at):
    """The plain values that a call gets, in their order"""
    found, k = [], reader.index[at] - 1
    while reader.list[k][1] not in DOES:
        if reader.list[k][1] in REGISTERS:
            k -= 1
        else:
            found.append(constant(reader, reader.list[k][0]))
        k -= 1
    return [value for value in reversed(found) if value is not None]


def calls(reader, begin, end):
    """[(native's name or CALL, what it gets, where)]"""
    return [(reader.native(at) or op, given(reader, at), at) for at, op in reader.list if begin <= at < end and op in (NATIVE, CALL)]


def waited_after(reader, at):
    """The milliseconds that a clock read here is compared with: what is before the comparison"""
    k = next(k for k in range(reader.index[at], len(reader.list)) if reader.list[k][1] in BINARY)
    return number_at(reader.script, reader.list[k - 1][0])


def shown(reader, begin, end):
    """What is shown as it is bought: fields of a Property"""
    about = {"cutscene": None, "clock": None, "weather": None, "headline": None, "after": None}
    shots, target = [], None
    for name, values, at in calls(reader, begin, end):
        is_open = bool(shots) and shots[-1].milliseconds == 0
        if name == "SET_CHAR_COORDINATES":
            about["stands"] = values[-3:]
        elif name == "SET_CHAR_HEADING":
            about["heading"] = values[-1]
        elif name == "FORCE_WEATHER_NOW" and about["cutscene"] is None:
            about["weather"] = values[-1]
        elif name == "FORWARD_TO_TIME_OF_DAY" and about["cutscene"] is None:
            about["clock"] = values
        elif name == "START_CUTSCENE_NOW":
            about["cutscene"] = values[0]
        elif name == "POINT_CAM_AT_COORD":
            target = values[-3:]
        elif name == "SET_CAM_POS":
            shots.append(Shot(values[-3:], target, None, 0))
        elif name == "DISPLAY_TEXT_WITH_NUMBER":
            about["headline"] = values[2]
        elif name == "PRINT_HELP" and is_open:
            shots[-1] = shots[-1]._replace(text=values[0])
        elif name == "PRINT_HELP":
            about["after"] = values[0]
        elif name == "TIMERA" and is_open:
            shots[-1] = shots[-1]._replace(milliseconds=waited_after(reader, at))
        elif name == CALL and is_open and values:
            shots[-1] = shots[-1]._replace(milliseconds=values[-1])
    return {**about, "shots": [shot for shot in shots if shot.milliseconds >= A_LOOK]}


def only(found, what):
    if len(found) != 1:
        raise ValueError("%s: %d of them instead of one" % (what, len(found)))
    return found[0]


def properties(reader):
    everything = calls(reader, reader.function, len(reader.script.code))
    areas = [(at, values) for name, values, at in everything if name == "IS_CHAR_IN_AREA_2D"]
    signs = [values[:3] for name, values, _ in everything if name == "CREATE_OBJECT_NO_OFFSET"]
    found = []
    for sold, step in stores(reader, reader.function, len(reader.script.code)):
        begin, corners = [area for area in areas if area[0] < sold][-1]
        end = min([at for at, _ in areas if at > sold], default=len(reader.script.code))
        before = calls(reader, begin, sold)
        offer, price = only([values for name, values, _ in before if name == "PRINT_HELP_FOREVER_WITH_NUMBER"], "offer")
        refused = [values[0] for name, values, _ in before if name == "PRINT_HELP" and values[0] not in (NO_CASH, ON_MISSION)]
        reach = [(corners[0] + corners[2]) / 2, (corners[1] + corners[3]) / 2]
        sign = only([s for s in signs if abs(s[0] - reach[0]) < SIGN_NEAR and abs(s[1] - reach[1]) < SIGN_NEAR], offer + "'s sign")
        needs = sorted({Step(register, value) for register, sign_of, value in tests(reader, begin, sold) if sign_of == "==" and value})
        found.append(Property(title="P_" + offer.removesuffix("_L"), step=step, needs=needs, price=price, sign=sign, reach=reach, offer=offer,
                              too_soon=only(refused, offer + "'s refusal") if refused else None, **shown(reader, sold, end)))
    return found


def read(scripts, key, natives):
    return properties(reader_of(os.path.join(scripts, SCRIPT), key, natives))


def dollars(price):
    return "${:,}".format(price)


def headline(text, price):
    """As the original writes it, in one piece: a picture has no number that changes"""
    return text.split("~n~")[0].replace("$~1~", "$%d" % price).strip()


def about(found, text_file, cuts):
    """What all of them need in the packs"""
    wanted = [label for one in found for label in (one.offer, one.headline)]
    texts = iv_text.read(text_file, iv_text.MAIN, wanted)
    plain = [label for one in found for label in (one.too_soon, one.after, *(shot.text for shot in one.shots)) if label]
    scenes = {one.cutscene: {"player": player_of(cuts, one.cutscene)} for one in found if one.cutscene}
    return {"name": "sales", "texts": list(dict.fromkeys([NO_CASH, ON_MISSION, SAVES, *plain])),
            "own_texts": {one.offer: texts[one.offer].replace(PRICE, "~b~%s~b~" % dollars(one.price)) for one in found},
            "pictures": {one.headline.lower(): {"headline": headline(texts[one.headline], one.price), "colour": COLOUR} for one in found},
            "cutscenes": scenes, "pickups": {sign: {"scene": "p_" + sign} for sign in (FOR_SALE, NOT_YET)}, "scene_cars": CARS}


def player_of(cuts, name):
    """His role in a cutscene"""
    people = iv_cutscene.read(os.path.join(cuts, name + ".cut")).cast
    return next(role.removesuffix("-0").lower() for model, role in people if model in PLAYERS)


def main(scripts, key, natives, game, cuts, out):
    with open(key, "rb") as f:
        key = f.read(32)
    found = read(scripts, key, iv_script.native_names(natives))
    with open(out, "w") as f:
        f.write(toml_text(about(found, os.path.join(game, "common", "text", "american.gxt"), cuts)))
    for one in found:
        print(one.title, dollars(one.price), "needs %s" % [tuple(need) for need in one.needs], one.cutscene or "", [(shot.milliseconds, shot.text) for shot in one.shots], one.after or "")


if __name__ == "__main__":
    if len(sys.argv) != 7:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
