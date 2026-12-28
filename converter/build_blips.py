"""Vice City's icons on the map as a texture dictionary of GTA VI (.ztd), made like the game's own `blips`.

usage: build_blips.py ICONS OUT PACK      ICONS: a folder of pictures, NAME.png or .dds, as the original's blips.wtd has them; writes OUT/blips/vc_blips.ztd,
       and OUT/blips.json for the loader mod; needs VICERPF and RPF9_EXE; the file goes into an
       archive by build_map_pack.py

  file   0x40 head: +0x08 where the block with the count of pages is; +0x20 hashes of the names (joaat, sorted) and +0x30 pointers to the textures, each with its count twice
  texture, 0x70: +0x08 size / 16, +0x0C 16, +0x0E 8, +0x18 pixels, +0x28 room for the view, in itself, +0x30 name, behind 8 zeros, +0x38 width, height, 1, 0, 1, format, +0x40 tiling and levels
  Pointers are 0x50000000 + offset; pixels are 0x60000000 + offset, after all the rest.
"""
import glob
import hashlib
import json
import os
import struct
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

from PIL import Image

import build_map_pack as pack
from rpf9_namehash import name_hash
from rpf9_rename import joaat

HEAD, TEXTURE, PAGE_MAP, NAME_HEAD = 0x40, 0x70, 0x30, 8                   # bytes
VIEW_AT = 0x50                                                             # of a texture
DATA_BASE, PIXEL_BASE = 0x50000000, 0x60000000
SIDE, BC7 = 64, 0x62                                                       # pixels; the format of nearly all of the game's icons
UNIT, UNIT_FLAGS = 16, 8                                                   # BC7 takes a byte a pixel
KIND = 0x980
TILING = bytes.fromhex('0500010000000100' '0000000002000000')              # +0x40, the same for all of the game's icons
VIEW_KIND = 0xFFFFFFFFFFFF0241                                             # +0x60
DICTIONARY, PREFIX = 'vc_blips', 'vc_'                                                             # so that none has the name of an icon of the game's


def pieces(size):
    """In how many the game loads a part: its whole pages, and the rest"""
    return (size >= pack.pack.PAGE) + (size % pack.pack.PAGE != 0)


def align(value, step):
    return (value + step - 1) // step * step


def texture(at, pixels_at, name_at, width=SIDE, height=SIDE):
    head = struct.pack('<Q IHH QQ QQQ', 0, width * height // UNIT, UNIT, UNIT_FLAGS, KIND, PIXEL_BASE + pixels_at, 0, DATA_BASE + at + VIEW_AT, DATA_BASE + name_at)
    shape = struct.pack('<4H', width, height, 1, BC7 << 8 | 1)
    made = head + shape + TILING + bytes(16) + struct.pack('<QQ', VIEW_KIND, 0)
    assert len(made) == TEXTURE
    return made


def encoded(image, folder):
    """The same out of the folder VC_CACHE, if this picture was made before"""
    if 'VC_CACHE' not in os.environ:
        return encode(image, folder)
    kept = os.path.join(os.environ['VC_CACHE'], 'pictures')
    os.makedirs(kept, exist_ok=True)
    path = os.path.join(kept, hashlib.sha1(b'%d %d ' % image.size + image.tobytes()).hexdigest())
    if not os.path.exists(path):
        stored = encode(image, folder)
        fd, unfinished = tempfile.mkstemp(dir=kept)
        with os.fdopen(fd, 'wb') as f:
            f.write(stored)
        os.replace(unfinished, path)
    with open(path, 'rb') as f:
        return f.read()


def encode(image, work):
    """A picture's bytes as the game stores them"""
    folder = tempfile.mkdtemp(dir=work)
    png, header, out = (os.path.join(folder, n) for n in ('icon.png', 'header', 'stored'))
    image.save(png)
    with open(header, 'wb') as f:
        f.write(texture(0, 0, 0, *image.size))
    subprocess.run([os.environ['VICERPF'], 'texture', 'encode', '--exe', os.environ['RPF9_EXE'], '--header', header, '-o', out, png], check=True, capture_output=True)
    with open(out, 'rb') as f:
        stored = f.read()
    if len(stored) != image.width * image.height:
        raise ValueError('a picture of %d by %d takes %d bytes' % (*image.size, len(stored)))
    return stored


def icon(path):
    return Image.open(path).convert('RGBA').resize((SIDE, SIDE), Image.LANCZOS)


def dictionary(images):
    """The file's two parts, of {name: picture}. A side is a multiple of 64 pixels: a tile of 4 KiB"""
    names = sorted(images, key=joaat)
    with tempfile.TemporaryDirectory() as work, ThreadPoolExecutor(os.cpu_count()) as pool:
        stored = dict(zip(names, pool.map(lambda name: encoded(images[name], work), names)))
    count = len(names)
    textures = HEAD
    pointers = textures + count * TEXTURE
    hashes = pointers + 8 * count
    page_map = align(hashes + 4 * count, 16)
    text = page_map + PAGE_MAP
    head = struct.pack('<8Q', 0, DATA_BASE + page_map, 0, 1, DATA_BASE + hashes, count << 16 | count, DATA_BASE + pointers, count << 16 | count)
    objects, words, pixels, places = b'', b'', b'', {}
    for name in sorted(names, key=lambda n: -len(stored[n])):              # the largest first: then none lies across two of the game's blocks of memory
        places[name] = len(pixels)
        pixels += stored[name]
    for i, name in enumerate(names):
        objects += texture(textures + i * TEXTURE, places[name], text + len(words), *images[name].size)
        named = bytes(NAME_HEAD) + name.encode('ascii') + b'\0'
        words += named.ljust(align(len(named), NAME_HEAD), b'\0')
    data = head + objects + b''.join(struct.pack('<Q', DATA_BASE + textures + i * TEXTURE) for i in range(count)) + b''.join(struct.pack('<I', joaat(n)) for n in names)
    size = align(page_map + PAGE_MAP + len(words), 16)
    data = data.ljust(page_map, b'\0') + struct.pack('<QBB', 0, pieces(size), pieces(len(pixels))).ljust(PAGE_MAP, b'\0') + words
    return data.ljust(size, b'\0'), pixels


def write(images, out, name):
    data, pixels = dictionary(images)
    os.makedirs(os.path.join(out, 'blips'), exist_ok=True)
    with open(os.path.join(out, 'blips', name + '.ztd'), 'wb') as f:
        f.write(pack.sized(data + pixels, len(data)))


def main(folder, out, pack_name):
    pictures = sorted(glob.glob(os.path.join(folder, '*.png')) + glob.glob(os.path.join(folder, '*.dds')))
    if not pictures:
        sys.exit('no pictures in ' + folder)
    icons = {PREFIX + os.path.splitext(os.path.basename(p))[0]: icon(p) for p in pictures}
    write(icons, out, DICTIONARY)
    with open(os.path.join(out, 'blips.json'), 'w') as f:
        json.dump({'pack': pack_name, 'dictionary': name_hash(DICTIONARY)[::-1].hex(), 'icons': list(icons)}, f, indent=1)
    print('%d icons' % len(icons))


if __name__ == '__main__':
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*sys.argv[1:])
