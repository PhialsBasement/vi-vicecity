#!/usr/bin/env bash
# Vice City's own vehicles, two limousines and the radio-controlled helicopter and plane, from the original's files to a pack. usage: build_vehicles.sh VICE_CITY_FOLDER TOOLS WORK
# TOOLS: made by unpack.sh, with key.bin beside it. Makes WORK/pack/vicecity_vehicles. Needs RPF9_EXE, OPENVI and VI_INTERIORS.
# What GTA VI's vehicles have in common comes from your own copy of the game, into WORK/laws. It is made of Rockstar's files: do not publish it.
set -euo pipefail
[ $# = 3 ] || { sed -n 2,4p "$0"; exit 2; }
game=$(realpath "$1") tools=$(realpath "$2") here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$3"; work=$(realpath "$3") key=$tools/../key.bin; cd "$work"
laws=$work/laws stock=$work/laws/stock original=$work/original
export PYTHONPATH=$here:$OPENVI/openvi:$OPENVI/openvi/psolib:$VI_INTERIORS PYTHONWARNINGS=ignore

flyers() { # FOLDER NAME...: what these have in common
	python3 "$here/vehicle_model_laws.py" flyers "$laws" "$laws/$1" "${@:2}"
	python3 "$here/vehicle_record_laws.py" flyers "$stock" "$laws" "$laws/$1" "${@:2}"
}
if [ ! -f "$laws/finished" ]; then
	python3 "$here/vehicle_stock.py" "$stock"
	python3 "$here/vehicle_model_laws.py" cars "$laws"
	python3 "$here/vehicle_record_laws.py" cars "$stock" "$laws"
	flyers helicopter buzzard maverick seasparrow supervolito swift volatus
	flyers four_blades supervolito swift
	flyers plane duster duster2 mallard mammatus dodo
	python3 "$here/four_blades.py" "$laws/helicopter" "$laws/four_blades"
	for kind in helicopter plane; do python3 "$here/vehicle_handling_laws.py" $kind "$stock/vehiclehandling.bin" "$stock/${kind}_handling.json"; done
	touch "$laws/finished"
fi

mkdir -p "$original/wft" "$original/wtd" "$original/pictures"
for kind in wft wtd; do "$tools/iv_archive" "$key" "$game/pc/models/cdimages/vehicles.img" "$original/$kind" ".$kind"; done
for dictionary in stretch cognoscenti tourmav rcbaron vehshare vehshare_truck; do
	mkdir -p "$original/pictures/$dictionary"; "$tools/iv_pictures" "$original/wtd/$dictionary.wtd" "$original/pictures/$dictionary"
done

rm -rf made pack; mkdir made
vehicle() { # NAME ORIGINAL COLOUR LAWS: the colour is the original's own in carcols.dat
	local model=$original/wft/$2.wft plain=$original/$2.ivmd
	"$tools/iv_dump_model" "$model" "$plain"
	python3 "$here/new_car.py" "$1" "$plain" "$model" "$3" "$original/pictures" "$4" "$tools/convert_vehicle" made
	python3 "$here/new_car_records.py" "$1" "$plain" "$model" "$4/records.json" made
	python3 "$here/check_vehicle.py" "$1" "$plain" "$model" made > "made/$1.checks" || { cat "made/$1.checks"; exit 1; }
	tail -1 "made/$1.checks"
}
vehicle vcstretch stretch ab9276 "$laws"                    # 110, copper beige, as Recruitment Drive and Martha's Mug Shot paint it
vehicle vclovecar cognoscenti 140002 "$laws"                # 36, desert red, its only one
vehicle vcrcheli tourmav ffffff "$laws/helicopter"          # its livery covers its paint
vehicle vcrcplane rcbaron ffffff "$laws/plane"              # its picture has its colours
names=(vcstretch vclovecar vcrcheli vcrcplane)
sort -u made/*.tsv > made/textures.tsv
"$tools/convert_textures" "$original" made vicecity_vehicles
python3 "$here/build_car_pack.py" "$stock" made made/vicecity_vehicles.ttpf . "${names[@]}"
python3 "$here/check_car_pack.py" "$stock" made pack/vicecity_vehicles "${names[@]}"
