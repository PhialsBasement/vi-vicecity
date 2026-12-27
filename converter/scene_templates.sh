#!/usr/bin/env bash
# Takes the stock files that the scenes start from out of the game. usage: scene_templates.sh OUT
# Needs RPF9_GAME, RPF9_EXE, VICERPF and OpenVI's openvi and openvi/psolib in PYTHONPATH.
set -euo pipefail
[ $# = 1 ] || { sed -n 2,3p "$0"; exit 2; }
here=$(cd "$(dirname "$0")" && pwd); mkdir -p "$1"; cd "$1"
story=$RPF9_GAME/pack/story000/story000.rpf
# archive NAME.rpf FROM HASH: the archive with that name inside another
archive() {
	"$VICERPF" extract --exe "$RPF9_EXE" "$2" -p "*$3*" -o whole > /dev/null
	mv "$(find whole -name "$3.rpf" -type f)" "$1"; rm -r whole
}
file() { "$VICERPF" cat --exe "$RPF9_EXE" "$2" > "$1"; }
file scene_template.zas "$story/d3cf105dfcf862bf.rpf/152ffaab68832c49.zas"          # a cutscene with people, things, a car whose engine it starts, sound and subtitles
archive stock_scenes.rpf "$story" 6d45cc8be897b0e5                                  # two scene files, for how such an archive is
archive stock_clips.rpf "$story" e7b6906ceffdde8f                                   # and one of clips
file sound_template.awc "$story/3515d2a5f8cd5a18.rpf/e6775ba8b3edc90c"              # a cutscene's sound, with four channels
archive sound_template.rpf "$RPF9_GAME/audio.rpf" c638d9a1ed7c0299                  # tables of sounds
archive text_template.rpf "$story" 4c1f373f979f756c                                 # the American texts
file skeleton.zft "$RPF9_GAME/packs.rpf/7966580c5fe53cbd.rpf/358d8c4361a025e3.zft"  # a man
file kitped_definitions.zmt "$RPF9_GAME/packs.rpf/24d333737dd56bf5.zmt"
"$VICERPF" ls -r --exe "$RPF9_EXE" "$RPF9_GAME/packs.rpf" > packs.ls
"$VICERPF" ls -r --exe "$RPF9_EXE" "$RPF9_GAME/levels.rpf" > levels.ls
python3 -W ignore "$here/stock_people.py" skeleton.zft kitped_definitions.zmt packs.ls levels.ls .
