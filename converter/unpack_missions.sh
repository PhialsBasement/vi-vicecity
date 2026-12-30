#!/usr/bin/env bash
# Takes what the missions and cutscenes are made of out of Vice City NextGen. usage: unpack_missions.sh VICE_CITY_FOLDER TOOLS OUT
# TOOLS: made by unpack.sh, with key.bin beside it. Makes in OUT: scripts (.sco), cuts, anim, people, models, things, vehicles, and natives.h, the names of GTA IV's natives.
set -euo pipefail
[ $# = 3 ] || { sed -n 2,3p "$0"; exit 2; }
game=$(realpath "$1") tools=$(realpath "$2") here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$3"; out=$(realpath "$3") key=$tools/../key.bin
[ ! -f "$out/finished" ] || exit 0
natives_url=https://raw.githubusercontent.com/Zolika1351/iv-sdk/dddbd3f54b146bdb3a9852809e48e5cb169af3cd/include/Scripting/NativeHashes.h
natives_sum=2a75ac84dfed14bbb1ad154cb483796791da9bee82f775a07c9bd257384bc845

take() { # ARCHIVE FOLDER KIND...
	mkdir -p "$out/$2"
	for kind in "${@:3}"; do "$tools/iv_archive" "$key" "$game/$1" "$out/$2" ".$kind"; done
}
props=pc/data/maps/vc_generic/mission_props.img
take common/data/cdimages/script.img scripts sco
take pc/anim/cuts.img cuts cut wad
take pc/anim/anim.img anim wad
take pc/models/cdimages/componentpeds.img people wft
take pc/models/cdimages/vehicles.img vehicles wft wtd
for folder in things models; do
	take pc/models/cdimages/weapons.img $folder wdr wtd
	take $props $folder wdr wtd
	take pc/data/maps/props/lev_des/minigame.img minigame wdr
	cp "$out/minigame/cj_first_aid_pickup.wdr" "$out/$folder/"
done
rm -r "$out/minigame"

take pc/anim/cutsprops.img models wdr
take $props props wft
take pc/data/maps/vc_generic/vc_generic.img city wft wtd
cp "$out"/props/*.wft "$out/city/barrel1.wft" "$out/models/"
cp "$out/vehicles/tuga.wft" "$out/vehicles/tuga.wtd" "$out/models/"            # the Colonel's yacht
# A model's textures are looked for under its own name; these share another's, as the original's .ide files say
textures() { cp "$1" "$out/models/$2.wtd"; }
textures "$out/models/stend_prodanoT.wtd" stend_prodano
textures "$out/models/stend_prodanoT.wtd" stend_prodano2
textures "$out/models/vc_mob_phone.wtd" vc_phone_pick_up
textures "$out/models/dynamite.wtd" vc_rc_bomb
textures "$out/city/dynbarrels.wtd" barrel1
rm -r "$out/props" "$out/city"
python3 "$here/make_border.py" "$out/models/vc_mob_phone.wtd" motorola "$out/models/vc_pinkk.wtd"

curl -sSfL "$natives_url" -o "$out/natives.h"
echo "$natives_sum  $out/natives.h" | sha256sum --check --quiet
touch "$out/finished"
