"""The lights of the city's models. In GTA VI a light belongs to a model's definition: one of its extensions has a list of them.

Another extension, 0x7AF058F7, has lists with names, of which the game shows the one that a placement asks for (sub_14107FB00).
"""
import collections
import math
import os
import struct

from rpf9_rename import joaat

LIGHTS_TYPE, LIGHT_TYPE, POINTER_TYPE = 0x27922C43, 0xF54B227B, 0x7
LIGHTS_SIZE, LIST_AT = 80, 0x20                           # bytes of the extension, and where in it its list is
POSITION, POSITION_AGAIN, DIRECTION, SIDE, TURN = 0x30ECA388, 0x39A625E4, joaat('direction'), 0x8E6F0BA9, 0x26854738
COLOUR, INTENSITY, REACH, INNER, OUTER = 0x5BDC13E3, joaat('Intensity'), joaat('Falloff'), 0x455C3938, 0xF8D9E344
KIND, HOURS, FADE, FADE_AGAIN, NUMBER = 0x1CBBBE30, 0x8609D52C, 0x575E428D, 0x73E32C64, 0x66657D69
# Of a street lamp only: the glow in the air, the pattern that its glass throws, and the light's name (map_signals.py).
HAZE, PATTERN, LIGHT_NAME, FLAGS = 0x4BAA50C5, 0x93C52D2C, 0xCA4BA271, 0x67D26872
SPOT = 2
ALWAYS, NIGHT = 0xFFFFFF, 0xF8003F                        # a bit for each hour; night: 19:00 to 6:00
BRIGHTER = 15.0                                           # GTA VI's intensity for one of GTA IV's: by the street lamps, 525 and 35
WIDEST = 88.0                                             # degrees from the middle
FADE_OUTSIDE, FADE_INSIDE = 150, 40                       # metres from which a light is off
MOST_IN_FILE = 1400                                       # the game's own files have no block over 1 MiB, 1,560 lights with those of the stock file
LAMP_INTENSITY, LAMP_REACH = 525.0, 20.0                  # the light in the stock file that ours start as

Light = collections.namedtuple('Light', 'kind position direction colour intensity reach inner outer is_lamp')


def read_lights(paths):
    """{model: [Light]}; paths: of convert_lights' list, and of lamps.tsv, whose lights keep a street lamp's haze and shadows"""
    lights = collections.defaultdict(list)
    for path, is_lamp in paths:
        with open(path) as f:
            for line in f:
                model, kind, *values = line.split('\t')
                v = [float(x) for x in values]
                lights[model].append(Light(int(kind), v[:3], v[3:6], [int(c) for c in v[6:9]], *v[9:13], is_lamp))
    return lights


def turn_to(direction):
    """The rotation, x y z w, from up to a direction"""
    x, y, z = direction
    if z < -0.9999:
        return 1.0, 0.0, 0.0, 0.0
    w = math.sqrt((1 + z) / 2)
    return -y / (2 * w), x / (2 * w), 0.0, w


def side_of(direction):
    """A direction across another"""
    x, y, z = direction
    across = (-1.0, 0.0, 0.0) if abs(x) < 0.9 else (0.0, -1.0, 0.0)
    along = sum(a * b for a, b in zip(across, direction))
    side = [a - along * d for a, d in zip(across, (x, y, z))]
    length = math.hypot(*side)
    return [s / length for s in side]


def stock_lamp(streetlights, record_type):
    """The bytes of the street lamp's light that ours start as. streetlights: a Template of the stock file"""
    record = record_type(streetlights.record, streetlights.offsets)
    size = len(record.bytes)
    resource = streetlights.writer().resource
    for block in resource.blocks:
        for at in range(block['pos'], block['pos'] + block['size'] if block['type'] == LIGHT_TYPE else block['pos'], size):
            light = record_type(streetlights.content[at:at + size], streetlights.offsets)
            if light.get(INTENSITY, 'f')[0] == LAMP_INTENSITY and light.get(REACH, 'f')[0] == LAMP_REACH and light.get(KIND, 'B')[0] == SPOT:
                return bytes(light.bytes)
    raise ValueError('the street lamp is not in the stock file')


def light_record(record, light, number, hours):
    direction = [c / (math.hypot(*light.direction) or 1) for c in light.direction]
    if not any(direction):
        direction = [0.0, 0.0, -1.0]
    record.put(POSITION, '3f', *light.position), record.put(POSITION_AGAIN, '3f', *light.position)
    record.put(DIRECTION, '3f', *direction), record.put(SIDE, '3f', *side_of(direction)), record.put(TURN, '4f', *turn_to(direction))
    record.put(COLOUR, '3B', *light.colour), record.put(INTENSITY, 'f', light.intensity * BRIGHTER), record.put(REACH, 'f', light.reach)
    record.put(KIND, 'B', light.kind), record.put(NUMBER, 'I', number), record.put(HOURS, 'I', hours)
    if light.kind == SPOT:
        outer = min(light.outer, WIDEST)
        record.put(OUTER, 'f', outer), record.put(INNER, 'f', max(0.0, min(light.inner, outer - 1)))
    fade = FADE_INSIDE if hours == ALWAYS else FADE_OUTSIDE
    record.put(FADE, 'f', fade), record.put(FADE_AGAIN, 'B', fade)
    if not light.is_lamp:
        record.put(HAZE, 'f', 0), record.put(PATTERN, 'I', 0), record.put(LIGHT_NAME, 'I', 0), record.put(FLAGS, 'I', 0)
    return bytes(record.bytes)


def add_extension(writer, records):
    """Adds an extension with these lights to a file. Returns the reference to it"""
    extension = bytearray(LIGHTS_SIZE)
    struct.pack_into('<QHH', extension, LIST_AT, writer.add(writer.block_of(LIGHT_TYPE), b''.join(records)), len(records), len(records))
    return writer.add(writer.block_of(LIGHTS_TYPE), bytes(extension))


def add_lights(writer, new_light, lights, hours):
    """Adds the extension with a model's lights to a file. Returns the reference to its list of extensions, which has the one."""
    records = [light_record(new_light(), light, number, hours) for number, light in enumerate(lights, 1)]
    return writer.add_pointers(writer.block_of(POINTER_TYPE), [add_extension(writer, records)])
