"""Whether each scene that the missions need is one thing only: two missions that call different animations or sounds by one name would get the same.

usage: test_descriptions.py DESCRIPTIONS      from describe_missions.sh
"""
import collections
import glob
import json
import os
import sys
import tomllib

TABLES = ("animations", "drives", "sounds", "pickups", "objects")
NOT_THE_SOURCE = ("scene", "role")                # of what a table says: the rest is what the scene is made of


def sources(about):
    """(scene, what it is made of) of a mission"""
    for table in TABLES:
        for name, one in about.get(table, {}).items():
            source = {key: value for key, value in one.items() if key not in NOT_THE_SOURCE}
            if "scene" in one and source:
                yield one["scene"], json.dumps([table, name.lower(), source], sort_keys=True)
    for scene, line in about.get("lines", {}).items():
        yield scene, json.dumps(line)


def main(folder):
    used_for = collections.defaultdict(lambda: collections.defaultdict(list))
    paths = glob.glob(os.path.join(folder, "**", "*.toml"), recursive=True)
    for path in sorted(paths):
        with open(path, "rb") as f:
            for scene, source in sources(tomllib.load(f)):
                used_for[scene][source].append(os.path.basename(path).removesuffix(".toml"))
    clashes = {scene: missions for scene, missions in used_for.items() if len(missions) > 1}
    for scene, missions in clashes.items():
        print("FAILED: %s is different things: %s" % (scene, "; ".join("%s in %s" % (source, ", ".join(titles)) for source, titles in missions.items())))
    if clashes or not paths:
        raise SystemExit(1)
    print("%d scenes in %d descriptions, each of them one thing" % (len(used_for), len(paths)))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(sys.argv[1])
