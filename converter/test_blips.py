"""Whether Vice City's icons in the map pack are the original's pictures. usage: test_blips.py PICTURES PACK_ICONS BLIPS.json

PICTURES: from iv_pictures; PACK_ICONS: PNGs that vicerpf made of the pack's archive
"""
import glob
import json
import os
import sys

from PIL import Image, ImageChops

from build_blips import DICTIONARY, PREFIX, SIDE
from rpf9_namehash import name_hash

MOST_DIFFERENCE = 2.0                       # of 255, on average over a picture: what the game's compression may cost


def mean(channel):
    return sum(value * count for value, count in enumerate(channel.histogram())) / (SIDE * SIDE)


def difference(original, made):
    """The largest of the four channels'; colours count only where the picture can be seen"""
    seen = made.getchannel('A')
    colours = [mean(ImageChops.multiply(ImageChops.difference(a, b), seen)) for a, b in zip(original.split()[:3], made.split()[:3])]
    return max(colours + [mean(ImageChops.difference(original.getchannel('A'), seen))])


def main(pictures, pack_icons, listed):
    originals = {PREFIX + os.path.splitext(os.path.basename(p))[0]: p for p in glob.glob(os.path.join(pictures, '*.dds'))}
    icons_only = os.path.join(pack_icons, '**', name_hash(DICTIONARY)[::-1].hex() + '.ztd', '*.png')      # the words are in another file, which test_words.py checks
    made = {os.path.splitext(os.path.basename(p))[0]: p for p in glob.glob(icons_only, recursive=True)}
    with open(listed) as f:
        names = json.load(f)['icons']
    if not originals:
        sys.exit('FAILED: no original pictures to compare with')
    if not sorted(originals) == sorted(made) == sorted(names):
        sys.exit('FAILED: %d originals, %d in the pack and %d in the list are not the same icons' % (len(originals), len(made), len(names)))
    for name, path in originals.items():
        original = Image.open(path).convert('RGBA').resize((SIDE, SIDE), Image.LANCZOS)
        found = difference(original, Image.open(made[name]).convert('RGBA'))
        if found > MOST_DIFFERENCE:
            sys.exit('FAILED: %s differs by %.1f of 255' % (name, found))
    print('%d icons are the original pictures' % len(originals))


if __name__ == '__main__':
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*sys.argv[1:])
