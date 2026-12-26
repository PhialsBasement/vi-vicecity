#!/usr/bin/env bash
# Puts the scenes' subtitles into text archives of GTA VI, one for each language; all are in English, as Vice City NextGen has them.
# usage: build_scene_text.sh LINES.json TEMPLATE.rpf OUT      LINES: {label: text}; TEMPLATE: american_story000.rpf of the game; writes OUT/LANGUAGE_scenes.rpf
# The table is `vcint`; the list `textdatabases_scenes` names it, so that it is always loaded. Rockstar's names end as the pack's name does (shared_minigame000:
# american_minigame000, textdatabases_minigame000); the list is there by the whole name of the pack too, as it is not known whether the start is left out of every one. Needs VICERPF and RPF9_EXE.
set -euo pipefail
[ $# = 3 ] || { sed -n 2,4p "$0"; exit 2; }
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
list=0caf224e3c78b850.zmt table=6f237815b415ca0e.zldbmt         # the template's list of tables, and a table with room for 74 lines more
languages=(american brazilian chinesesimp chinesetrad french german italian japanese korean mexican polish russian spanish)
mkdir -p "$work/plain" "$work/game/pack/text" "$work/new/pack/text/x.rpf" "$3"
"$VICERPF" cat --exe "$RPF9_EXE" "$2/$list" > "$work/plain/textdatabases_scenes.zmt"
"$VICERPF" cat --exe "$RPF9_EXE" "$2/$table" > "$work/plain/vcint.zldbmt"
"$VICERPF" repack --exe "$RPF9_EXE" --only -o "$work/game/pack/text/x.rpf" "$2" "$work/plain"
"$VICERPF" convert --exe "$RPF9_EXE" "$work/game/pack/text/x.rpf" -o "$work/text"
xml=$(find "$work/text" -name "*.zmt.xml") json=$(find "$work/text" -name "*.zldbmt.json")
[ -f "$xml" ] && [ -f "$json" ] || { echo "the list or the table did not convert" >&2; exit 1; }
python3 - "$xml" "$work/new/pack/text/x.rpf/$(basename "$xml")" << 'PYTHON'
import re, sys
text = open(sys.argv[1], encoding='utf-8').read()
head, *lists = re.split(r'(?=<_0x\w+ n=")', text)
assert len(lists) == 3, 'the list of tables has another form'
delete = lambda part: part.replace('<Item>', '<Item delete="1">').replace('<Item type', '<Item delete="1" type')
always = re.sub(r'<Item delete="1">\w+</Item>', '<Item>vcint</Item>', delete(lists[2]), count=1)
open(sys.argv[2], 'w', encoding='utf-8').write(head + delete(lists[0]) + delete(lists[1]) + always)
PYTHON
python3 - "$1" "$json" "$work/new/pack/text/x.rpf/$(basename "$json")" << 'PYTHON'
import json, sys
ours, stock = (json.load(open(path, encoding='utf-8')) for path in sys.argv[1:3])
json.dump({**{label: '' for label in stock}, **ours}, open(sys.argv[3], 'w', encoding='utf-8'), ensure_ascii=False)
PYTHON
"$VICERPF" mod pack --exe "$RPF9_EXE" -o "$work/made" "$work/game" "$work/new" 2>&1 | tee "$work/log"
if grep -q "no such entry" "$work/log"; then echo "the texts did not go into their files" >&2; exit 1; fi
made=$(find "$work/made" -name x.rpf -type f)
"$VICERPF" extract --exe "$RPF9_EXE" "$made" -o "$work/files"
files=$(dirname "$(find "$work/files" -name "*.zldbmt" | head -1)")
mv "$files"/*.zmt "$files/textdatabases_scenes.zmt"
cp "$files/textdatabases_scenes.zmt" "$files/textdatabases_vicecity_scenes.zmt"
for language in "${languages[@]}"; do
	"$VICERPF" repack --exe "$RPF9_EXE" --only -o "$3/${language}_scenes.rpf" "$made" "$files"
done
"$VICERPF" verify --deep --exe "$RPF9_EXE" "$3/american_scenes.rpf"
