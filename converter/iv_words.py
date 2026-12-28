"""Words as GTA IV draws them on the screen, as pictures: the screen at the end of a mission. GTA VI's scripts can draw a picture, but no text in a font of ours.

usage: iv_words.py FONTS.dat FONT1.dds OUT [PICTURES]      PICTURES: a folder with the .dds of the dictionaries that described missions use (described.py); FONT1: from iv_pictures and the original's pc/textures/fonts.wtd; writes OUT/blips/vc_screen.ztd; needs VICERPF and RPF9_EXE

By GTAIV.exe 1.0.7.0. Lengths are parts of the screen, units are of 512 in its width and in its height, but for a letter's height:
  0x7f92f0  a letter's width is 32 units less its value in [PROP], a space has [WHITESPACE]
  0x7e72f0  the way to the next letter: (width + edge) * scale
  0x7f76b0  the picture has 16 letters a row, 40 of 512 high; a letter's box is as wide as that way, and 0.06558 * scale high
  0x7fde20  first its edge: 8 copies, two at each corner, with 0.8 of the colour's strength, which from 1280 by 720 on are 0.8 of the edge away; across, 0.75 of that, and
            0.75 again on a wide screen. Then the letters. SET_TEXT_EDGE and SET_TEXT_DROPSHADOW share one colour, the last one's; with an edge there is no shadow (0xbb02a0)
"""
import os
import re
import sys

import numpy as np
from PIL import Image

import build_blips
import described

SCREEN = (3840, 2160)                             # pixels that the pictures are made for
WORDS_SIZE, LETTER_SIZE = (2048, 128), (128, 128)        # of pictures
HEADLINE_SIZE = (3840, 128)                       # as wide as the screen: the longest name of a property takes 70% of it (stdlib/business.scr)
MARGIN = 10                                       # pixels over the letters, and left of a letter alone. stdlib/passed.scr draws them by these
UNITS, ROW_UNITS, COLUMNS = 512, 40, 16
CELL_TOP, CELL_BOTTOM, CELL_UP = 4 / UNITS, 39.5 / UNITS - 0.001 + 0.0048, 0.045
LETTER_HEIGHT = 0.06558
WIDE = 0.75                                       # 4:3 over 16:9
SCALE = (0.5, 0.7)                                # SET_TEXT_SCALE, and so on, as each mission has them
COLOUR, EDGE, EDGE_COLOUR = (255, 159, 255, 255), 1, (0, 0, 0, 200)
EDGE_STRENGTH, EDGE_FAR = 0.8, 0.8
DICTIONARY = "vc_screen"
WORDS = {"vc_mission_passed": "MISSION PASSED"}                 # MISSION_PASSED in american.gxt
MONEY = {**{str(digit): str(digit) for digit in range(10)}, "$": "dollar"}      # CASH there is $ and a number: each letter is a picture, vc_letter_, and its edge is one, vc_edge_


NAME_SIZE, TILE = (512, 64), 64                   # of the pictures with the names of counters, by stdlib/iv/hud.scr; a side is so many times 64 pixels
PLAIN = "vc_plain"                                # white, for boxes


class Font:
    def __init__(self, metrics, picture):
        with open(metrics, encoding="latin-1") as f:
            first = f.read().split("[FONT_ID]")[1]
        lines = lambda name: [line for line in re.search(r"\[%s\](.*?)(?=\n\[|\Z)" % name, first, re.S).group(1).splitlines() if line.strip() and not line.startswith("#")]
        numbers = lambda name: [int(n) for line in lines(name) for n in line.split()]
        self.codes, self.blanks, self.space = numbers("MAP"), numbers("PROP"), numbers("WHITESPACE")[0]
        self.strength = np.asarray(Image.open(picture).convert("RGBA"))[:, :, 3].astype(float)

    def width(self, letter):
        return self.space if letter == " " else 32 - self.blanks[self.codes.index(ord(letter))]

    def corner(self, letter):
        """Where the letter's cell begins, as parts of the picture"""
        at = self.codes.index(ord(letter))
        return at % COLUMNS / COLUMNS, (at // COLUMNS - CELL_UP) * ROW_UNITS / UNITS

    def sample(self, u, v):
        """The strength between the picture's pixels"""
        height, width = self.strength.shape
        x, y = np.clip(u * width - 0.5, 0, width - 1.001), np.clip(v * height - 0.5, 0, height - 1.001)
        i, j = x.astype(int), y.astype(int)
        across, down, at = x - i, y - j, self.strength
        return (at[j, i] * (1 - across) + at[j, i + 1] * across) * (1 - down) + (at[j + 1, i] * (1 - across) + at[j + 1, i + 1] * across) * down


def step_of(font, letter, scale=SCALE):
    return (font.width(letter) + EDGE) / UNITS * scale[0]


def middle(font, words, size):
    """Where words in the middle of a picture begin, in pixels"""
    return size[0] / 2 - sum(step_of(font, letter) for letter in words) / 2 * SCREEN[0]


def letters(font, words, size, begin, moved, scale=SCALE, margin=MARGIN):
    """How strongly the words cover each pixel of a picture, 0 to 1"""
    covered = np.zeros(size[::-1])
    left, top = begin / SCREEN[0] + moved[0], margin / SCREEN[1] + moved[1]
    x, y = np.meshgrid((np.arange(size[0]) + 0.5) / SCREEN[0], (np.arange(size[1]) + 0.5) / SCREEN[1])
    for letter in words:
        step = step_of(font, letter, scale)
        across, down = (x - left) / step, (y - top) / (LETTER_HEIGHT * scale[1])
        inside = (across >= 0) & (across < 1) & (down >= 0) & (down < 1)
        left += step
        if letter == " ":
            continue
        u, v = font.corner(letter)
        covered[inside] = np.maximum(covered[inside], font.sample(u + across[inside] * font.width(letter) / UNITS, v + CELL_TOP + down[inside] * (CELL_BOTTOM - CELL_TOP)) / 255)
    return covered


def draw(font, words, size, begin, with_edge=True, with_letters=True, paint_of=COLOUR):
    colour, strength = np.zeros((*size[::-1], 3)), np.zeros(size[::-1])

    def lay_over(covered, paint):
        nonlocal colour, strength
        covered = covered * paint[3] / 255
        whole = covered + strength * (1 - covered)
        with np.errstate(invalid="ignore"):
            colour = np.where(whole[:, :, None] > 0, (np.array(paint[:3]) * covered[:, :, None] + colour * (strength * (1 - covered))[:, :, None]) / whole[:, :, None], 0)
        strength = whole

    far = EDGE / UNITS * EDGE_FAR
    for _ in range(2 if with_edge else 0):
        for right, down in ((1, -1), (-1, -1), (1, 1), (-1, 1)):
            lay_over(letters(font, words, size, begin, (right * far * WIDE * WIDE, down * far)), (*EDGE_COLOUR[:3], int(EDGE_COLOUR[3] * EDGE_STRENGTH)))
    if with_letters:
        lay_over(letters(font, words, size, begin, (0.0, 0.0)), paint_of)
    if not with_edge:
        colour[:] = paint_of[:3]                    # where nothing can be seen as well: no dark seam comes from between the pixels
    return Image.fromarray(np.dstack([colour, strength * 255]).round().astype(np.uint8), "RGBA")


def pictures(font):
    found = {name: draw(font, words, WORDS_SIZE, middle(font, words, WORDS_SIZE)) for name, words in WORDS.items()}
    for letter, name in MONEY.items():
        found["vc_edge_" + name] = draw(font, letter, LETTER_SIZE, MARGIN, with_letters=False)
        found["vc_letter_" + name] = draw(font, letter, LETTER_SIZE, MARGIN, with_edge=False)
    return found


def name_picture(font, words, scale):
    """White, to be painted in the text's colour; it begins at the picture's upper left corner"""
    strength = letters(font, words, NAME_SIZE, 0, (0.0, 0.0), scale, 0)
    return Image.fromarray(np.dstack([np.full((*strength.shape, 3), 255.0), strength * 255]).round().astype(np.uint8), "RGBA")


def of_missions(font, folder):
    """What the described missions show"""
    found = {}
    for name, about in described.pictures().items():
        if "headline" in about:                   # in the middle of the screen, as MISSION PASSED is
            words = about["headline"]
            begin = middle(font, words, HEADLINE_SIZE)
            if begin < MARGIN:
                raise SystemExit("too long for the screen: " + words)
            found[name] = draw(font, words, HEADLINE_SIZE, begin, paint_of=tuple(about["colour"]))
            continue
        if "words" in about:
            found[name] = name_picture(font, about["words"], about["scale"])
            continue
        image = Image.open(os.path.join(folder, about["file"], name.removeprefix("vc_") + ".dds")).convert("RGBA")
        found[name] = image.resize([max(TILE, round(side / TILE) * TILE) for side in image.size], Image.LANCZOS)
    return found


def main(metrics, picture, out, folder=None):
    font = Font(metrics, picture)
    found = {**pictures(font), PLAIN: Image.new("RGBA", (TILE, TILE), (255, 255, 255, 255))}
    if folder:
        found.update(of_missions(font, folder))
    build_blips.write(found, out, DICTIONARY)
    print("%d pictures of words and letters" % len(found))


if __name__ == "__main__":
    if len(sys.argv) not in (4, 5):
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
