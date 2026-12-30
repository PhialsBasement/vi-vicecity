#!/usr/bin/env bash
# Describes all of the story's missions, and the properties for sale, from the original's scripts. usage: describe_missions.sh VICE_CITY_FOLDER KEY SOURCES OUT
# SOURCES: from unpack_missions.sh. Makes OUT/S_LAW_2.toml and so on, and OUT/sales/sales.toml. What ../missions says about a mission goes before what is found here.
set -euo pipefail
[ $# = 4 ] || { sed -n 2,3p "$0"; exit 2; }
game=$(realpath "$1") key=$(realpath "$2") sources=$(realpath "$3") here=$(cd "$(dirname "$0")" && pwd)
rm -rf "$4"; mkdir -p "$4/sales"; out=$(realpath "$4"); cd "$here"
export VC_VEHICLES=$sources/vehicles VC_ANIMATIONS=$sources/anim VC_THINGS=$sources/things
unset VC_DESCRIPTIONS VC_SETS VC_SCENES
script=("$sources/scripts" "$key" "$sources/natives.h")
titles=$(cut -f1 ../missions/nodes.tsv | grep '^S_')
for title in $titles; do
	while [ "$(jobs -rp | wc -l)" -ge "$(nproc)" ]; do sleep 0.1; done
	python3 describe_mission.py "${script[@]}" "$game" "$sources/cuts" "$title" "$out/$title.toml" > "$out/$title.log" 2>&1 &
done
wait
for title in $titles; do [ -s "$out/$title.toml" ] || { echo "$title could not be described:"; tail -5 "$out/$title.log"; exit 1; }; done
rm "$out"/*.log
python3 property_sales.py "${script[@]}" "$game" "$sources/cuts" "$out/sales/sales.toml"
echo "$(wc -w <<< "$titles") missions described"
python3 test_descriptions.py "$out"
