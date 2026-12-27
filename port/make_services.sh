#!/usr/bin/env bash
# Writes game/services.scr from your own copy of the game. usage: make_services.sh WORK
# Needs OPENVI, RPF9_VM_CFG and RPF9_SCRIPT_ARCHIVE; WORK/tools has scrasm_dis and scrdec. Keeps WORK/story.sasm, which the simulator (test_story.py) needs too.
set -euo pipefail
[ $# = 1 ] || { sed -n 2,3p "$0"; exit 2; }
work=$(realpath "$1") tools=$OPENVI/tools story=0x2bdd000
cd "$(dirname "$0")"
"$work/tools/scrasm_dis" "$RPF9_VM_CFG" "$RPF9_SCRIPT_ARCHIVE/$story.bin" "$work/story.sasm" > /dev/null
rm -rf "$work/decompiled"; mkdir "$work/decompiled"
"$work/tools/scrdec" -e "$tools/engine_methods.tsv" -t "$tools/engine_types.tsv" -s "$story" "$RPF9_VM_CFG" "$RPF9_SCRIPT_ARCHIVE" "$work/decompiled" > "$work/decompiled/log" 2>&1
export STORY_LISTING=$work/story.sasm STORY_DECOMPILED=$(ls "$work"/decompiled/${story}_*.c)
python3 port.py "$work/services.scr" --vice-city
mv "$work/services.scr" ../game/services.scr
