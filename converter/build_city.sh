#!/usr/bin/env bash
# Converts all of Vice City NextGen's map to a pack for GTA VI. usage: build_city.sh VICE_CITY_FOLDER WORK      makes WORK/packs/pack/vicecity_map
# Needs RPF9_GAME, OPENVI, PSOLIB (OpenVI's openvi/psolib), VICERPF (the program) and vi-interiors beside this folder,
# VC_DESCRIPTIONS, from describe_missions.sh, and VC_SOURCES, from unpack_missions.sh. WORK takes about 12 GB.
set -euo pipefail
[ $# = 2 ] || { sed -n 2,4p "$0"; exit 2; }
game=$(realpath "$1") here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$2/out/models"
work=$(realpath "$2") name=vicecity_map tools=$(realpath "$2")/tools
sea=(0 15200 -0.7) ground=(-3072 18944)            # SEA_SPOT and GROUND_ of build_map_pack.py
scripts=("$VC_SOURCES/scripts" "$work/key.bin" "$VC_SOURCES/natives.h")
make -s -C "$here" BUILD="$tools"
[ -d "$work/wdr" ] || "$here/unpack.sh" "$game" "$work"
[ -f "$work/template/pavements.rpf" ] && [ -f "$work/template/navmesh.rpf" ] && [ -f "$work/template/zones.rpf" ] && [ -f "$work/template/minimap.rpf" ] && [ -f "$work/template/blips.rpf" ] && [ -f "$work/template/discovery.xml" ] || "$here/templates.sh" "$work"
cd "$work"
python3 -W ignore "$here/test_map_files.py" template
python3 -W ignore "$here/test_states.py"
"$tools/iv_city" . "$game" city.tsv > city.log
"$tools/convert_models" . city.tsv "$here/states.tsv" "$game/common/data/materials/materials.dat" out
"$VICERPF" extract --exe "$RPF9_GAME/game_scarlett_master.exe" template/models.rpf -p "*.zdr" -o stock_models
python3 "$here/check_model_fields.py" stock_models out/models
python3 "$here/test_doors.py" out
"$tools/convert_lights" . city.tsv out
"$tools/convert_textures" . out vcne
mkdir -p nod nav
"$tools/iv_archive" key.bin "$game/pc/data/cdimages/paths.img" nod .nod
python3 -W ignore "$here/convert_roads.py" nod out      # the points that convert_collision finds the floors under
"$tools/convert_collision" . city.tsv "$here/states.tsv" "$game/common/data/materials/materials.dat" "$game/common/data/water.dat" out "${sea[@]}" "${ground[@]}"
export PYTHONPATH=$OPENVI/openvi${PYTHONPATH:+:$PYTHONPATH}
python3 -W ignore "$here/test_ground.py" template out
python3 -W ignore "$here/plan_water.py" "$game/common/data/water.dat" out "$name"            # out/water.json goes in the loader mod's folder
python3 -W ignore "$here/convert_roads.py" nod out template city.tsv
python3 -W ignore "$here/test_roads.py" out template
python3 -W ignore "$here/convert_minimap.py" nod out            # out/minimap.json goes in the loader mod's folder too
python3 -W ignore "$here/test_minimap.py" out
python3 -W ignore "$here/build_offers.py" template/discovery.zmt template/discovery.xml offers.zmt
mkdir -p icons out/offers
mv offers.zmt out/offers/7770a5c1e0538492.zmt            # the name `discovery`
"$tools/iv_pictures" "$game/pc/textures/blips.wtd" icons
python3 -W ignore "$here/build_blips.py" icons out "$name"            # out/blips.json too
mkdir -p font
"$tools/iv_pictures" "$game/pc/textures/fonts.wtd" font
for dictionary in $(sed -n 's/.*"file" = "\([a-z0-9_]*\)".*/\1/p' "$VC_DESCRIPTIONS"/*.toml | sort -u); do
	mkdir -p "pictures/$dictionary"; "$tools/iv_pictures" "$game/pc/textures/$dictionary.wtd" "pictures/$dictionary"
done
mkdir -p pictures
python3 -W ignore "$here/iv_words.py" "$game/common/data/fonts.dat" font/font1.dds out pictures            # what the missions show on the screen
python3 -W ignore "$here/plan_graph.py" out "$name"            # out/graph.json too
python3 -W ignore "$here/test_graph.py" out
python3 -W ignore "$here/plan_junctions.py" nod out city.tsv "$name"            # out/junctions.json goes in the loader mod's folder too
python3 -W ignore "$here/test_junctions.py" out city.tsv "$name"
"$tools/iv_archive" key.bin "$game/pc/data/cdimages/navmeshes.img" nav .wnv
python3 -W ignore "$here/convert_navmesh.py" nav nod out "$name"            # out/navmesh.json goes in the loader mod's folder too
python3 -W ignore "$here/test_navmesh.py" nav out
python3 -W ignore "$here/convert_pavements.py" nav nod out template
python3 -W ignore "$here/test_pavements.py" nav out
python3 -W ignore "$here/build_zones.py" out vicecity_map template "${scripts[@]}"
python3 -W ignore "$here/test_zones.py" out vicecity_map "${scripts[@]}"
python3 -W ignore "$here/build_map_pack.py" . out "$name" packs
"$VICERPF" convert --exe "$RPF9_GAME/game_scarlett_master.exe" "packs/pack/$name/levels/${name}_metadata.rpf" -o back
"$VICERPF" convert --exe "$RPF9_GAME/game_scarlett_master.exe" "packs/pack/$name/levels/${name}_blips.rpf" -o back_icons
python3 -W ignore "$here/test_blips.py" icons back_icons out/blips.json
python3 -W ignore "$here/test_words.py" "$game/common/data/fonts.dat" font/font1.dds back_icons
"$VICERPF" convert --exe "$RPF9_GAME/game_scarlett_master.exe" "packs/pack/$name/levels/${name}_offers.rpf" -o back_offers
python3 -W ignore "$here/test_offers.py" "$(find back_offers -name "*.xml")" template/discovery.xml
python3 -W ignore "$here/check_map_pack.py" . out back
python3 -W ignore "$here/check_textures.py" . out vcne
"$VICERPF" cat --exe "$RPF9_GAME/game_scarlett_master.exe" "packs/pack/$name/levels/${name}_metadata.rpf/${name}_signals_types.ztyp" > signals.ztyp
python3 -W ignore "$here/test_signals.py" signals.ztyp
