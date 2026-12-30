#!/usr/bin/env bash
# Converts Vice City NextGen's cutscenes, and what its missions play and say, to a pack for GTA VI. usage: build_scenes.sh VICE_CITY_FOLDER CITY SOURCES WORK
# CITY: the WORK of build_city.sh, which has to have run. SOURCES: from unpack_missions.sh. Makes WORK/packs/pack/vicecity_scenes, and WORK/packs/sets.json for build_story.py.
# Needs what build_city.sh needs, ffmpeg, and VC_DESCRIPTIONS, from describe_missions.sh. What is encoded is kept in WORK/cache.
set -euo pipefail
[ $# = 4 ] || { sed -n 2,4p "$0"; exit 2; }
game=$(realpath "$1") city=$(realpath "$2") sources=$(realpath "$3") here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$4"; work=$(realpath "$4") tools=$city/tools key=$city/key.bin texts=$game/common/text/american.gxt
export RPF9_EXE=$RPF9_GAME/game_scarlett_master.exe PSOLIB=$OPENVI/openvi/psolib PYTHONPATH=$here:$OPENVI/openvi:$OPENVI/openvi/psolib
export VC_VEHICLES=$sources/vehicles VC_CACHE=$work/cache
mkdir -p "$VC_CACHE"
cd "$work"
[ -f template/game_models.txt ] || "$here/scene_templates.sh" template
# The original's own scenes, and those that the introduction and the first missions need besides
rm -rf scenes
python3 "$here/export_scenes.py" "$sources/cuts" "$sources/models" "$texts" scenes
python3 "$here/iv_audio.py" "$key" "$game/pc/audio/Sfx" scenes/audio
recordings=$game/common/data/cdimages/carrec.img
python3 "$here/scene_arrival.py" "$recordings" "$key" "$texts" scenes
python3 "$here/scene_alley.py" "$recordings" "$key" "$sources/anim/amb@payphone.wad" "$sources/people/m_m_koreacook_01.wft" "$sources/models" scenes
python3 "$here/scene_talk.py" "$texts" scenes
# Those of all other missions, and of the properties for sale
mkdir -p made; rm -f made/*
for description in "$VC_DESCRIPTIONS"/*.toml "$VC_DESCRIPTIONS"/sales/*.toml; do
	! grep -q '^is_made = true' "$description" || continue
	while [ "$(jobs -rp | wc -l)" -ge "$(nproc)" ]; do sleep 0.1; done
	python3 "$here/mission_scenes.py" "$description" "$key" "$game" "$sources" scenes > "made/$(basename "$description" .toml)" 2>&1 || touch "made/$(basename "$description" .toml).failed" &
done
wait
cat made/*
if compgen -G "made/*.failed" > /dev/null; then echo "not all scenes could be made: $(cd made && echo *.failed)" >&2; exit 1; fi
python3 "$here/scene_texts.py" "$texts" scenes lines.json
# Their sets and what people hold
rm -rf things packs; mkdir -p things
ln -s "$city/template" things/template
python3 "$here/scene_things.py" scenes "$sources/models" things
(cd things && "$tools/convert_models" . city.tsv "$here/states.tsv" "$game/common/data/materials/materials.dat" out && "$tools/convert_textures" . out vcne)
"$here/build_scene_sound.sh" scenes/audio template template/vicecity.scenes.rpf
rm -rf template/text
"$here/build_scene_text.sh" lines.json template/text_template.rpf template/text
python3 -W ignore "$here/build_scene_pack.py" scenes things "$sources/models" template packs
python3 -W ignore "$here/test_scene_pack.py" packs/pack/vicecity_scenes scenes template/game_models.txt template/game_looks.json "$sources/models" template/skeleton.json
python3 "$here/test_ship.py" things/out/models/vcne_tuga_0s.zdr scenes
