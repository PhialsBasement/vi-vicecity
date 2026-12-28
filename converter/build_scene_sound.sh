#!/usr/bin/env bash
# Puts the scenes' sound, music and voices in one, into a wave archive of GTA VI. usage: build_scene_sound.sh AUDIO TEMPLATES OUT.rpf
# AUDIO: NAME.wav in stereo, from iv_audio.py. TEMPLATES: sound_template.rpf, any wave archive of the game, and sound_template.awc, a cutscene's sound
# with four channels: middle, left, right and low tones, by its streams' order (WAVES in scene_sounds.py). Ours has only left and right, so the other two are silent.
# Needs VICERPF, RPF9_EXE and ffmpeg. What is encoded is kept in the folder VC_CACHE, if there is one, by the sound itself.
set -euo pipefail
[ $# = 3 ] || { sed -n 2,5p "$0"; exit 2; }
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
archive=vicecity.scenes.rpf
streams=(000_1a02401e 001_00920d29 002_0b58e2ce 003_17cae96b)
sources=(silence left right silence)
kept=${VC_CACHE:-$work}/sounds
mkdir -p "$work/waves" "$work/game/pack/scenes" "$kept"

encode() {                                         # a sound, and the folder for its three channels
	local made; made=$(mktemp -d "$kept/unfinished.XXXX")
	local opus=(-c:a libopus -ar 48000 -frame_duration 20 -b:a 96k)
	ffmpeg -v error -i "$1" -af "pan=mono|c0=c0" "${opus[@]}" "$made/left.opus" </dev/null
	ffmpeg -v error -i "$1" -af "pan=mono|c0=c1" "${opus[@]}" "$made/right.opus" </dev/null
	ffmpeg -v error -i "$1" -af "pan=mono|c0=c0,volume=0" "${opus[@]}" "$made/silence.opus" </dev/null
	mv -T "$made" "$2" 2>/dev/null || rm -rf "$made"            # another scene may have the same sound
}

place() {
	local from=$1/${2^^}.wav own folder=$work/new/pack/scenes/$archive/$2.awc
	own=$kept/$(sha1sum < "$from" | cut -d' ' -f1)
	[ -d "$own" ] || encode "$from" "$own"
	mkdir -p "$folder"; cp "$3/sound_template.awc" "$work/waves/$2.awc"
	for i in "${!streams[@]}"; do cp "$own/${sources[$i]}.opus" "$folder/${streams[$i]}.opus"; done
}

scenes=$(cd "$(dirname "$0")" && python3 -c "import scene_things; print(*scene_things.SCENES)")
for scene in $scenes; do
	while [ "$(jobs -rp | wc -l)" -ge "$(nproc)" ]; do wait -n; done
	place "$1" "$scene" "$2" &
done
wait
for scene in $scenes; do [ "$(ls "$work/new/pack/scenes/$archive/$scene.awc" | wc -l)" = 4 ] || { echo "no sound for $scene" >&2; exit 1; }; done
"$VICERPF" repack --exe "$RPF9_EXE" --only -o "$work/game/pack/scenes/$archive" "$2/sound_template.rpf" "$work/waves"
"$VICERPF" mod pack --exe "$RPF9_EXE" -o "$work/made" "$work/game" "$work/new" 2>&1 | tee "$work/log"
if grep -q "no such entry" "$work/log"; then echo "the sounds did not go into their files" >&2; exit 1; fi
made=$(find "$work/made" -name "$archive" -type f)
"$VICERPF" verify --deep --exe "$RPF9_EXE" "$made"
cp "$made" "$3"
