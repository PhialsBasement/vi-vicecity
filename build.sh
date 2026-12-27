#!/usr/bin/env bash
# Compile the story's scripts, check them, and put them in a pack. usage: build.sh OUT     makes OUT/pack/vicecity
# Needs OPENVI, RPF9_SCRIPT_ARCHIVE and RPF9_VM_CFG (OpenVI's README, Settings), and vi-interiors set up beside this folder.
set -euo pipefail
[ $# = 1 ] || { sed -n 2,3p "$0"; exit 2; }
out=$(realpath -m "$1")
cd "$(dirname "$0")"
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
tools=$OPENVI/tools
gcc -O2 -w -o "$work/scrasm" "$tools"/scrasm.c "$tools"/scrasm_layout.c "$tools"/scrasm_ops.c
gcc -O2 -w -o "$work/scrasm_dis" "$tools"/scrasm_dis.c "$tools"/scrasm_blocks.c "$tools"/scrasm_ops.c
gcc -O2 -w -o "$work/vmcheck" "$tools"/vmcheck.c
python3 test_natives.py *.scr game/*.scr stdlib/*.scr
python3 "$tools/scrcc/scrcc.py" --bin "$work" stdlib/example.scr "$work/example.sasm"            # only whether it compiles
mkdir "$work/vm" "$work/scripts"
number=1
for source in *.scr; do
	name=$(basename "$source" .scr)
	python3 "$tools/scrcc/scrcc.py" --bin "$work" "$source" "$work/$name.sasm"
	"$work/scrasm" "$RPF9_VM_CFG" "$work/$name.sasm" "$work/scripts/$name.bin"
	cp "$work/scripts/$name.bin" "$work/vm/0x$((number++)).bin"
done
"$work/vmcheck" "$RPF9_VM_CFG" "$work/vm" | tee "$work/checked"
grep -q " 0 failures" "$work/checked"
python3 -W ignore build_pack.py vicecity "$out" "$work"/scripts/*.bin
python3 -W ignore test_pack.py vicecity "$out" "$work"/scripts/*.bin
