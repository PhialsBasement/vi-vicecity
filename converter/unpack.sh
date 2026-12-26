#!/usr/bin/env bash
# Take the map's files out of Vice City NextGen. usage: unpack.sh GAME_FOLDER OUT
set -euo pipefail
[ $# = 2 ] || { sed -n 2p "$0"; exit 2; }
game=$1 out=$(realpath -m "$2"); cd "$(dirname "$0")"
make -s BUILD="$out/tools"
"$out/tools/iv_key" "$game/GTAIV.exe" "$out/key.bin"
for kind in wdr wtd wbn wbd wft wpl; do
	mkdir -p "$out/$kind"
	find "$game"/pc/data/maps/vc_* -iname '*.img' -print0 | while IFS= read -r -d '' archive; do
		"$out/tools/iv_archive" "$out/key.bin" "$archive" "$out/$kind" ".$kind"
	done
	# models are asked for by their names in lower case
	find "$out/$kind" -name "*[A-Z]*" | while IFS= read -r file; do mv -n "$file" "$(dirname "$file")/$(basename "$file" | tr A-Z a-z)"; done
	echo "$kind: $(find "$out/$kind" -type f | wc -l) files"
done
