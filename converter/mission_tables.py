"""What a translated mission takes from its description, as functions of ours that stdlib/iv asks: who plays a model of GTA IV's, which weapon, colour and clothes one is, and which
scene is a cutscene, an animation, a drive, a line or a sound.

Two lists come of it. `missing`: what the script needs and neither the description nor the library knows. `to_do`: what is known and not there yet: a part that the owner has not
cast ({ uncast = "who it is", candidates = [...] }), and scenes and pictures that the converters have to make. Only a test build may have any of the second."""
import json
import os

import described
import scene_things
from cast import CAST
from rpf9_namehash import name_hash
from rpf9_rename import joaat
from scene_talk import TALKS

IN_SCENES = "in scenes"                           # in the place of who plays a model: our scenes show it
UNCAST, NOT_CAST = "uncast", "not cast"
SETS = "vicecity_scenes_%s"                       # the part of the map with a cutscene's set, from build_scene_pack.py
LINE, ANIMATION, DRIVE, CUTSCENE = "ADD_LINE_TO_CONVERSATION", "TASK_PLAY_ANIM_NON_INTERRUPTABLE", "START_PLAYBACK_RECORDED_CAR_WITH_OFFSET", "START_CUTSCENE_NOW"
# GTA IV's sprites from the burger shop on have the order of these names in GTAIV.exe
FIRST_ICON = 21
ICONS = ("burgershot chicken vlad internet manny littlejacob roman faustin safehouse taxi berniecrane brucie cia dwayne elizabeta gambetti jimmy mcderrick mcfrancis mcgerry mckatie "
         "mcpackie philbell playboyx rayboccino 8ball bar boattour bowling clothes club darts dwayne_red girlfriend playboyx_red helitour restaurant station weapons police fire "
         "hospital male female raceflag stripclub").split()
OWN_WAY = {"shuffle_seat_ps"}                     # animations that stdlib/iv/seats.scr has a task for
CITY_AT = 0.0, 15200.0, -0.7                      # Vice City's place in GTA VI's world
EXPLOSION = "FX_exp"                              # in the names of GTA IV's effects
RUINS = {"destr1": "vicecity_map_building_site", "destr2": "vicecity_map_factory"}      # states.tsv has both, whole and ruined
NO_ROLE = ""                                      # a cutscene without the player: he is not seen meanwhile
MADE = set(scene_things.SCENES)                   # scenes of the pack
PICTURES_MADE = {name.removeprefix("vc_") for name in described.pictures()} | {"plain"}      # in vc_screen
SEVERAL_LINES = " "                               # what the original writes for a line without a text
# Who a test build has in the place of somebody who is not cast. Everybody knows by the look that it is none of the owner's choices
TEST_PERSON, TEST_CAR = ("a_m_m_aa_corporate_formal_mixed_high_00", "outfit_01"), "infernus2"
# Numbers of GTA IV's that the library has to know: (native, argument): (what it is, those that it knows, the description's table for others)
KNOWN = {("FORCE_WEATHER_NOW", 0): ("weather", {0, 1, 4, 7}, None),
         ("FORCE_WEATHER", 0): ("weather", {0, 1, 4, 7}, None), ("ADD_EXPLOSION", 3): ("explosion", {0, 13}, None),
         ("IS_CONTROL_PRESSED", 1): ("button", {4, 23, 181, 182}, None),
         ("TASK_CAR_MISSION_COORS_TARGET_NOT_AGAINST_TRAFFIC", 5): ("way of driving", {4}, None),
         ("CREATE_PICKUP_ROTATE", 0): ("thing to pick up", {joaat(m) for m in ("w_hammer", "w_bat", "w_ak47", "w_psg1", "w_uzi", "w_m4", "w_mp5", "w_cue", "w_eagle", "w_grenade", "w_pumpshot", "w_rifle", "cj_first_aid_pickup", "ec_bpjacket", "mission_keis2")}, None)}
WEAPONS = {0, 1, 2, 3, 4, 7, 10, 12, 13, 14, 15, 16, 23, 43}        # that stdlib/iv/arms.scr knows


def number(name):
    """A name's joaat, or the number itself where nobody knows the name"""
    if isinstance(name, int):
        return name & 0xFFFFFFFF
    return int(name, 16) if name.startswith("0x") else joaat(name.lower())


def scene_number(name):
    return number("vicecity@" + name)


def picture_number(name):
    return number("vc_" + name)


def long_number(name):
    """GTA VI's 64-bit number of a model or a part of the map"""
    return "0x%016x" % int.from_bytes(name_hash(name), "little")


def choice(head, rows, otherwise=()):
    """A function of ours that does the lines of each condition that is so"""
    lines = [head + " {"]
    for condition, does in rows:
        lines += ["    if (%s) {" % condition, *("        " + line for line in does), "    }"]
    return "\n".join([*lines, *("    " + line for line in otherwise), "}"])


class Tables:
    def __init__(self, about, seen):
        self.about, self.seen, self.missing, self.to_do, self.sets = about, seen, [], [], []
        if "VC_SETS" in os.environ:
            with open(os.environ["VC_SETS"]) as f:
                self.sets = json.load(f)

    def text(self):
        self.check_numbers()
        return "\n\n".join([
            self.cast(), self.cutscenes(), self.scenes("animations", ANIMATION, "func void give_animation(IvThing thing, int number, int name, int dictionary)"),
            self.scenes("drives", DRIVE, "func void give_drive(IvThing thing, int name)"), self.lines(), self.sounds(), self.pickups(), self.objects(), self.pictures(), self.icons(),
            self.numbers("weapons", self.weapons() - WEAPONS - {None}, "weapon_of", "0"), self.numbers("colours", self.seen.given("CHANGE_CAR_COLOUR", 1), "paint_of", "0"),
            self.numbers("outfits", self.seen.given("SET_CHAR_COMPONENT_VARIATION", 2) - {None}, "outfit_of", "NO_OUTFIT")])      # None: what a script gives back, which it had from the library

    # --- the two lists ---
    def key(self, name):
        return number(int(name) if isinstance(name, str) and name.isdigit() else name)

    def needs(self, what, wanted, table):
        """Notes what the script asks for and the description does not have"""
        known = {self.key(name) for name in self.about.get(table, {})}
        for one in sorted(wanted, key=str):
            if one is None:
                self.missing.append("%s: which one is only known as the script runs" % what)
            elif number(one) not in known:
                self.missing.append("%s %s" % (what, one if isinstance(one, str) or one in range(1 << 16) else "0x%08x" % number(one)))

    def not_cast(self, what, about):
        self.to_do.append("%s: %s, %s%s" % (NOT_CAST, what, about[UNCAST], " (%s)" % ", ".join(about["candidates"]) if about.get("candidates") else ""))

    def scene(self, name, what):
        if name not in MADE:
            self.to_do.append("to be made: scene %s, %s" % (name, what))
        return scene_number(name)

    def check_numbers(self):
        for (native, place), (what, known, _) in KNOWN.items():
            unknown = {one for one in self.seen.given(native, place) if one is not None and one not in known and number(one) not in known}
            self.missing += ["%s %s: stdlib/iv does not know it" % (what, one) for one in sorted(unknown, key=str)]

    def weapons(self):
        """Also those that are given through a function of the script's"""
        return self.seen.given("GIVE_WEAPON_TO_CHAR", 1) | self.seen.given("SET_CURRENT_CHAR_WEAPON", 1)

    # --- the functions ---
    def cast(self):
        models = set().union(*(self.seen.given(native, place) for native, place in (
            ("CREATE_CHAR", 1), ("CREATE_CAR", 0), ("IS_CHAR_IN_MODEL", 1), ("CREATE_OBJECT_NO_OFFSET", 0), ("CREATE_CHAR_INSIDE_CAR", 2), ("CREATE_CHAR_AS_PASSENGER", 2))))
        self.needs("somebody or something to play model", models, "cast")
        return choice("func void give_part(IvThing thing, int number)", [row for model, part in self.about.get("cast", {}).items() for row in self.part(model, part)])

    def part(self, model, part):
        is_it = "thing.model == 0x%08x" % number(model)
        if part == IN_SCENES:
            return []
        if UNCAST in part:
            self.not_cast(model, part)
            car = part.get("is_car", False)
            name, look = (TEST_CAR, 0) if car else TEST_PERSON
            return [(is_it, ["thing.stand_in = %s;     // %s, %s: %s" % (long_number(name), NOT_CAST, model, name), "thing.look = 0x%08x;" % number(look), "thing.is_uncast = 1;"])]
        if "car" in part:
            return [(is_it, ["thing.stand_in = %s;     // %s" % (long_number(part["car"]), part["car"])])]
        rows = []
        for k, who in enumerate(part["who"], 1):
            name, look = CAST[who] if isinstance(who, str) else (who["model"], who["look"])
            nth = "number %s %d" % ("==" if k < len(part["who"]) else ">=", k)
            rows.append(("%s && %s" % (is_it, nth), ["thing.stand_in = %s;     // %s" % (long_number(name), name), "thing.look = 0x%08x;     // %s" % (number(look), look)]))
        return rows

    def cutscenes(self):
        self.needs("cutscene", self.seen.given(CUTSCENE, 0), "cutscenes")
        rows = []
        for name, about in self.about.get("cutscenes", {}).items():
            room = long_number(about["set"]) if "set" in about else long_number(SETS % name) if name in self.sets else "0"
            if about["player"] != NO_ROLE:
                self.check_role(name, about["player"])
            role = number(about["player"]) if about["player"] != NO_ROLE else 0
            does = ["scene = make_cutscene(0x%08x, %s, KEEP_CLOCK, 0, 0x%08x);" % (self.scene(name, "a cutscene"), room, role)]
            if "place" in about:
                does.append("place_cutscene(scene, %.3f, %.3f, %.3f);" % tuple(about["place"]))
            does += self.blasts(name)
            rows.append(("name == 0x%08x" % number(name), does))
        return choice("func Cutscene cutscene_of(int name)", rows, ["return scene;"]).replace("{\n", "{\n    Cutscene scene = make_cutscene(0, 0, KEEP_CLOCK, 0, 0);\n", 1)

    def blasts(self, name):
        """What blows up in a cutscene, and the building that it leaves in ruins"""
        path = os.path.join(os.environ.get("VC_SCENES", ""), name + ".json")
        if not os.path.exists(path):
            return []
        with open(path, encoding="utf-8") as f:
            scene = json.load(f)
        lines = ["add_blast(scene, %d, %.3f, %.3f, %.3f);" % (effect["start_ms"], *(p + o + s for p, o, s in zip(effect["position"], scene["offset"], CITY_AT)))
                 for effect in scene["effects"] if EXPLOSION in effect["effect"]]
        if name in RUINS:
            lines.append("ruin_in_scene(scene, %s, %s);" % tuple(long_number("%s_%s" % (RUINS[name], state)) for state in ("whole", "ruined")))
        return lines

    def check_role(self, name, role):
        """The player has to have a role that the scene knows, else he stands about in it"""
        path = os.path.join(os.environ.get("VC_SCENES", ""), name + ".json")
        if not os.path.exists(path):
            self.to_do.append("not checked: whether cutscene %s has the role %s" % (name, role))
            return
        with open(path, encoding="utf-8") as f:
            roles = {actor["name"].removesuffix("-0").lower() for actor in json.load(f)["actors"]}
        if role not in roles:
            self.missing.append("the role %s in cutscene %s, which has %s" % (role, name, ", ".join(sorted(roles))))

    def scenes(self, table, native, head):
        self.needs(table[:-1], self.seen.given(native, 1) - OWN_WAY, table)
        rows = []
        for name, about in self.about.get(table, {}).items():
            if "scene" not in about:             # the original does not have it either: he just stands
                continue
            what = "%s %s%s" % (table[:-1], name, ", " + about["what"] if "what" in about else "")
            for scene, is_he in self.who_plays(native, name, about):
                number_of = self.scene(scene, what)
                rows.append(("name == 0x%08x%s" % (self.key(name), is_he), ["thing.animation = 0x%08x;     // %s" % (number_of, scene), "thing.role = 0x%08x;" % number(about["role"])]))
        return choice(head, rows)

    def who_plays(self, native, name, about):
        """[(scene, the condition that it is this one)]: one scene, or one for each register with somebody who does it, as a scene is at one place"""
        if not about.get("each"):
            return [(about["scene"], "")]
        registers = {given[0].register for given in self.seen.calls.get(native, []) if name in self.seen.may_be(given[1])}
        return [("%s_%d" % (about["scene"], self.seen.local(register)), " && iv_get(%d) == number" % register) for register in sorted(registers)]

    def lines(self):
        scenes = {(voice, label or ""): name for name, (voice, label) in {**TALKS, **{n: tuple(row) for n, row in self.about.get("lines", {}).items()}}.items()}
        said = sorted({(given[1].constant, given[2].constant) for given in self.seen.calls.get(LINE, [])}, key=str)
        rows = []
        for voice, label in said:
            name = scenes.get((voice, label.strip()))
            if name is None:
                self.missing.append("the scene of a line: a row  \"NAME\": (\"%s\", %s)" % (voice, '"%s"' % label.strip() if label.strip() else None))
                continue
            rows.append(("voice == 0x%08x && label == 0x%08x" % (number(voice), number(label)), ["return 0x%08x;     // %s" % (self.scene(name, "a line, %s %s" % (voice, label.strip())), name)]))
        return choice("func int scene_of_line(int voice, int label)", rows, ["return 0;"])

    def sounds(self):
        wanted = self.seen.given("PLAY_SOUND_FROM_POSITION", 1) | self.seen.given("PLAY_AUDIO_EVENT", 0) | self.seen.given("PRELOAD_STREAM", 0)
        self.needs("sound", wanted, "sounds")
        rows = [("name == 0x%08x" % number(name), ["return 0x%08x;     // %s" % (self.scene(about["scene"], "the sound %s" % name), about["scene"])]) for name, about in self.about.get("sounds", {}).items()]
        return choice("func int scene_of_sound(int name)", rows, ["return 0;"])

    def pickups(self):
        rows = [("model == 0x%08x" % number(name), ["return 0x%08x;     // %s" % (self.scene(about["scene"], "%s, floating" % name), about["scene"])]) for name, about in self.about.get("pickups", {}).items()]
        return choice("func int scene_of_pickup(int model)", rows, ["return 0;"])

    def objects(self):
        rows = [("model == 0x%08x" % number(name), ["return 0x%08x;     // %s" % (self.scene(about["scene"], "%s, standing" % name), about["scene"])]) for name, about in self.about.get("objects", {}).items()]
        return choice("func int scene_of_object(int model)", rows, ["return 0;"])

    def pictures(self):
        names = {name for name in self.seen.given("GET_TEXTURE", 1) | self.seen.given("DISPLAY_TEXT", 2) if name is not None}
        if self.seen.given("DRAW_SPRITE", 0):
            names.add("plain")
        self.to_do += ["to be made: picture vc_%s in vc_screen" % name.lower() for name in sorted(names) if name.lower() not in PICTURES_MADE]
        return choice("func int picture_of(int name)", [("name == 0x%08x" % number(name), ["return 0x%08x;     // vc_%s" % (picture_number(name), name.lower())]) for name in sorted(names)], ["return 0;"])

    def icons(self):
        """What marks a place on the map, where it is not the usual sign"""
        sprites = sorted(one for one in self.seen.given("CHANGE_BLIP_SPRITE", 1) if one is not None and FIRST_ICON <= one < FIRST_ICON + len(ICONS))
        names = [(one, "vc_radar_" + ICONS[one - FIRST_ICON]) for one in sprites]
        return choice("func int icon_of(int sprite)", [("sprite == %d" % one, ["return 0x%08x;     // %s" % (number(name), name)]) for one, name in names], ["return 0;"])

    def numbers(self, table, wanted, name, nothing):
        """Weapons, colours and clothes: a number of GTA IV's to one of ours"""
        self.needs(table[:-1], wanted, table)
        rows = []
        for one, about in self.about.get(table, {}).items():
            if isinstance(about, dict) and UNCAST in about:
                self.not_cast("%s %s" % (table[:-1], one), about)
                continue
            if about == 0:                       # as it is made
                continue
            rows.append(("number == %d" % int(one), ["return %s;     // %s" % (about if isinstance(about, int) else "0x%08x" % number(about), about)]))
        return choice("func int %s(int number)" % name, rows, ["return %s;" % nothing])
