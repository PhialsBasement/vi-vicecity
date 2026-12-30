"""Finds a mission in a compiled GTA IV script and writes its description for translate_mission.py, all from the script itself.

All missions are written alike: one begins behind the test that the player stands on the marker and in no car, and ends before the test that shows MISSION_FAILED; its
reward is with the word CASH, its title a label S_...

Who plays somebody comes from cast.py if a cutscene of the mission has him, else from lookalikes.py; cars from parked_cars.tsv. What has no equal in GTA VI is listed under
[stand_ins], for the owner to look at. A file about the mission in ../missions goes before what is found here.

usage: describe_mission.py SCRIPTS KEY NATIVES GAME CUTS [TITLE OUT.toml]      needs VC_ANIMATIONS, a folder with the .wad files of anim.img, and VC_THINGS, one with the .wdr files of weapons.img and mission_props.img; GAME: Vice City NextGen's folder; CUTS: its .cut files; without a title: lists all missions
"""
import glob
import json
import os
import re
import struct
import sys
import tomllib
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from itertools import repeat

import iv_animation
import iv_cutscene
import iv_script
import iv_text
from iv_flow import NATIVE, STATIC, number_at
from iv_code import REAL, SHARED, STORE, Untranslatable
from iv_script import ENTER, JUMP, JUMP_FALSE, TEXT
from lookalikes import CHARACTERS, LOOKS, lookalike
from mission_tables import ANIMATION, CUTSCENE, DRIVE, FIRST_ICON, ICONS, LINE, NO_ROLE, OWN_WAY, WEAPONS
from rpf9_rename import joaat
from translate_mission import Translation, read_library

ON_FOOT, MARKER = "IS_CHAR_SITTING_IN_ANY_CAR", "DRAW_CHECKPOINT"
PEOPLE = (("CREATE_CHAR", 1), ("CREATE_CHAR_INSIDE_CAR", 2), ("CREATE_CHAR_AS_PASSENGER", 2))
SPEED, USUAL_SPEED = "SET_PLAYBACK_SPEED", 1.0
KEPT_IN = {"CREATE_CHAR": 5, "CREATE_CHAR_INSIDE_CAR": 3, "CREATE_CHAR_AS_PASSENGER": 4}      # which argument is the register for the new person
HATES, PLAYERS_GROUP = 5, 0                       # of SET_CHAR_RELATIONSHIP
FAILED, REWARD, PASSED = "MISSION_FAILED", "CASH", "REGISTER_MISSION_PASSED"
# Scripts that never show the titles of their missions
PRINTS_TITLE, OWN_TEXTS, TITLE = "PRINT_BIG", "LOAD_ADDITIONAL_TEXT", re.compile(r"([A-Z]+)_?(\d*)[A-Z]?")
BUSY, IS_ON = 10, 1                               # the shared number that says that a mission is on, which each sets as it begins
IN_A_CAR, IN_PLACE = "IS_CHAR_IN_MODEL", "IS_CHAR_IN_AREA_3D"      # how a mission begins that is begun at the wheel of a certain car
CONTROL, FREE = "SET_PLAYER_CONTROL_ADVANCED", [1, 1, 1]
# The original's own, which are in the pack vicecity_vehicles: the limousines
OWN_CARS = {"stretch": "vcstretch", "cognoscenti": "vclovecar", "tourmav": "vcrcheli", "rcbaron": "vcrcplane"}
# Cars that are not parked in the city: Spand Express' vans, a cab, a ship and a sports car
CAR_STAND_INS = {"fxt": "boxville", "rom": "stanierg2", "tuga": "marquis", "uranus": "sentinelclassic2"}
# GTA IV's numbers: the Desert Eagle, the second sniper rifle, the rocket launcher, a chainsaw, which GTA VI has not, a baton, and the camera: Martha's Mug Shot takes a photo by a shot at something unseen
WEAPON_STAND_INS = {9: "WEAPONSPEC_PISTOL_FIFTYCAL_DEFAULT", 17: "WEAPONSPEC_SNIPER_SERVICE_DEFAULT", 18: "WEAPONSPEC_LAUNCHED_RPG_DEFAULT", 19: "WEAPONSPEC_MELEE_MACHETE_DEFAULT",
                    44: "WEAPONSPEC_MELEE_BATON_DEFAULT", 45: "WEAPONSPEC_SNIPER_HUNTER_DEFAULT"}
KENS_DOOR, KENS_OFFICE = "cs_lawdoor", [586.4, 14914.9, 16.6]     # the player waits by the room while the scene loads
NAMES_SCALE = 0.25                                # of letters: smaller ones are names of counters, larger ones the end of a mission
OUTFITS = {1: 1, 2: 2, 3: 3}                      # the original's number of what Tommy wears: that of ../stdlib/clothes.scr, the suit, the worker's and the golfer's clothes
PLAYERS = ("cstommy", "cstommy2")
# Animations of one name in two of the original's files, for different missions: (name, file) of the one whose scene is called otherwise. test_descriptions.py finds them
SCENES_OF_SAME_NAME = {("cellphone_talk", "cellphone"): "a_cellphone_talk_cellphone", ("duck_cower", "ne_missbank"): "a_duck_cower_bank", ("sit_down_idle_01", "amb_sit_wall_m"): "a_sit_down_idle_01_wall"}
RINGTONE = "MOBILE_PHONE_RING_14"                 # START_CUSTOM_MOBILE_PHONE_RINGING(14) in mob_phone.sco
OBJECTIVE = "~COL_NET_12~"                        # the colour of what the player has to do
TEST_LENGTH = 60                                  # bytes at most between the player being on foot and the jump into the mission


@dataclass
class Mission:
    script: str
    function: int
    start: int
    end: int
    result: str
    title: str
    reward: int
    icon: str                                     # of its marker on the map
    marker: tuple                                 # where it begins
    control: int                                  # behind the first place that gives the player his control back
    begins_in: int = 0                            # the model of the car that he has to be in, 0 for on foot
    ending: tuple = ()                            # (where the test for a failure begins, what is only done after a success): the scene that some missions end with


class Reader:
    """The instructions of a script's largest function, which its missions are in"""
    def __init__(self, path, key, natives):
        self.name, self.script, self.natives = os.path.basename(path), iv_script.Script(path, key), natives
        self.list = list(self.script.instructions())
        begins = [at for at, op in self.list if op == ENTER] + [len(self.script.code)]
        self.function = max(zip(begins, begins[1:]), key=lambda pair: pair[1] - pair[0])[0]
        self.index = {at: k for k, (at, _) in enumerate(self.list)}

    def native(self, at):
        return self.natives.get(self.script.u32(at + 3)) if self.script.code[at] == NATIVE else None

    def real(self, at):
        return struct.unpack_from("<f", self.script.code, at + 1)[0]

    def text(self, at):
        code = self.script.code
        return code[at + 2:at + 1 + code[at + 1]].decode("latin1") if code[at] == TEXT else None

    def places(self, wanted):
        """Where a native of this name or this text is"""
        return [at for at, op in self.list if op in (NATIVE, TEXT) and wanted in (self.native(at), self.text(at))]

    def before(self, at, is_it):
        """The last place before this one that is so"""
        return next((p for p, _ in reversed(self.list[:self.index[at]]) if is_it(p)), None)


def end_of(reader, failed):
    """(where the test for a failed mission begins, the register it looks at). There may be several tests, for several ways to fail"""
    timer = reader.before(failed, lambda at: reader.native(at) == "SETTIMERA")
    register = timer and reader.before(timer, lambda at: reader.script.code[at] == STATIC)
    if not register:
        return None, None
    begin = reader.index[register] - 1
    number = number_at(reader.script, reader.list[begin][0])
    while reader.list[begin - 1][1] == JUMP_FALSE and reader.list[begin][0] < reader.script.u32(reader.list[begin - 1][0] + 1) <= timer:
        begin = reader.index[reader.before(reader.list[begin - 1][0], lambda at: reader.script.code[at] == STATIC)] - 1
    return reader.list[begin][0], "own%d" % number


def ending_of(reader, failed):
    """(where begins what is only done after a success, where the mission is over then), if there is a scene in between"""
    passed = next((at for at in reader.places(PASSED) if at > failed), None)
    scene = next((at for at in reader.places(CUTSCENE) if at > failed), None)
    if None in (passed, scene) or scene > passed:
        return None
    test = next(at for at, op in reader.list[reader.index[failed]:] if op == STATIC)
    success = next(at for at, op in reader.list[reader.index[test]:] if op == JUMP_FALSE)
    return reader.script.u32(success + 1), reader.list[reader.index[passed] - 1][0]


def start_of(reader, end, floor):
    """Behind the last marker's test before the first thing that only a mission does"""
    for at in reader.places(ON_FOOT):
        if not floor < at < end or reader.before(at, lambda p: reader.native(p) == MARKER) is None:
            continue
        for place, op in reader.list[reader.index[at]:]:
            if place > at + TEST_LENGTH:
                break
            if op == JUMP_FALSE:
                return behind_tests(reader, reader.script.u32(place + 1), end)
    return None


def behind_tests(reader, start, end):
    """A mission may have more conditions than its marker: each is a test whose other way leads out of the mission, which our graph has seen to already"""
    for k in range(reader.index[start], len(reader.list) - 1):
        (place, op), (after, following) = reader.list[k:k + 2]
        if place > start + TEST_LENGTH or op == NATIVE:
            return start
        if op == JUMP_FALSE:
            leads_out = following == JUMP and not start <= reader.script.u32(after + 1) <= end
            return behind_tests(reader, reader.script.u32(place + 1), end) if leads_out else start
    return start


def busy_from(reader, end, floor):
    """Where the script says that a mission is on, for the last time before this one's end"""
    ops, found = reader.list, None
    for k in range(3, len(ops)):
        if not floor < ops[k][0] < end or ops[k][1] != STORE or ops[k - 1][1] != SHARED:
            continue
        if number_at(reader.script, ops[k - 2][0]) == BUSY and number_at(reader.script, ops[k - 3][0]) == IS_ON:
            found = ops[k - 3][0]
    return found


def in_a_car(reader, start):
    """(the middle of the place, the car's model) for a mission that is begun at the wheel"""
    place, car = (reader.before(start, lambda at: reader.native(at) == name) for name in (IN_PLACE, IN_A_CAR))
    corners = [struct.unpack_from("<f", reader.script.code, at + 1)[0] for at, op in reader.list[:reader.index[place]] if op == REAL][-6:]
    model = number_at(reader.script, reader.list[reader.index[car] - 1][0])
    blip = reader.before(start, lambda at: reader.native(at) == "ADD_BLIP_FOR_COORD")
    height = [struct.unpack_from("<f", reader.script.code, at + 1)[0] for at, op in reader.list[:reader.index[blip]] if op == REAL][-1]
    return (round((corners[0] + corners[3]) / 2, 3), round((corners[1] + corners[4]) / 2, 3), round(height, 3)), model


def marker_before(reader, start):
    marker = reader.before(start, lambda at: reader.native(at) == MARKER)
    reals = [struct.unpack_from("<f", reader.script.code, at + 1)[0] for at, op in reader.list[:reader.index[marker]] if op == REAL]
    return tuple(round(v, 3) for v in reals[-4:-1])                # x, y, z, size


def icon_before(reader, start):
    sprite = reader.before(start, lambda at: reader.native(at) == "CHANGE_BLIP_SPRITE")
    number = number_at(reader.script, reader.list[reader.index[sprite] - 1][0])
    return "vc_radar_" + (ICONS[number - FIRST_ICON] if FIRST_ICON <= number < FIRST_ICON + len(ICONS) else "objective")


def control_after(reader, start, end):
    """The script is past its opening there: Retry goes on from it"""
    for at in reader.places(CONTROL):
        first = next(k for k in range(reader.index[at], 0, -1) if number_at(reader.script, reader.list[k - 1][0]) is None)
        if start < at < end and [number_at(reader.script, p) for p, _ in reader.list[first:reader.index[at]]] == FREE:
            return reader.list[reader.index[at] + 1][0]
    return None


def title_of(reader, start, end):
    """The label of its title, which a mission says itself as it opens: it prints it, or loads its own texts by it (TEX_2, COL_3A, fin).
    Its place in the script says nothing: Avery's second mission is TEX_3"""
    for native in (PRINTS_TITLE, OWN_TEXTS):
        for at in reader.places(native):
            given = [reader.text(p) for p, _ in reader.list[reader.index[at] - 3:reader.index[at]] if reader.text(p)]
            if start <= at < end and given:
                name, number = TITLE.fullmatch(given[0].upper()).groups()
                return "S_%s_%s" % (name, number or 1)
    return None


def missions_of(reader):
    """Those that begin at a marker; the others are races and side jobs of another kind"""
    found, floor = [], 0
    for failed in reader.places(FAILED):
        end, result = end_of(reader, failed)
        start = start_of(reader, end, floor) if end else None
        busy = busy_from(reader, end, floor) if end else None
        is_driven = None not in (start, busy) and busy < start - TEST_LENGTH      # the test on foot was one of the mission's own
        start = busy if is_driven else start
        floor = failed
        title = title_of(reader, start, end) if start else None
        cash = next((at for at in reader.places(REWARD) if at > failed), None)
        if None in (start, title, cash):
            continue
        reward = number_at(reader.script, reader.list[reader.index[cash] + 1][0])
        marker, car = in_a_car(reader, start) if is_driven else (marker_before(reader, start), 0)
        ending = ending_of(reader, failed)
        control = control_after(reader, start, end)
        if ending:
            ending, end = (end, ending[0]), ending[1]
        found.append(Mission(reader.name, reader.function, start, end, result, title, reward, icon_before(reader, start), marker, control, car, ending or ()))
    return found


READ = {}                                         # by their paths: taking one apart takes a while


def reader_of(path, key, natives):
    if path not in READ:
        READ[path] = Reader(path, key, natives)
    return READ[path]


def all_missions(scripts, key, natives):
    found, paths = [], sorted(glob.glob(os.path.join(scripts, "*.sco")))
    left = [path for path in paths if path not in READ]
    if left:
        with ProcessPoolExecutor() as pool:       # one after the other they take 6 s
            READ.update(zip(left, pool.map(Reader, left, repeat(key), repeat(natives))))
    for path in paths:
        reader = reader_of(path, key, natives)
        if reader.list and reader.places(FAILED):
            found += missions_of(reader)
    return found


class Original:
    """What the original's own lists say: names of models, titles, who is in a cutscene"""
    def __init__(self, game, cuts):
        self.names, self.kinds, self.cuts = {}, {}, {os.path.basename(p).lower()[:-4]: p for p in glob.glob(os.path.join(cuts, "**", "*.cut"), recursive=True)}
        self.texts = os.path.join(game, "common", "text", "american.gxt")
        for kind in ("peds", "vehicles"):
            with open(os.path.join(game, "common", "data", kind + ".ide"), errors="replace") as f:
                for name in (line.split(",")[0].strip().lower() for line in f if "," in line and line[0] != "#"):
                    self.names[joaat(name)], self.kinds[joaat(name)] = name, kind
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "parked_cars.tsv")) as f:
            self.cars = {row[0]: row[2] for row in (line.split("\t") for line in f if line[0] != "#")}

        self.things = {joaat(name): name for name in (os.path.basename(p)[:-4].lower() for p in glob.glob(os.path.join(os.environ["VC_THINGS"], "*.wdr")))}

    def title(self, label):
        return iv_text.read(self.texts, iv_text.MAIN, [label])[label]

    def has_text(self, label):
        try:
            return bool(self.title(label))
        except KeyError:
            return False


class Description:
    """What a mission needs, as the translator sees it when it goes through the script"""
    def __init__(self, mission, original, scripts, key, natives):
        self.mission, self.original, self.stand_ins = mission, original, {}
        self.name = re.sub(r"[^a-z0-9]+", "_", original.title(mission.title).lower().replace("'", "")).strip("_")
        about = {**basics(mission), "name": self.name, "stages": [{"name": "opening", "at": mission.start}]}
        script = iv_script.Script(os.path.join(scripts, mission.script), key)
        translation = Translation(about, script, natives, read_library())
        translation.count_natives()
        translation.write_mission()
        self.seen, self.script = translation.program.seen, script
        self.words = {text for given in (self.seen.calls.get(n, []) for n in self.seen.calls) for values in given for v in values for text in self.seen.may_be(v) if isinstance(text, str)}

    def given(self, native, place):
        return sorted(self.seen.given(native, place) - {None}, key=str)

    def number(self, model):
        return joaat(model.lower()) if isinstance(model, str) else model & 0xFFFFFFFF

    def key(self, model):
        return self.original.names.get(self.number(model)) or (model if isinstance(model, str) else "0x%08x" % self.number(model))

    def registers(self, value, seen=frozenset()):
        """All registers that a value may come from"""
        if value.register is None or value.register in seen:
            return seen
        seen = seen | {value.register}
        return seen.union(*(self.registers(kept, seen) for kept in self.seen.stored.get(value.register, [])))

    def kept_where(self, native, is_so):
        """The registers of all people whom a native is called for, where the rest of its arguments are so"""
        return frozenset().union(*(self.registers(who) for who, *rest in self.seen.calls.get(native, []) if is_so(*map(self.seen.may_be, rest))))

    def enemies(self):
        """The models of which somebody hates the player and nobody is on his side; some of a gang have no side at all in the original"""
        hating = self.kept_where("SET_CHAR_RELATIONSHIP", lambda kind, group: HATES in kind and PLAYERS_GROUP in group)
        friends = self.kept_where("SET_CHAR_RELATIONSHIP_GROUP", lambda group: PLAYERS_GROUP in group)
        models_in = lambda registers: {model for native, place in PEOPLE for given in self.seen.calls.get(native, [])
                                       if given[KEPT_IN[native]].constant in registers for model in self.seen.may_be(given[place])}
        return models_in(hating) - models_in(friends)

    def cast(self):
        cast, enemies = {}, self.enemies()
        for native, place in PEOPLE:
            for model in self.given(native, place):
                name = self.original.names.get(self.number(model))
                several = min(LOOKS, sum(model in self.seen.may_be(given[at]) for kind, at in PEOPLE for given in self.seen.calls.get(kind, [])))
                people = [lookalike(name, self.number(model), nth, model in enemies) for nth in range(several)]
                cast[self.key(model)] = {"who": [CHARACTERS[name]] if name in CHARACTERS else [{"model": who, "look": look} for who, look in people]}
        for model in sorted({*self.given("CREATE_CAR", 0), *self.given("IS_CHAR_IN_MODEL", 1)}, key=str):
            slot = self.key(model)
            car = OWN_CARS.get(slot) or self.original.cars.get(slot) or CAR_STAND_INS.get(slot, slot)
            cast[slot] = {"car": car}
            if slot not in self.original.cars and slot not in OWN_CARS:
                self.stand_ins[slot] = car
        for model in self.given("CREATE_OBJECT_NO_OFFSET", 0):
            cast[self.key(model)] = "in scenes"
        return cast

    def cutscenes(self):
        found = {}
        for name in self.given(CUTSCENE, 0):
            cast = iv_cutscene.read(self.original.cuts[name.lower()]).cast
            actors = [model for model, _ in cast]
            found[name] = {"player": next((animation.removesuffix("-0").lower() for model, animation in cast if model in PLAYERS), NO_ROLE)}      # a role has the animation's name
            if any(actor == KENS_DOOR for actor in actors):
                found[name]["place"] = KENS_OFFICE
        return found

    def animations(self):
        """One scene for each, wherever he stands"""
        pairs = sorted({(name, wad) for given in self.seen.calls.get(ANIMATION, []) for name in self.seen.may_be(given[1]) - OWN_WAY for wad in self.seen.may_be(given[2])})
        found = {}
        for name, wad in pairs:
            is_there = name in iv_animation.read(os.path.join(os.environ["VC_ANIMATIONS"], wad.lower() + ".wad"))
            scene = SCENES_OF_SAME_NAME.get((name.lower(), wad.lower()), "a_%s" % name)
            found[name] = {"scene": scene, "role": "somebody", "wad": wad} if is_there else {"wad": wad, "is_missing": True}
        return found

    def drives(self):
        found = {}
        for given in self.seen.calls.get(DRIVE, []):
            for number in self.seen.may_be(given[1]):
                found[str(number)] = {"scene": "drive_%d" % number, "role": "car", "car": self.car_of(given[0]), "moved": [round(v.constant or 0.0, 4) for v in given[2:5]]}
        for number, speed in self.speeds().items():
            found[str(number)]["speed"] = speed
        return found

    def speeds(self):
        """{recording: how fast it is played}. A scene of ours cannot change it on the way: then it has the last speed that is not the usual one from its beginning on"""
        found, drives, before = {}, {}, None
        for name, given in self.seen.in_order:
            car = given[0].register if given else None
            if name == DRIVE:
                drives[car] = given[1].constant
            if name == SPEED and car in drives and given[1].constant not in (None, USUAL_SPEED):
                found[drives[car]] = given[1].constant
                if before not in (DRIVE, SPEED):
                    self.stand_ins["drive %s" % drives[car]] = "at %s from its beginning on, the original changes to that on the way" % given[1].constant
            before = name
        return found

    def car_of(self, value):
        """Which model is in the register that a drive is given"""
        kept = {value.register} | {v.register for v in self.seen.stored.get(value.register, [])}
        models = {model for given in self.seen.calls.get("CREATE_CAR", []) if given[4].constant in kept for model in self.seen.may_be(given[0])}
        return self.key(sorted(models - {None}, key=str)[0]) if models - {None} else None

    def lines(self):
        said = sorted({(given[1].constant, (given[2].constant or "").strip()) for given in self.seen.calls.get(LINE, [])}, key=str)
        return {"t_" + re.sub(r"[^a-z0-9]+", "_", voice.lower()): [voice, label] for voice, label in said}

    def sounds(self):
        names = set(self.given("PLAY_SOUND_FROM_POSITION", 1)) | set(self.given("PLAY_AUDIO_EVENT", 0)) | set(self.given("PRELOAD_STREAM", 0))
        return {name: {"scene": "s_" + name.lower()} for name in sorted(names, key=str)}

    def pickups(self):
        """The original's models for what lies about, each a scene in which it floats"""
        found = {}
        for model in set(self.given("CREATE_PICKUP", 0)) | set(self.given("CREATE_PICKUP_ROTATE", 0)):
            name = self.original.things.get(self.number(model))
            if name:
                found[name] = {"scene": "p_" + name}
            else:
                self.stand_ins["pickup 0x%08x" % self.number(model)] = "a light, its model is not known"
        return found

    def weapons(self):
        unknown = (set(self.given("GIVE_WEAPON_TO_CHAR", 1)) | set(self.given("SET_CURRENT_CHAR_WEAPON", 1))) - WEAPONS
        self.stand_ins.update({"weapon %d" % number: WEAPON_STAND_INS.get(number, "none") for number in unknown})
        return {str(number): WEAPON_STAND_INS[number] for number in sorted(unknown) if number in WEAPON_STAND_INS}

    def outfits(self):
        """Those that ../stdlib/clothes.scr has"""
        numbers = self.given("SET_CHAR_COMPONENT_VARIATION", 2)
        self.stand_ins.update({"clothes %s" % number: "left as it is" for number in numbers if number not in OUTFITS})
        return {str(number): OUTFITS.get(number, 0) for number in numbers}

    def colours(self):
        """GTA VI has no number for them: cars stay as they are made"""
        numbers = self.given("CHANGE_CAR_COLOUR", 1)
        self.stand_ins.update({"colour %s" % number: "left as it is" for number in numbers})
        return {str(number): 0 for number in numbers}

    def texts(self):
        """All of the original's texts that the script names, the mission's own title first"""
        known = lambda label: re.fullmatch(r"[A-Z0-9_]+", label) and self.original.has_text(label)
        return [self.mission.title, *sorted(label for label in self.words if known(label) and label != self.mission.title)]

    def told_first(self):
        """What the map tells below the title: the first objective"""
        shown = [text for native in self.seen.calls if native.startswith("PRINT_") for given in self.seen.calls[native] for v in given for text in self.seen.may_be(v) if isinstance(text, str)]
        return next((text for text in shown if text.upper() == text and self.original.has_text(text) and OBJECTIVE in self.original.title(text)), self.mission.title)

    def pictures(self):
        [file] = self.given("LOAD_TXD", 0) or [None]      # no mission takes pictures from two
        found = {name.lower(): {"file": file} for name in self.given("GET_TEXTURE", 1)}
        scale = [[values[0].constant, values[1].constant] for values in self.seen.calls.get("SET_TEXT_SCALE", []) if values[0].constant and values[0].constant < NAMES_SCALE]
        found.update({label.lower(): {"words": self.original.title(label), "scale": scale[0] if scale else [0.156, 0.267]} for label in self.given("DISPLAY_TEXT", 2)})
        found.update({label.lower(): {"headline": self.original.title(label), "colour": [255, 255, 255, 255]} for label in self.headlines()})
        return found

    def headlines(self):
        """The texts that are shown in the middle; the script paints them"""
        found, is_centred = set(), False
        for name, given in self.seen.in_order:
            if name == "SET_TEXT_CENTRE":
                is_centred = given[0].constant == 1
            if name == "DISPLAY_TEXT" and is_centred:
                found |= {label for label in self.seen.may_be(given[2]) if isinstance(label, str)}
            if name.startswith("DISPLAY_TEXT"):
                is_centred = False
        return found

    def stages(self):
        stages = [{"name": "opening", "at": self.mission.start}]
        if self.mission.control:
            x, y, z = self.mission.marker
            stages.append({"name": "after_opening", "at": self.mission.control, "again": True, "needs": ["iv_put_person(THE_PLAYER, %.3f, %.3f, %.3f, 0.0);" % (x, y, z)]})
        return stages

    def about(self):
        mission, cast = self.mission, self.cast()
        begins_in = {"begins_in": cast[self.key(mission.begins_in)]["car"]} if mission.begins_in else {}
        return {**basics(mission), **begins_in, "name": "vc_" + self.name, "more": self.told_first(), "texts": self.texts(), "pictures": self.pictures(), "cast": cast, "weapons": self.weapons(), "colours": self.colours(),
                "outfits": self.outfits(), "cutscenes": self.cutscenes(), "animations": self.animations(), "drives": self.drives(), "sounds": self.sounds(),
                "lines": self.lines(), "pickups": self.pickups(), "stand_ins": self.stand_ins, "stages": self.stages()}


def basics(mission):
    about = {"script": mission.script, "function": mission.function, "start": mission.start, "end": mission.end, "result": mission.result, "title": mission.title, "reward": mission.reward,
             "icon": mission.icon, "marker": list(mission.marker)}
    if mission.ending:
        begin, success = mission.ending
        about["overrides"] = [{"from": begin, "to": success, "why": "its last scene is only for who has passed it; a failure is shown by the library",
                               "code": "if ({%s} != RESULT_DONE) {goto {@%x};}" % (mission.result, mission.end)}]
    return about


def made_by_hand(title):
    """What ../missions has about a mission: that goes before all that would be found here"""
    for path in glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "missions", "*.toml")):
        with open(path, "rb") as f:
            about = tomllib.load(f)
        if about["title"] == title:
            return about
    return None


def value_text(value):
    if isinstance(value, dict):
        return "{ %s }" % ", ".join("%s = %s" % (json.dumps(k), value_text(v)) for k, v in value.items())
    if isinstance(value, (list, tuple)):
        return "[%s]" % ", ".join(map(value_text, value))
    return json.dumps(value)


def toml_text(about):
    plain = lambda v: not isinstance(v, dict) and not (isinstance(v, list) and v and isinstance(v[0], dict))
    lines = ["%s = %s" % (k, value_text(v)) for k, v in about.items() if plain(v)]
    for name, table in about.items():
        if isinstance(table, dict) and table:
            lines += ["", "[%s]" % name, *("%s = %s" % (json.dumps(str(k)), value_text(v)) for k, v in table.items())]
        for one in table if isinstance(table, list) and not plain(table) else []:
            lines += ["", "[[%s]]" % name, *("%s = %s" % (k, value_text(v)) for k, v in one.items())]
    return "\n".join(lines) + "\n"


def main(scripts, key, natives, game, cuts, title=None, out=None):
    with open(key, "rb") as f:
        key = f.read(32)
    natives = iv_script.native_names(natives)
    missions = all_missions(scripts, key, natives)
    if title is None:
        for mission in missions:
            print(mission.script, mission.title, hex(mission.start), hex(mission.end), mission.result, mission.reward, mission.marker, mission.control and hex(mission.control))
        return
    mission = next(mission for mission in missions if mission.title == title)
    by_hand = made_by_hand(title)
    is_whole = by_hand and not by_hand.get("adds")
    about = {**basics(mission), **by_hand} if is_whole else Description(mission, Original(game, cuts), scripts, key, natives).about()
    if by_hand and not is_whole:
        for name, value in by_hand.items():
            about[name] = {**about.get(name, {}), **value} if isinstance(value, dict) else value
    if not about.get("is_made"):
        from story_order import places            # which itself needs this module
        about["call"] = next(list(map(list, place.lines)) for place in places(scripts, key, natives) if place.title == title)
        if about["call"]:
            about.setdefault("sounds", {})[RINGTONE] = {"scene": "phone_ring"}
    with open(out, "w") as f:
        f.write(toml_text(about))


if __name__ == "__main__":
    if len(sys.argv) not in (6, 8):
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
