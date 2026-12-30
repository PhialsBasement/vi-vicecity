#!/usr/bin/env bash
# Builds all of Vice City for GTA VI from your own copies of the two games.
# usage: VICE_CITY=FOLDER GTA_VI=FOLDER ./build_all.sh OUT
#   VICE_CITY   Vice City NextGen Edition, installed: the folder with GTAIV.exe
#   GTA_VI      GTA VI, Xbox build 1.0.2.1: the folder with game_scarlett_master.exe
# Makes OUT/game, whose contents go into GTA VI's folder, and OUT/mods, whose contents go into PengVIn's mods folder. Neither game's folder is changed.
# OUT/work has all that is in between, about 20 GB. A second run goes on with what is there of the unpacked games; delete OUT/work to begin anew.
# Gets vi-interiors and OpenVI by itself if they are not beside this folder. README.md says what has to be installed. VICERPF=PROGRAM takes that vicerpf and builds none.
set -euo pipefail
stop() { echo "$*" >&2; exit 1; }
[ $# = 1 ] && [ -n "${VICE_CITY:-}" ] && [ -n "${GTA_VI:-}" ] || { sed -n 2,8p "$0"; exit 2; }
here=$(cd "$(dirname "$0")" && pwd)
[ -f "$VICE_CITY/GTAIV.exe" ] && [ -f "$VICE_CITY/pc/anim/cuts.img" ] || stop "VICE_CITY=$VICE_CITY is not Vice City NextGen's folder: no GTAIV.exe and pc/anim/cuts.img in it"
[ -f "$GTA_VI/game_scarlett_master.exe" ] && [ -f "$GTA_VI/data.rpf" ] || stop "GTA_VI=$GTA_VI is not GTA VI's folder: no game_scarlett_master.exe and data.rpf in it"
vice_city=$(realpath "$VICE_CITY") gta_vi=$(realpath "$GTA_VI")
for program in git gcc make cargo python3 ffmpeg openssl curl; do command -v "$program" > /dev/null || stop "install $program first"; done
say() { echo; echo "== $*"; }

export VI_INTERIORS=${VI_INTERIORS:-$(dirname "$here")/vi-interiors}
[ -d "$VI_INTERIORS" ] || git clone https://github.com/PhialsBasement/vi-interiors-vicecity "$VI_INTERIORS"
[ -f "$VI_INTERIORS/loader-mod/vendor/pengvin-mod/Cargo.toml" ] || stop "$VI_INTERIORS is not the vi-interiors that this needs, or an old one: https://github.com/PhialsBasement/vi-interiors-vicecity"
[ -f "$VI_INTERIORS/settings.sh" ] || "$VI_INTERIORS/setup.sh" "$gta_vi"            # finds the keys in your copy of the game; asks first
. "$VI_INTERIORS/settings.sh"
[ "$(realpath "$RPF9_GAME")" = "$gta_vi" ] || stop "vi-interiors was set up with another GTA VI, $RPF9_GAME: delete $VI_INTERIORS/settings.sh"
python3 -c 'import numpy, pefile, PIL, unicorn' || stop "run first: pip install -r $here/requirements.txt"

mkdir -p "$1"; out=$(realpath "$1") work=$(realpath "$1")/work; mkdir -p "$work/tools" "$work/city"
export PSOLIB=$OPENVI/openvi/psolib PYTHONPATH=$OPENVI/openvi:$OPENVI/openvi/psolib PYTHONDONTWRITEBYTECODE=1

say "tools"
if [ -z "${VICERPF:-}" ]; then
	export VICERPF=$work/vicerpf/bin/vicerpf
	# The version that all of this was made and tested with
	[ -x "$VICERPF" ] || cargo install --quiet --locked --root "$work/vicerpf" --git https://github.com/0x000NULL/vicerpf --rev ef4620d9fef7e0498680d96b4376a28cae1df060 vicerpf
fi
# compile PROGRAM FILES: the files are patterns in OpenVI's tools
compile() { (cd "$OPENVI/tools" && gcc -O2 -w -o "$work/tools/$1" $2 -lcapstone -lm); }
compile scrasm_dis "scrasm_dis.c scrasm_blocks.c scrasm_ops.c"
compile scrdec "scrdec.c scrdec_*.c"
compile vmfind vmfind.c
city_tools=$work/city/tools key=$work/city/key.bin
make -s -C "$here/converter" BUILD="$city_tools"
"$city_tools/iv_key" "$vice_city/GTAIV.exe" "$key"

say "GTA VI's scripts"
export RPF9_VM_CFG=$work/vm.cfg RPF9_SCRIPT_ARCHIVE=$work/scripts
if [ ! -f "$RPF9_VM_CFG" ]; then
	archive=6f50e302767e8a04.rpf from=$RPF9_GAME/pack/story000/story000_script.rpf
	rm -rf "$work/unpacked" "$work/scripts"; mkdir "$work/scripts"
	"$VICERPF" extract --exe "$RPF9_EXE" "$from/$archive" -o "$work/unpacked" > /dev/null
	folder=$(find "$work/unpacked" -name "$archive" -type d)
	# each by its place in the whole file, as OpenVI's tools name them
	start=$("$VICERPF" ls -l --exe "$RPF9_EXE" "$from" | awk -v a="/$archive" 'index($NF, a) {print $3}')
	"$VICERPF" ls -l --exe "$RPF9_EXE" "$from/$archive" | while read -r _ _ place _ _ _ path; do mv "$folder/$(basename "$path")" "$(printf '%s/0x%x.bin' "$work/scripts" $((0x$start + 0x$place)))"; done
	rm -r "$work/unpacked"
	"$work/tools/vmfind" "$RPF9_EXE" "$work/scripts/0x2bdd000.bin" "$work/vm.new" > "$work/vmfind.log"
	mv "$work/vm.new" "$RPF9_VM_CFG"
fi

say "the missions, read from Vice City's scripts"
export VC_SOURCES=$work/sources VC_DESCRIPTIONS=$work/descriptions
"$here/converter/unpack_missions.sh" "$vice_city" "$city_tools" "$VC_SOURCES"
"$here/converter/describe_missions.sh" "$vice_city" "$key" "$VC_SOURCES" "$VC_DESCRIPTIONS"
say "the city"
"$here/converter/build_city.sh" "$vice_city" "$work/city"
say "the cutscenes, voices and texts"
"$here/converter/build_scenes.sh" "$vice_city" "$work/city" "$VC_SOURCES" "$work/scenes"
say "the vehicles"
"$here/converter/build_vehicles.sh" "$vice_city" "$city_tools" "$work/vehicles"

say "the main script's services and the parked cars"
"$here/port/make_services.sh" "$work"
rm -rf "$work/car_records"; "$VICERPF" convert --exe "$RPF9_EXE" "$RPF9_GAME/packs.rpf/323df7ea46ec4c21.rpf" -o "$work/car_records" > /dev/null
python3 -W ignore "$here/converter/parked_cars.py" "$work/city/wpl" "$work/car_records" "$here/game/parked_spots.scr"
say "the story and its missions, as scripts of ours"
export VC_SCENES=$work/scenes/scenes VC_SETS=$work/scenes/packs/sets.json VC_VEHICLES=$VC_SOURCES/vehicles
python3 "$here/converter/build_story.py" "$VC_DESCRIPTIONS" "$VC_SOURCES/scripts" "$key" "$VC_SOURCES/natives.h" "$here/game/missions.scr"
"$here/converter/translate_missions.sh" "$VC_DESCRIPTIONS" "$key" "$VC_SOURCES"
"$here/build.sh" "$work/script"
say "the loader mod"
(cd "$VI_INTERIORS/loader-mod" && CARGO_TARGET_DIR=$work/mod cargo build --release --locked --quiet)

say "the result"
rm -rf "$out/game" "$out/mods"; mkdir -p "$out/game/pack" "$out/mods/addon-packs"
cp -r "$work/city/packs/pack/vicecity_map" "$work/scenes/packs/pack/vicecity_scenes" "$work/vehicles/pack/vicecity_vehicles" "$work/script/pack/vicecity" "$out/game/pack/"
cp "$work"/city/out/{water,minimap,blips,graph,junctions,navmesh}.json "$work/script/scripts.json" "$VI_INTERIORS/loader-mod/mod.toml" "$out/mods/addon-packs/"
cp "$work/mod/release/libaddon_packs.so" "$out/mods/addon-packs/addon-packs.so"
du -sh "$out/game" "$out/mods" | sed 's/^/  /'
echo "With the game closed, copy what is in $out/game into GTA VI's folder, and what is in $out/mods into PengVIn's mods folder."
