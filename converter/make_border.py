"""Writes a texture dictionary of GTA IV with one pink texture, for the border of what floats (iv_floating.c), out of one that has a single DXT texture.

usage: make_border.py ONE_TEXTURE.wtd NAME_IN_IT OUT.wtd"""
import struct
import sys
import zlib

HEAD, NAME = 12, b"vc_pinkk"                      # IV_BORDER_TEXTURE
PINK = 31 << 11 | 24 << 5 | 25                    # of the original's markers, 5, 6 and 5 bits a colour


def main(source, name, out):
    with open(source, "rb") as f:
        data = f.read()
    raw = bytearray(zlib.decompress(data[HEAD:]))
    old = name.encode("ascii")
    if len(old) != len(NAME) or raw.count(old) != 1:
        raise SystemExit("the texture's name has to be there once, with %d letters" % len(NAME))
    raw = raw.replace(old, NAME)
    flags = struct.unpack_from("<I", data, 8)[0]
    system = (flags & 0x7FF) << ((flags >> 11 & 0xF) + 8)
    is_dxt1 = b"DXT1" in raw[:system]
    colours = struct.pack("<2HI", PINK, PINK, 0)
    block = colours if is_dxt1 else b"\xff" * 2 + b"\0" * 6 + colours
    pixels = len(raw) - system
    raw[system:] = block * (pixels // len(block))
    with open(out, "wb") as f:
        f.write(data[:HEAD] + zlib.compress(bytes(raw), 9))


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
