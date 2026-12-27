#!/usr/bin/env bash
# Converts Vice City NextGen's cutscenes, and the lines and tunes that its missions play, to a pack for GTA VI. usage: build_scenes.sh VICE_CITY_FOLDER CITY WORK
# CITY: the WORK of build_city.sh, which has to have run. Makes WORK/packs/pack/vicecity_scenes. Needs what build_city.sh needs, and ffmpeg.
set -euo pipefail
[ $# = 3 ] || { sed -n 2,3p "$0"; exit 2; }
game=$(realpath "$1") city=$(realpath "$2") here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$3"; work=$(realpath "$3") tools=$city/tools key=$city/key.bin texts=$game/common/text/american.gxt
export RPF9_EXE=$RPF9_GAME/game_scarlett_master.exe PSOLIB=$OPENVI/openvi/psolib PYTHONPATH=$here:$OPENVI/openvi:$OPENVI/openvi/psolib
cd "$work"
[ -f template/game_models.txt ] || "$here/scene_templates.sh" template
# The original's: animations, models, voices
mkdir -p cuts models
for kind in cut wad; do "$tools/iv_archive" "$key" "$game/pc/anim/cuts.img" cuts ".$kind"; done
"$tools/iv_archive" "$key" "$game/pc/anim/cutsprops.img" models .wdr
mkdir -p vehicles
for kind in wft wtd; do "$tools/iv_archive" "$key" "$game/pc/models/cdimages/vehicles.img" vehicles ".$kind"; done
cp vehicles/tuga.wft vehicles/tuga.wtd models/            # the Colonel's yacht
python3 "$here/export_scenes.py" cuts models "$texts" scenes
python3 "$here/iv_audio.py" "$key" "$game/pc/audio/Sfx" scenes/audio
python3 "$here/scene_arrival.py" "$game/common/data/cdimages/carrec.img" "$key" "$texts" scenes
for source in anim/anim.img=wad=anim models/cdimages/componentpeds.img=wft=people data/maps/vc_generic/mission_props.img=wdr=models data/maps/vc_generic/mission_props.img=wtd=models; do
	IFS== read -r from kind to <<< "$source"; mkdir -p "$to"; "$tools/iv_archive" "$key" "$game/pc/$from" "$to" ".$kind"
done
python3 "$here/scene_alley.py" "$game/common/data/cdimages/carrec.img" "$key" anim/amb@payphone.wad people/m_m_koreacook_01.wft models scenes
python3 "$here/scene_talk.py" "$texts" scenes
python3 "$here/scene_texts.py" "$texts" scenes lines.json
# Their sets and what people hold
rm -rf things packs; mkdir -p things
ln -s "$city/template" things/template
python3 "$here/scene_things.py" scenes models things
(cd things && "$tools/convert_models" . city.tsv "$here/states.tsv" "$game/common/data/materials/materials.dat" out && "$tools/convert_textures" . out vcne)
"$here/build_scene_sound.sh" scenes/audio template template/vicecity.scenes.rpf
rm -rf template/text
"$here/build_scene_text.sh" lines.json template/text_template.rpf template/text
python3 -W ignore "$here/build_scene_pack.py" scenes things models template packs
python3 -W ignore "$here/test_scene_pack.py" packs/pack/vicecity_scenes scenes template/game_models.txt template/game_looks.json models template/skeleton.json
python3 "$here/test_ship.py" things/out/models/vcne_tuga_0s.zdr scenes
