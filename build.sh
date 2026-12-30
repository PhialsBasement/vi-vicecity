#!/usr/bin/env bash
# Compile the story's scripts, check them, and put them in a pack. usage: build.sh OUT     makes OUT/pack/vicecity, and OUT/scripts.json for the loader mod
# Needs OPENVI, RPF9_SCRIPT_ARCHIVE and RPF9_VM_CFG (OpenVI's README, Settings), and vi-interiors set up beside this folder. The missions that converter/translate_missions.sh has
# put into missions/ are built too; one of them goes before a script of the same name that was written by hand.
set -euo pipefail
[ $# = 1 ] || { sed -n 2,4p "$0"; exit 2; }
out=$(realpath -m "$1")
cd "$(dirname "$0")"
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
tools=$OPENVI/tools
gcc -O2 -w -o "$work/scrasm" "$tools"/scrasm.c "$tools"/scrasm_layout.c "$tools"/scrasm_ops.c
gcc -O2 -w -o "$work/scrasm_dis" "$tools"/scrasm_dis.c "$tools"/scrasm_blocks.c "$tools"/scrasm_ops.c
gcc -O2 -w -o "$work/vmcheck" "$tools"/vmcheck.c
sources=(); for source in *.scr missions/*.scr; do [ -f "$source" ] && { [ -f "missions/$source" ] || sources+=("$source"); }; done
python3 test_natives.py "${sources[@]}" game/*.scr stdlib/*.scr stdlib/iv/*.scr
python3 "$tools/scrcc/scrcc.py" --bin "$work" stdlib/example.scr "$work/example.sasm"            # only whether it compiles
mkdir "$work/vm" "$work/scripts" "$work/logs"

compile() { # SCRIPT NUMBER
	local name; name=$(basename "$1" .scr)
	python3 "$tools/scrcc/scrcc.py" --bin "$work" "$1" "$work/$name.sasm"
	"$work/scrasm" "$RPF9_VM_CFG" "$work/$name.sasm" "$work/$name.bin"
	python3 "$tools/scrcc/check_static_refs.py" "$work/$name.bin" "$RPF9_SCRIPT_ARCHIVE"
	python3 "$tools/scrcc/check_pair_ends.py" "$work/$name.bin"
	cp "$work/$name.bin" "$work/vm/$(printf '0x%x' "$2").bin"
	mv "$work/$name.bin" "$work/scripts/$name.bin"            # last: whoever is here is right
}
number=1
for source in "${sources[@]}"; do
	while [ "$(jobs -rp | wc -l)" -ge "$(nproc)" ]; do sleep 0.1; done
	(set -e; compile "$source" $((number))) > "$work/logs/$(basename "$source" .scr)" 2>&1 &
	number=$((number + 1))
done
wait
for source in "${sources[@]}"; do
	name=$(basename "$source" .scr)
	[ -s "$work/scripts/$name.bin" ] || { echo "$source could not be compiled:"; tail -8 "$work/logs/$name"; exit 1; }
done
echo "${#sources[@]} scripts compiled"
"$work/vmcheck" "$RPF9_VM_CFG" "$work/vm" | tee "$work/checked"
grep -q " 0 failures" "$work/checked"
python3 -W ignore build_pack.py vicecity "$out" "$work"/scripts/*.bin
python3 -W ignore test_pack.py vicecity "$out" "$work"/scripts/*.bin
