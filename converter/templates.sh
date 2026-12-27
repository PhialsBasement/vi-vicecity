#!/usr/bin/env bash
# Takes the stock files that new ones start from out of the game. usage: templates.sh UNPACKED      makes UNPACKED/template
# Needs RPF9_GAME and VICERPF. They are North Beach's archives, that of the sliding doors, that of the ground heights, that of the road nodes and that of the map's tiles, found by the hash of their path.
set -euo pipefail
[ $# = 1 ] || { sed -n 2,3p "$0"; exit 2; }
models=7394702d1570f964 metadata=ea7019705e178511 doors=cb3415e4608824c7 ground=56c320e9ffaba360 roads=b7602f9ff0471984 minimap=e35bbde809a4d16a exe=$RPF9_GAME/game_scarlett_master.exe
work=$1/template
mkdir -p "$work"
for name in models metadata doors ground roads minimap; do
	"$VICERPF" extract --exe "$exe" "$RPF9_GAME/levels.rpf" -p "*${!name}*" -o "$work"
	mv "$work/levels.rpf/${!name}.rpf" "$work/$name.rpf"
done
rmdir "$work/levels.rpf"
# The decks of boats are the smallest archive of navmeshes.
"$VICERPF" extract --exe "$exe" "$RPF9_GAME/navmeshes.rpf" -p "*bfaeeec0ca2e5b03*" -o "$work"
mv "$work/navmeshes.rpf/bfaeeec0ca2e5b03.rpf" "$work/navmesh.rpf"
rmdir "$work/navmeshes.rpf"
# The icons of the map and the like.
icons=1c4d3f300425de73
"$VICERPF" extract --exe "$exe" "$RPF9_GAME/textures.rpf" -p "*$icons.rpf" -o "$work"
mv "$work/textures.rpf/$icons.rpf" "$work/blips.rpf"
rmdir "$work/textures.rpf"
# The entries of the map, and as XML.
story=$RPF9_GAME/pack/story000/story000.rpf offers=adb7eb2135e25386
"$VICERPF" extract --exe "$exe" "$story" -p "*$offers.rpf" -o "$work/story"
mv "$(find "$work/story" -name "$offers.rpf")" "$work/offers.rpf"
"$VICERPF" cat --exe "$exe" "$work/offers.rpf/7770a5c1e0538492.zmt" > "$work/discovery.zmt"
"$VICERPF" convert --exe "$exe" "$work/offers.rpf/7770a5c1e0538492.zmt" -o "$work/story"
mv "$(find "$work/story" -name "*.xml")" "$work/discovery.xml"
rm -r "$work/story"
# The pavement nodes, and a small tile of them with all kinds of block.
"$VICERPF" extract --exe "$exe" "$RPF9_GAME/levels.rpf" -p "*33750916ae6750d1*" -o "$work"
mv "$work/levels.rpf/33750916ae6750d1.rpf" "$work/pavements.rpf"
rmdir "$work/levels.rpf"
"$VICERPF" cat --exe "$exe" "$work/pavements.rpf/b0693302fc804b4e.zmt" > "$work/pavements.zmt"
# A door that swings, and the definitions of the game's plain doors.
props=$RPF9_GAME/levels.rpf/levels/americas/props
"$VICERPF" cat --exe "$exe" "$props/doors/am_door_standard.rpf/prop_am_door_comind_11a_l.zft" > "$work/door.zft"
door=2465a37fd420fa88          # the hash of that door's name
"$VICERPF" ls --json --exe "$exe" "$props/doors/am_door_standard.rpf" | python3 -c 'import json, sys
print(next(e["virtual"] for e in map(json.loads, sys.stdin) if e["hash"] == sys.argv[1]))' $door > "$work/door.size"
"$VICERPF" cat --exe "$exe" "$props/level_design/am_ld_doors_metadata.rpf/am_ld_doors.ztyp" > "$work/doors.ztyp"
"$VICERPF" cat --exe "$exe" "$props/roadside/am_streetlights_metadata.rpf/am_streetlights.ztyp" > "$work/streetlights.ztyp"
"$VICERPF" cat --exe "$exe" "$props/roadside/am_trafficlights_metadata.rpf/cd6d4664b840c6fd.ztyp" > "$work/signals.ztyp"
"$VICERPF" cat --exe "$exe" "$work/ground.rpf/watersystemheightmap-1396.ztd" > "$work/ground.ztd"
# One with a model that shows at some hours only.
"$VICERPF" cat --exe "$exe" "$RPF9_GAME/levels.rpf/levels/americas/map/environment/island_01/city/virginia_keys/vk_metadata.rpf/e930777530a513e8.ztyp" > "$work/timed.ztyp"
# A small tile of road nodes that has spots for traffic and junctions, and one of a city.
"$VICERPF" cat --exe "$exe" "$work/roads.rpf/nodes2131.zmt" > "$work/roads_small.zmt"
"$VICERPF" cat --exe "$exe" "$work/roads.rpf/nodes2368.zmt" > "$work/roads_city.zmt"
"$VICERPF" cat --exe "$exe" "$work/roads.rpf/17676d8d47281cdf.zmt" > "$work/roads_all.zmt"      # the list of all roads
# Shapes with zones, a layer that names files of shapes, a manifest that names one layer, and an archive of such files.
"$VICERPF" cat --exe "$exe" "$RPF9_GAME/levels.rpf/levels/americas/gameshapes/americascommon.rpf/0abae1ce7d6e8b73.zmt" > "$work/zones.zmt"
"$VICERPF" cat --exe "$exe" "$RPF9_GAME/levels.rpf/levels/americas/gameshapes/americascommon.rpf/db93cd19f62419fd.zmt" > "$work/layer.zmt"
"$VICERPF" cat --exe "$exe" "$RPF9_GAME/levels.rpf/levels/americas/gameshapes/americascommon.rpf/990da3f3f21dc889.zmt" > "$work/spots.zmt"      # places where the player comes back
"$VICERPF" cat --exe "$exe" "$RPF9_GAME/levels.rpf/levels/americas/gameshapes/americascommon.rpf/28a926c0db863475.zmt" > "$work/walkers.zmt"      # who walks where in Leonida's Vice Beach
"$VICERPF" cat --exe "$exe" "$RPF9_GAME/levels.rpf/levels/americas/gameshapes/americascommon.rpf/7beb5ca4a7d0ef2c.zmt" > "$work/districts.zmt"      # Leonida's police districts
"$VICERPF" cat --exe "$exe" "$RPF9_GAME/levels.rpf/levels/americas/map/environment/island_01/city/fisher_island/fi_metadata.rpf/7dc655e564187485.zmt" > "$work/manifest.zmt"
minigame=$RPF9_GAME/pack/shared_minigame000/shared_minigame000.rpf zones=56a27056fb9613e1
"$VICERPF" extract --exe "$exe" "$minigame" -p "*$zones*" -o "$work"
mv "$work/pack/shared_minigame000/shared_minigame000.rpf/$zones.rpf" "$work/zones.rpf"
rmdir -p --ignore-fail-on-non-empty "$work/pack/shared_minigame000/shared_minigame000.rpf"
for file in f70ac3b208412304.ztyp 672cbd0cb0b51d89.zmap; do "$VICERPF" cat --exe "$exe" "$work/metadata.rpf/$file" > "$work/$file"; done
