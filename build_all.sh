#!/usr/bin/env bash
# Builds everything from your own copies of the two games. usage: build_all.sh VICE_CITY_FOLDER OUT
#   VICE_CITY_FOLDER: Vice City NextGen Edition, installed. GTA VI's folder is the one that vi-interiors was set up with.
# Makes OUT/game, whose contents go into GTA VI's folder, and OUT/mods, whose contents go into PengVIn's mods folder. OUT/work has all that is in between, about 15 GB; a second
# run goes on with what is there of the unpacked games. Neither game's folder is changed.
# Needs vi-interiors beside this folder, set up (its setup.sh), Rust, gcc, make, Capstone, zlib, OpenSSL, ffmpeg and OpenVI's requirements.txt. README.md has more.
# VICERPF=PROGRAM takes that vicerpf and builds none; PENGVIN=its source folder builds the loader mod as well.
set -euo pipefail
[ $# = 2 ] || { sed -n 2,8p "$0"; exit 2; }
here=$(cd "$(dirname "$0")" && pwd) vice_city=$(realpath "$1")
export VI_INTERIORS=${VI_INTERIORS:-$(dirname "$here")/vi-interiors}
[ -f "$vice_city/GTAIV.exe" ] && [ -f "$vice_city/pc/anim/cuts.img" ] || { echo "$vice_city is not Vice City NextGen's folder: no GTAIV.exe and pc/anim/cuts.img in it"; exit 1; }
[ -f "$VI_INTERIORS/settings.sh" ] || { echo "run first: $VI_INTERIORS/setup.sh GTA_VI_FOLDER"; exit 1; }
for program in gcc make cargo python3 ffmpeg openssl; do command -v "$program" > /dev/null || { echo "install $program first"; exit 1; }; done
. "$VI_INTERIORS/settings.sh"
mkdir -p "$2"; out=$(realpath "$2") work=$out/work; mkdir -p "$work/tools"
export PSOLIB=$OPENVI/openvi/psolib PYTHONPATH=$OPENVI/openvi:$OPENVI/openvi/psolib
say() { echo; echo "== $*"; }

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

say "the city"
"$here/converter/build_city.sh" "$vice_city" "$work/city"
say "the cutscenes"
"$here/converter/build_scenes.sh" "$vice_city" "$work/city" "$work/scenes"
say "the main script's services and the parked cars"
"$here/port/make_services.sh" "$work"
rm -rf "$work/vehicles"; "$VICERPF" convert --exe "$RPF9_EXE" "$RPF9_GAME/packs.rpf/323df7ea46ec4c21.rpf" -o "$work/vehicles" > /dev/null
python3 -W ignore "$here/converter/parked_cars.py" "$work/city/wpl" "$work/vehicles" "$here/game/parked_spots.scr" | head -1
say "the scripts"
"$here/build.sh" "$work/script"

say "the result"
rm -rf "$out/game" "$out/mods"; mkdir -p "$out/game/pack" "$out/mods/addon-packs"
cp -r "$work/city/packs/pack/vicecity_map" "$work/scenes/packs/pack/vicecity_scenes" "$work/script/pack/vicecity" "$out/game/pack/"
cp "$work"/city/out/{water,minimap,blips,graph,junctions,navmesh}.json "$work/script/scripts.json" "$out/mods/addon-packs/"
if [ -n "${PENGVIN:-}" ]; then
	[ "$(realpath "$PENGVIN")" = "$(realpath -m "$VI_INTERIORS/../pengvin")" ] || { echo "the loader mod looks for PengVIn's source in $(dirname "$VI_INTERIORS")/pengvin"; exit 1; }
	(cd "$VI_INTERIORS/loader-mod" && CARGO_TARGET_DIR=$work/mod cargo build --release --quiet)
	cp "$work/mod/release/libaddon_packs.so" "$out/mods/addon-packs/addon-packs.so"; cp "$VI_INTERIORS/loader-mod/mod.toml" "$out/mods/addon-packs/"
fi
du -sh "$out/game" "$out/mods" | sed 's/^/  /'
