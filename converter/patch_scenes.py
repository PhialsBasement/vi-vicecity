"""Makes some scenes of a finished pack again and puts them in the place of the old ones; all else in it stays as it is.

usage: patch_scenes.py PACK SCENES THINGS MODELS TEMPLATES NAME...      PACK: .../pack/vicecity_scenes; the others as for build_scene_pack.py. For what is in a scene's own file:
  its sound, subtitles, roles and times. Changed movements, models, voices or texts need build_scene_pack.py.
"""
import glob
import os
import subprocess
import sys
import tempfile

import build_map_pack as city
import build_scene_pack as build
import scene_things
import vi_actor
from rpf9_namehash import name_hash


def main(pack, scenes, things, originals, templates, *names):
    models = city.read_models(os.path.join(things, "out", "models.tsv"))
    skeleton = vi_actor.read_skeleton(os.path.join(templates, "skeleton.json"))
    with open(os.path.join(templates, "scene_template.zas"), "rb") as f:
        template = f.read()
    archive = os.path.join(pack, "levels", build.PACK + "_scenes.rpf")
    with tempfile.TemporaryDirectory(dir=os.path.dirname(archive)) as folder:
        subprocess.run([os.environ["VICERPF"], "extract", "--exe", os.environ["RPF9_EXE"], archive, "-o", folder], check=True, capture_output=True)
        found = {os.path.basename(path): path for path in glob.glob(folder + "/**/*.zas", recursive=True)}
        for name in names:
            description, arrays = scene_things.read_scene(scenes, name)
            parts = scene_things.things(description, arrays)
            movers = {part.name for part in parts if not part.stands}
            _, scene = build.make_scene(name, description, arrays, skeleton, models, movers, originals, template)
            path = found["%s.zas" % name_hash("vicecity@" + name)[::-1].hex()]
            with open(path, "wb") as f:
                f.write(city.sized(scene, len(scene)))
        files = []
        titles = ["vicecity@" + name for name in scene_things.SCENES]          # by full names: the game looks for more than the number in the file's
        if len(titles) != len(found):
            raise SystemExit("the pack has %d scenes, the lists %d: build it whole" % (len(found), len(titles)))
        for title in titles:
            with open(found["%s.zas" % name_hash(title)[::-1].hex()], "rb") as f:
                files.append((title + ".zas", f.read()))
        before = os.path.getsize(archive)
        city.write_archive(os.path.join(templates, "stock_scenes.rpf"), files, archive)
    print("%d of %d scenes made again, %d kB before, %d now" % (len(names), len(found), before >> 10, os.path.getsize(archive) >> 10))


if __name__ == "__main__":
    if len(sys.argv) < 7:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
