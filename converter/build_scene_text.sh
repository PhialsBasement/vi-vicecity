#!/usr/bin/env bash
# Puts the scenes' subtitles into text archives of GTA VI, one for each language; all are in English, as Vice City NextGen has them.
# usage: build_scene_text.sh LINES.json TEMPLATE.rpf OUT      LINES: {label: text}; TEMPLATE: american_story000.rpf of the game; writes OUT/LANGUAGE_scenes.rpf
# The table is `vcint`; the index `textdatabases_scenes` names it in two lists.
# Needs VICERPF and RPF9_EXE.
set -euo pipefail
[ $# = 3 ] || { sed -n 2,4p "$0"; exit 2; }
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
list=0caf224e3c78b850.zmt table=c471367291c773f3.zldbmt         # the template's list of tables, and a table with room for 3202 texts besides its own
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
# The first list has the tables that are always loaded and searched, the third has all of them, those of the first as well
with_ours = lambda part: re.sub(r'<Item delete="1">\w+</Item>', '<Item>vcint</Item>', delete(part), count=1)
open(sys.argv[2], 'w', encoding='utf-8').write(head + with_ours(lists[0]) + delete(lists[1]) + with_ours(lists[2]))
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
mv "$files"/*.zmt "$files/$list"
mv "$files"/*.zldbmt "$files/vcint.zldbmt"                        # by its name, from which the tool makes the hash that the game looks for
python3 "$(dirname "$0")/fix_text_lists.py" "$work/plain/textdatabases_scenes.zmt" "$files/$list"
# The index under two names, and neither has the tag by which the game would find it by itself: so the scripts name the table, and the loader mod's texts.rs keeps it loaded
mv "$files/$list" "$files/textdatabases_scenes.zmt"
cp "$files/textdatabases_scenes.zmt" "$files/textdatabases_vicecity_scenes.zmt"
for language in "${languages[@]}"; do
	"$VICERPF" repack --exe "$RPF9_EXE" --only -o "$3/${language}_scenes.rpf" "$2" "$files"
done
"$VICERPF" info --exe "$RPF9_EXE" "$3/american_scenes.rpf" | grep -qE "b7076b6245d35fb5 +3 values" || { echo "an entry has no hash of its name" >&2; exit 1; }
"$VICERPF" verify --deep --exe "$RPF9_EXE" "$3/american_scenes.rpf"
