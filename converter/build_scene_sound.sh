#!/usr/bin/env bash
# Puts the scenes' sound, music and voices in one, into a wave archive of GTA VI. usage: build_scene_sound.sh AUDIO TEMPLATES OUT.rpf
# AUDIO: NAME.wav in stereo, from iv_audio.py. TEMPLATES: sound_template.rpf, any wave archive of the game, and sound_template.awc, a cutscene's sound
# with four channels: middle, left, right and low tones, by its streams' order (WAVES in scene_sounds.py). Ours has only left and right, so the other two are silent.
# Needs VICERPF, RPF9_EXE and ffmpeg.
set -euo pipefail
[ $# = 3 ] || { sed -n 2,5p "$0"; exit 2; }
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
archive=vicecity.scenes.rpf
streams=(000_1a02401e 001_00920d29 002_0b58e2ce 003_17cae96b)
sources=(silence left right silence)
mkdir -p "$work/waves" "$work/game/pack/scenes"
opus=(-c:a libopus -ar 48000 -frame_duration 20 -b:a 96k)
for scene in $(cd "$(dirname "$0")" && python3 -c "import scene_things; print(*scene_things.SCENES)"); do
	cp "$2/sound_template.awc" "$work/waves/$scene.awc"
	folder=$work/new/pack/scenes/$archive/$scene.awc
	mkdir -p "$folder"
	from=$1/${scene^^}.wav
	ffmpeg -v error -i "$from" -af "pan=mono|c0=c0" "${opus[@]}" "$work/left.opus"
	ffmpeg -v error -i "$from" -af "pan=mono|c0=c1" "${opus[@]}" "$work/right.opus"
	ffmpeg -v error -i "$from" -af "pan=mono|c0=c0,volume=0" "${opus[@]}" "$work/silence.opus"
	for i in "${!streams[@]}"; do cp "$work/${sources[$i]}.opus" "$folder/${streams[$i]}.opus"; done
	rm "$work"/*.opus
done
"$VICERPF" repack --exe "$RPF9_EXE" --only -o "$work/game/pack/scenes/$archive" "$2/sound_template.rpf" "$work/waves"
"$VICERPF" mod pack --exe "$RPF9_EXE" -o "$work/made" "$work/game" "$work/new" 2>&1 | tee "$work/log"
if grep -q "no such entry" "$work/log"; then echo "the sounds did not go into their files" >&2; exit 1; fi
made=$(find "$work/made" -name "$archive" -type f)
"$VICERPF" verify --deep --exe "$RPF9_EXE" "$made"
cp "$made" "$3"
