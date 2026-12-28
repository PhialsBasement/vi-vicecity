"""GTA IV animation dictionaries (.wad, RSC5 version 1): every animation, with every track's value in every frame.

  dictionary +0x10 name hashes, +0x14 u16 count, +0x18 animations
  animation  +0x06 u16 flags, +0x08 u16 frames, +0x0A u16 frames per section, +0x0C f32 seconds, +0x14 sections, +0x18 u16 count,
             +0x1C name, +0x20 tracks, +0x24 u16 count. An animation of one section can have one frame more than it says
  track      u8 kind, u8 shape, u16 bone id
  section    +0x00 channel groups, one a track, +0x04 u16 count, +0x0C u32 frames. Section n starts at frame n * frames per section,
             and its last frame is the next one's first
  group      u32 its track, with SPLIT when each number has a channel of its own, +0x04 channels (up to 4), +0x14 u32 count
  channel    +0x05 u8 type; the first field and the lists' spare fields are memory addresses, or never written. The animations of play, not
             those of cutscenes, also have numbers of few bits: +0x08 u32 words, +0x0C u32 bits, +0x10 u32 count, +0x14 f32 step, +0x18 f32 least
usage: iv_animation.py FILE.wad     lists it
"""
import sys
from dataclasses import dataclass

import numpy as np

from iv_resource import ANIMATIONS, Resource

FRAMES_PER_SECOND = 30.0
SPLIT = 0x1000
VECTOR, QUATERNION, NUMBER = 0, 1, 2                                   # shapes
WIDTH = {VECTOR: 3, QUATERNION: 4, NUMBER: 1}
NUMBERS, VECTORS, QUATERNIONS, ONE_NUMBER, ONE_QUATERNION, ONE_VECTOR = 1, 2, 3, 4, 9, 13    # channel types
LISTS = {NUMBERS: (1, 1), VECTORS: (3, 4), QUATERNIONS: (4, 4)}        # floats used, floats stored
PACKED_NUMBERS, WORD_BITS = 6, 32
JOIN_ROUNDING = 0.002                                                  # of packed numbers, each section with a rounding of its own
CONSTANTS = {ONE_NUMBER: 1, ONE_QUATERNION: 4, ONE_VECTOR: 3}         # floats: one right at +0x08, more where that leads
TRANSLATION, ROTATION = "translation", "rotation"
CAMERA_POSITION, CAMERA_ROTATION, FIELD_OF_VIEW, LAST_BEFORE_CUT = "camera position", "camera rotation", "field of view", "last before cut"
BODY_PLACE, BODY_TURN = "body place", "body turn"                      # of the root, by where the game has the person; only play's animations have them
DEPTH_OF_FIELD, LIGHT_COLOUR, LIGHT_TARGET = "depth of field", "light colour", "light target"
# The unnamed ones are constant in every scene, so nothing shows what they mean.
KINDS = {0x00: TRANSLATION, 0x01: ROTATION, 0x07: CAMERA_POSITION, 0x08: CAMERA_ROTATION, 0x88: FIELD_OF_VIEW, 0x89: DEPTH_OF_FIELD,
         0x8A: "camera 0x8a", 0x8B: LIGHT_COLOUR, 0x8C: "light 0x8c", 0x8D: "light 0x8d", 0x8E: "light 0x8e", 0x8F: LIGHT_TARGET,
         0x90: LAST_BEFORE_CUT, 0x05: BODY_PLACE, 0x06: BODY_TURN}
LEFT_OUT = (0x80, 0x82, 0x83, 0x86)                                    # marks for sounds and three that move no bone; only play's animations have them


@dataclass
class Track:
    kind: str
    bone: int              # id
    values: np.ndarray     # (frames, 3, 4 or 1); quaternions are x, y, z, w


@dataclass
class Animation:
    name: str
    frames: int
    seconds: float         # as the file says: (frames - 1) / 30, or frames / 30 when in more sections than one
    tracks: list

    def values(self, kind, bone=0):
        """a track's values, or None if the animation leaves it alone"""
        return next((t.values for t in self.tracks if (t.kind, t.bone) == (kind, bone)), None)


def read_packed(resource, at):
    bits, count, step, least = resource.read("2I2f", at + 0x0C)
    if not 0 < bits <= WORD_BITS:
        raise ValueError("%s: numbers of %d bits at 0x%x" % (resource.path, bits, at))
    words = np.array(resource.read("%dI" % -(-bits * count // WORD_BITS), resource.place(at + 8)), "<u4")
    each = np.unpackbits(words.view(np.uint8), bitorder="little")[:bits * count].reshape(count, bits)
    return (each @ (1 << np.arange(bits, dtype=np.int64)) * step + least)[:, None]


def read_channel(resource, at):
    """its values, one row a frame, or a single row if they never change"""
    kind = resource.read("B", at + 5)[0]
    if kind in CONSTANTS:
        width = CONSTANTS[kind]
        return np.array([resource.read("%df" % width, at + 8 if width == 1 else resource.place(at + 8))])
    if kind == PACKED_NUMBERS:
        return read_packed(resource, at)
    if kind not in LISTS:
        raise ValueError("%s: channel type %d at 0x%x is not known" % (resource.path, kind, at))
    used, stored = LISTS[kind]
    count = resource.u16(at + 0x0C)
    return np.array(resource.read("%df" % (count * stored), resource.place(at + 8))).reshape(count, stored)[:, :used]


def stretch(resource, rows, frames):
    if len(rows) not in (1, frames):
        raise ValueError("%s: %d frames where %d belong" % (resource.path, len(rows), frames))
    return np.broadcast_to(rows, (frames, rows.shape[1]))


def read_group(resource, at, track, shape):
    count = resource.u32(at + 0x14)
    expected = WIDTH[shape] if resource.u32(at) & SPLIT else 1
    if resource.u32(at) & ~SPLIT != track or count != expected:
        raise ValueError("%s: the channels at 0x%x are not track 0x%x's" % (resource.path, at, track))
    channels = [read_channel(resource, resource.place(at + 4 + 4 * i)) for i in range(count)]
    values = np.hstack([stretch(resource, c, max(map(len, channels))) for c in channels])
    if values.shape[1] != WIDTH[shape] or not np.isfinite(values).all():
        raise ValueError("%s: track 0x%x has unusable values" % (resource.path, track))
    return values


def join(resource, sections, step):
    """the sections one after another; the frame two of them share must be the same in both, but for its rounding, or its negative (see `pose`)"""
    for before, after in zip(sections, sections[1:]):
        if len(before) != step + 1 or min(np.abs(before[-1] - after[0]).max(), np.abs(before[-1] + after[0]).max()) > JOIN_ROUNDING:
            raise ValueError("%s: two sections do not join" % resource.path)
    return np.vstack([s[:-1] for s in sections[:-1]] + [sections[-1]])


def is_read(code):
    return code & 0xFF not in LEFT_OUT


def read_tracks(resource, at, codes):
    """(frames, each track's values; none for those left out)"""
    stated, step = resource.read("2H", at + 8)
    places = resource.places(at + 0x14, resource.u16(at + 0x18))
    if any(resource.u16(s + 4) != len(codes) for s in places):
        raise ValueError("%s: a section without all tracks" % resource.path)
    sections = [[read_group(resource, group, code, code >> 8 & 0xFF) for group, code in zip(resource.places(s, len(codes)), codes) if is_read(code)]
                for s in places]
    if len(sections) == 1:
        longest = max(len(rows) for rows in sections[0])
        frames = max(stated, longest) if longest in (1, stated, stated + 1) else longest      # a thing may move for a shorter while than its animation says
        if frames > stated + 1:
            raise ValueError("%s: %d frames, not %d" % (resource.path, frames, stated))
        return frames, [stretch(resource, rows, frames) for rows in sections[0]]
    counts = [resource.u32(s + 0x0C) for s in places]
    whole = [[stretch(resource, rows, count) for rows in section] for section, count in zip(sections, counts)]
    return stated, [join(resource, track, step) for track in zip(*whole)]


def read_animation(resource, at):
    codes = [resource.u32(t) for t in resource.places(at + 0x20, resource.u16(at + 0x24))]
    unknown = [hex(c) for c in codes if is_read(c) and (c & 0xFF not in KINDS or c >> 8 & 0xFF not in WIDTH)]
    if unknown:
        raise ValueError("%s: unknown tracks: %s" % (resource.path, " ".join(unknown)))
    frames, values = read_tracks(resource, at, codes)
    if any(len(v) != frames for v in values):
        raise ValueError("%s: a track without all frames" % resource.path)
    name = resource.text(at + 0x1C).removeprefix("pack:/").removesuffix(".anim")
    tracks = [Track(KINDS[c & 0xFF], c >> 16, v) for c, v in zip(filter(is_read, codes), values)]
    return Animation(name, frames, resource.read("f", at + 0x0C)[0], tracks)


def read(path):
    """name -> Animation"""
    resource = Resource(path, ANIMATIONS)
    animations = [read_animation(resource, at) for at in resource.places(0x18, resource.u16(0x14))]
    return {a.name: a for a in animations}


def held(values, frames):
    """so many frames of a track, with its last one held"""
    return values[np.minimum(np.arange(frames), len(values) - 1)]


def join_parts(parts, starts):
    """One animation for each name out of those of a scene in several files, each from its frame of `starts` on. Who is not in a part keeps still where he is first or was last."""
    joined = {}
    for name in dict.fromkeys(name for part in parts for name in part):
        own = [part.get(name) for part in parts]
        there = [animation for animation in own if animation]
        tracks = []
        for kind, bone in dict.fromkeys((t.kind, t.bone) for animation in there for t in animation.tracks):
            pieces, last = [], next(v for v in (a.values(kind, bone) for a in there) if v is not None)[:1]
            for k, animation in enumerate(own):
                values = animation.values(kind, bone) if animation else None
                values = last if values is None else values
                length = starts[k + 1] - starts[k] if k + 1 < len(starts) else len(values)
                pieces.append(held(values, length))
                last = pieces[-1][-1:]
            tracks.append(Track(kind, bone, np.vstack(pieces)))
        frames = max(len(t.values) for t in tracks)
        joined[name] = Animation(name, frames, frames / 30, [Track(t.kind, t.bone, held(t.values, frames)) for t in tracks])
    return joined


def main():
    for a in read(sys.argv[1]).values():
        print("%-16s %5d frames %8.3f s %3d tracks" % (a.name, a.frames, a.seconds, len(a.tracks)))


if __name__ == "__main__":
    main()
