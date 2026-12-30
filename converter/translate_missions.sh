#!/usr/bin/env bash
# Translates all described missions into scripts of ours, ../missions/NAME.scr, which ../build.sh compiles. usage: translate_missions.sh DESCRIPTIONS KEY SOURCES
# DESCRIPTIONS: from describe_missions.sh. SOURCES: from unpack_missions.sh. Needs VC_SCENES and VC_SETS, from build_scenes.sh. The scripts have the original's in them: do not publish them.
set -euo pipefail
[ $# = 3 ] || { sed -n 2,3p "$0"; exit 2; }
key=$(realpath "$2") sources=$(realpath "$3") here=$(cd "$(dirname "$0")" && pwd)
VC_DESCRIPTIONS=$(realpath "$1"); export VC_DESCRIPTIONS
cd "$here"; missions=$here/../missions; rm -f "$missions"/*.scr
logs=$(mktemp -d); trap 'rm -rf "$logs"' EXIT
wanted=()
for description in "$VC_DESCRIPTIONS"/*.toml; do
	! grep -q '^is_made = true' "$description" || continue                # made by hand
	name=$(sed -n 's/^name = "\(.*\)"$/\1/p' "$description" | head -1); wanted+=("$name")
	while [ "$(jobs -rp | wc -l)" -ge "$(nproc)" ]; do sleep 0.1; done
	python3 translate_mission.py "$description" "$sources/scripts" "$key" "$sources/natives.h" "$missions/$name.scr" > "$logs/$name" 2>&1 || rm -f "$missions/$name.scr" &
done
wait
failed=0
for name in "${wanted[@]}"; do [ -s "$missions/$name.scr" ] || { echo "$name could not be translated:"; tail -12 "$logs/$name"; failed=1; }; done
[ $failed = 0 ]
echo "${#wanted[@]} missions translated"
