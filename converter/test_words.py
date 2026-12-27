"""Whether the words in the map pack are as Vice City draws them, and whether stdlib/passed.scr puts them together right.

usage: test_words.py FONTS.dat FONT1.dds PACK_ICONS      PACK_ICONS: PNGs that vicerpf made of the pack's archive"""
import glob
import os
import re
import sys

import numpy as np
from PIL import Image

import iv_words
from rpf9_rename import joaat

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "stdlib", "passed.scr")
MOST_DIFFERENCE = 1.0                       # of 255, on average over a picture: what the game's compression may cost
REWARDS = ("$100", "$1000", "$25")
LETTER = re.compile(r"set_letter\(self, (\w+), (0x\w+), (0x\w+), (\d+)\);")


def seen(picture):
    """Colours count as much as the picture can be seen there"""
    values = np.asarray(picture.convert("RGBA")).astype(float)
    return np.dstack([values[:, :, :3] * values[:, :, 3:] / 255, values[:, :, 3]])


def put_together(font, reward, packed):
    """As draw_reward does it: all edges, then all letters"""
    whole = Image.new("RGBA", iv_words.WORDS_SIZE)
    for kind in ("vc_edge_", "vc_letter_"):
        at = iv_words.middle(font, reward, iv_words.WORDS_SIZE)
        for letter in reward:
            whole.alpha_composite(packed[kind + iv_words.MONEY[letter]], (round(at) - iv_words.MARGIN, 0))
            at += iv_words.step_of(font, letter) * iv_words.SCREEN[0]
    return whole


def main(metrics, font_picture, pack_icons):
    font = iv_words.Font(metrics, font_picture)
    packed = {os.path.splitext(os.path.basename(p))[0]: Image.open(p).convert("RGBA") for p in glob.glob(os.path.join(pack_icons, "**", "*.png"), recursive=True)}
    drawn = iv_words.pictures(font)
    for name, picture in drawn.items():
        if name not in packed:
            sys.exit("FAILED: the pack has no picture %s" % name)
        difference = np.abs(seen(packed[name]) - seen(picture)).mean() if packed[name].size == picture.size else 255
        if difference > MOST_DIFFERENCE:
            sys.exit("FAILED: %s differs by %.2f of 255" % (name, difference))
    print("%d pictures in the pack are as they were drawn" % len(drawn))
    for reward in REWARDS:
        original = iv_words.draw(font, reward, iv_words.WORDS_SIZE, iv_words.middle(font, reward, iv_words.WORDS_SIZE))
        box = original.getbbox()
        difference = np.abs(seen(put_together(font, reward, packed).crop(box)) - seen(original.crop(box))).mean()
        print("%s, letter by letter: %.2f of 255 from the original's way" % (reward, difference))
        if difference > 3 * MOST_DIFFERENCE:          # its letters are put on whole pixels here
            sys.exit("FAILED: the letters do not make %s" % reward)
    with open(SCRIPT) as f:
        listed = {("$" if number == "DOLLAR" else number): (int(edge, 16), int(letter, 16), int(width)) for number, edge, letter, width in LETTER.findall(f.read())}
    wanted = {letter: (joaat("vc_edge_" + name), joaat("vc_letter_" + name), font.width(letter)) for letter, name in iv_words.MONEY.items()}
    if listed != wanted:
        sys.exit("FAILED: the letters in stdlib/passed.scr are not these: %s" % sorted(set(wanted.items()) ^ set(listed.items())))
    print("stdlib/passed.scr names all %d letters, with their widths" % len(wanted))


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*sys.argv[1:])
