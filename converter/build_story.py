"""Writes the part of the main script that knows the story: the graph's nodes, what follows what, where each mission begins, what is said on the phone before it, and the properties
for sale. All of the original's story is in the graph. What is not converted yet is a node like the others: nobody can finish it, so what follows it waits.

usage: build_story.py DESCRIPTIONS SCRIPTS KEY NATIVES OUT.scr      DESCRIPTIONS: a folder of missions from describe_mission.py, all that the game has
"""
import glob
import json
import os
import sys
import tomllib

import iv_script
import mission_time
import property_sales
import save_places
from describe_mission import reader_of
from mission_tables import SETS, long_number
from rpf9_rename import joaat
from shared_numbers import Step
from story_order import Story

NODES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "missions", "nodes.tsv")
FIRST = "AN_OLD_FRIEND"                           # what those without one before them follow; the main script plays it itself
WORLD_Y, WORLD_Z = 15200.0, -0.7
WEATHERS = {0: "EXTRA_SUNNY", 1: "SUNNY"}         # GTA IV's numbers, by the names in stdlib/world.scr


def read_descriptions(folder):
    found = {}
    for path in sorted(glob.glob(os.path.join(folder, "*.toml"))):
        with open(path, "rb") as f:
            about = tomllib.load(f)
        found[about["title"]] = about
    return found


def call_scene(voice):
    return "t_" + voice.lower()


def node_numbers(titles):
    """{title: number}; new ones go to the end of the file"""
    with open(NODES) as f:
        text = f.read()
    known = {title: int(number, 16) for title, number in (line.split("\t") for line in text.splitlines() if line and line[0] != "#")}
    for title in titles:
        if title not in known:
            known[title] = max(known.values()) + 1
            text += "%s\t0x%08x\n" % (title, known[title])
    with open(NODES, "w") as f:
        f.write(text)
    return known


def choose(head, rows, nothing):
    return "\n".join([head + " {", *("    if (%s) {\n        return %s;\n    }" % row for row in rows), "    return %s;" % nothing, "}"])


def label(name):
    return "0x%08x" % (joaat(name.lower()) if name else 0)


def numbers(*values):
    return ", ".join("%.3f" % value for value in values)


def world(place):
    x, y, z = place
    return numbers(x, y + WORLD_Y, z + WORLD_Z)


def graph(places, name):
    follows = {}
    for place in places:
        for before in place.after or [None]:
            follows.setdefault(before, []).append(place.title)
    pairs = [("node == %s && k == %d" % (name(before) if before else FIRST, k), name(title)) for before, titles in follows.items() for k, title in enumerate(titles)]
    return [
        "func int story_count() { return %d; }" % len(places),
        choose("func int story_at(int index)", [("index == %d" % k, name(place.title)) for k, place in enumerate(places)], "NO_NODE"),
        "// What follows one, k from 0 on",
        choose("func int follower(int node, int k)", pairs, "NO_NODE"),
        "// What has to be over before one begins",
        choose("func int leader(int node, int k)", [("node == %s && k == %d" % (name(place.title), k), name(before)) for place in places for k, before in enumerate(place.after)], "NO_NODE")]


def contact(about, node, time):
    made = "make_contact(%s, %s, %s, %s)" % (world(about["marker"]), node, label(about["title"]), label(about["name"]))
    if "begins_in" in about:
        made = "begun_in(%s, %s)" % (made, long_number(about["begins_in"]))
    return "begun_at(%s, %d, %d)" % (made, *time) if time else made


def needed_times(descriptions, scripts, key, natives):
    """{title: (hour, minute) that it is played in, or None}"""
    readers = {script: reader_of(os.path.join(scripts, script), key, natives) for script in {about["script"] for about in descriptions.values()}}
    return {title: mission_time.needed(readers[about["script"]], about) for title, about in descriptions.items()}


def missions(places, descriptions, times, name):
    have = [place for place in places if place.title in descriptions]
    lines = [("node == %s && k == %d" % (name(place.title), k), label("vicecity@" + call_scene(voice))) for place in have for k, (voice, _) in enumerate(place.lines)]
    contacts = choose("func Contact contact_at(int index)", [("index == %d" % k, contact(descriptions[place.title], name(place.title), times[place.title])) for k, place in enumerate(have)], "none")
    return [
        "// The missions that are converted",
        "func int mission_count() { return %d; }" % len(have),
        contacts.replace("    return none;\n}", "    Contact none;\n    return none;\n}"),
        "// What is said on the phone before one: scenes, k from 0 on",
        choose("func int call_line(int node, int k)", lines, "0")]


def sale(one, number, node, sets):
    """A function that makes one property"""
    sign = lambda model: label("vicecity@p_" + model)
    lines = ["Business self = make_business(%s, %s, %s, %d);" % (world(one.sign), numbers(one.reach[0], one.reach[1] + WORLD_Y), sign(property_sales.FOR_SALE), one.price),
             "set_business_texts(self, %s, %s, %s, %s);" % (label(one.offer), label(one.too_soon), label("vc_" + one.headline), label(one.after)),
             "set_buyers_place(self, %s, %s);" % (world(one.stands), numbers(one.heading))]
    if one.too_soon:
        lines.append("show_before_sale(self, %s);" % sign(property_sales.NOT_YET))
    if one.cutscene:
        room = long_number(SETS % one.cutscene) if one.cutscene in sets else "0"
        hour, minute = one.clock or ("KEEP_CLOCK", 0)
        lines.append("set_business_cutscene(self, make_cutscene(%s, %s, %s, %s, %s), %s);" % (label("vicecity@" + one.cutscene), room, hour, minute, label("cstommy"), WEATHERS[one.weather]))
    lines += ["add_business_shot(self, %s, %s, %s, %d);" % (world(shot.place), world(shot.target), label(shot.text), shot.milliseconds) for shot in one.shots]
    return "// %s\nfunc Sale sale_%d() {\n%s\n    return make_sale(%s, self);\n}" % (one.title, number, "\n".join("    " + line for line in lines), node)


def sales(properties, name, sets):
    chosen = choose("func Sale sale_at(int index)", [("index == %d" % k, "sale_%d()" % k) for k in range(len(properties))], "none")
    return [
        "// The properties for sale",
        "func int sale_count() { return %d; }" % len(properties),
        *(sale(one, k, name(one.title), sets) for k, one in enumerate(properties)),
        chosen.replace("    return none;\n}", "    Sale none;\n    return none;\n}")]


def owner(story, register):
    """Whose finished node gives the player a place to save: the property with this shared number, or the mission that raises it first"""
    sold = [title for step, title in story.sold.items() if step.register == register]
    return sold[0] if sold else story.gives[Step(register, 1)]


def home(place, number, node):
    """A function that makes one place to save"""
    lines = ["Bed bed = make_bed(%s, %s, %s);" % (world(place.stands), numbers(place.heading), label(place.text)),
             "set_bed_area(bed, %s, %s);" % (world(place.low), world(place.high)),
             "Home self = make_home(%s, bed);" % node]
    if place.icon:
        lines.append("show_home_at(self, %s);" % world(place.icon))
    return "func Home home_%d() {\n%s\n    return self;\n}" % (number, "\n".join("    " + line for line in lines))


def homes(story, places, name):
    chosen = choose("func Home home_at(int index)", [("index == %d" % k, "home_%d()" % k) for k in range(len(places))], "none")
    return [
        "// Where he can save",
        "func int home_count() { return %d; }" % len(places),
        *(home(place, k, name(owner(story, place.register))) for k, place in enumerate(places)),
        chosen.replace("    return none;\n}", "    Home none;\n    return none;\n}")]


def main(folder, scripts, key, natives, out):
    with open(key, "rb") as f:
        key = f.read(32)
    with open(os.environ["VC_SETS"]) as f:
        sets = json.load(f)
    descriptions = read_descriptions(folder)
    natives = iv_script.native_names(natives)
    story = Story(scripts, key, natives)
    places = story.places()
    unknown = descriptions.keys() - {place.title for place in places}
    if unknown:
        raise SystemExit("not in the original's story: %s" % ", ".join(sorted(unknown)))
    known = node_numbers([place.title for place in places])
    name = lambda title: "0x%08x" % known[title]
    parts = [*graph(places, name), *missions(places, descriptions, needed_times(descriptions, scripts, key, natives), name), *sales(story.properties, name, sets), *homes(story, save_places.read(scripts, key, natives), name)]
    with open(out, "w") as f:
        f.write("\n\n".join(["// Written by converter/build_story.py from the original's scripts: never change it here, and never publish it.", *parts]) + "\n")
    print("%d nodes in the story: %d missions converted, %d properties, %d still missing" % (
        len(places), len(descriptions), len(story.properties), len(places) - len(descriptions) - len(story.properties)))


if __name__ == "__main__":
    if len(sys.argv) != 6:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
