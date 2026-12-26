"""The city's traffic lights. In GTA VI any model is one whose definition has two extensions: its lights, each with a name, and the list
of its heads, which says which light is the red, the amber and the green one. The game switches them, with the junction that they stand at.

Each light brings its glowing glass with it, a little behind it. Ours are copies of the lights of the game's own.
"""
import collections
import struct

import map_lights
from rpf9_rename import joaat

HEADS_TYPE = 0xEE0AC1CD
TWO_HEADS = joaat('prop_am_trafficlight_09a')              # a stock model whose list of heads ours use: two, for cars
RED, AMBER, GREEN = (255, 3, 1), (255, 88, 1), (1, 255, 102)      # the colours by which the stock lights are found
NAMES = {RED: (0xDFF9CE93, 0xED8069A0), AMBER: (0x21922F0D, 0x735FD2AB), GREEN: (0xA8CAB6F2, 0xC424EDA6)}      # of the first head's and the second's, as in that list
BEHIND, IN_FRONT = 0.045, 0.01                            # metres: the glass behind its light, and before the model's own
STOCK_DIRECTION = (0.0, -1.0, 0.0)

Head = collections.namedtuple('Head', 'red amber green faces')      # places of its glasses in the model, in metres; faces: 1 or -1 along y
# By GTA IV's name of the model; measured on its glass (texture stekla_svetafora).
SIGNALS = {
    'vc2_svetafors1': (Head((-6.331, -0.364, 5.69), (-5.912, -0.364, 5.69), (-5.493, -0.364, 5.69), -1),
                       Head((-11.24, 0.345, 5.69), (-11.66, 0.345, 5.69), (-12.079, 0.345, 5.69), 1)),
    'vc2_svetafors2': (Head((-6.331, -0.364, 5.69), (-5.912, -0.364, 5.69), (-5.493, -0.364, 5.69), -1),
                       Head((-12.056, -0.352, 5.69), (-11.636, -0.352, 5.69), (-11.217, -0.352, 5.69), -1)),
}


def stock_lights(template, record_type):
    """{colour: bytes} of a light of each colour that faces as most do. template: of the game's traffic lights, by their lights"""
    found, size = {}, len(template.record)
    for block in template.writer().resource.blocks:
        if block['type'] != map_lights.LIGHT_TYPE:
            continue
        for at in range(block['pos'], block['pos'] + block['size'], size):
            light = record_type(template.content[at:at + size], template.offsets)
            colour, name = light.get(map_lights.COLOUR, '3B'), light.get(map_lights.LIGHT_NAME, 'I')[0]
            direction = light.get(map_lights.DIRECTION, '3f')
            if colour in NAMES and name == NAMES[colour][0] and all(abs(a - b) < 0.01 for a, b in zip(direction, STOCK_DIRECTION)):
                found.setdefault(colour, bytes(light.bytes))
    if set(found) != set(NAMES):
        raise ValueError('the stock file does not have a light of each colour')
    return found


def head_lights(heads, new_light):
    """The records of the lights of a model. new_light: gives the stock one of a colour"""
    records = []
    for number, head in enumerate(heads):
        for colour, (x, y, z) in ((RED, head.red), (AMBER, head.amber), (GREEN, head.green)):
            light = new_light(colour)
            light.put(map_lights.POSITION, '3f', x, y + head.faces * (IN_FRONT + BEHIND), z), light.put(map_lights.POSITION_AGAIN, '3f', 0.0, -head.faces * BEHIND, 0.0)
            light.put(map_lights.DIRECTION, '3f', 0.0, head.faces, 0.0), light.put(map_lights.SIDE, '3f', -head.faces, 0.0, 0.0)
            light.put(map_lights.LIGHT_NAME, 'I', NAMES[colour][number]), light.put(map_lights.NUMBER, 'I', len(records) + 1)
            records.append(bytes(light.bytes))
    return records


def list_of_heads(writer, extensions_at, model_type, name_at):
    """The reference to the stock extension with two heads. extensions_at, name_at: where a definition has its extensions and its name"""
    resource, content = writer.resource, writer.content

    def follow(reference):
        return resource.blocks[(reference & 0xFFFFF) - 1], (reference >> 20)
    for block in resource.blocks:
        size = resource.structs[model_type]['size'] if block['type'] == model_type else 0
        for at in range(block['pos'], block['pos'] + block['size'] if size else block['pos'], size or 1):
            if struct.unpack_from('<I', content, at + name_at)[0] != TWO_HEADS:
                continue
            reference, count = struct.unpack_from('<QH', content, at + extensions_at)
            pointers, offset = follow(reference)
            for extension in struct.unpack_from('<%dQ' % count, content, pointers['pos'] + offset):
                if follow(extension)[0]['type'] == HEADS_TYPE:
                    return extension
    raise ValueError('the stock file does not have the model with two heads')
