"""Where the player can save, read from the original's save.sco: the doors of the safe houses, which he walks into, and the beds in his businesses and in Diaz' mansion, which have a
button. business_sale.sco has the icons of the safe houses. game/homes.scr plays them.
"""
import os
from collections import namedtuple

from describe_mission import reader_of
from iv_code import STORE
from iv_flow import STATIC, number_at
from property_sales import SAVES, SCRIPT as SALES, calls, constant, only
from shared_numbers import tests

SCRIPT = "save.sco"
SAFE_HOUSE = 29                                   # GTA IV's sprite: the tape
X, Y, Z, HEADING = 1, 2, 3, 4                     # the script's own numbers for where he stands afterwards
ICON_NEAR = 10.0                                  # metres from an icon to the middle of its house's door

# register: the shared number of whom it belongs to; text: None for a door; icon: None for what has none on the map
SavePlace = namedtuple("SavePlace", "register low high text stands heading icon")


def own_numbers(reader, begin, end):
    """{number of the script's own: the plain value that it gets}"""
    ops = reader.list
    return {number_at(reader.script, ops[k - 2][0]): constant(reader, ops[k - 3][0]) for k in range(3, len(ops))
            if begin <= ops[k][0] < end and ops[k][1] == STORE and ops[k - 1][1] == STATIC}


def icons(reader):
    """[(x, y, z)] of the tapes"""
    everything = calls(reader, reader.function, len(reader.script.code))
    return [place[1][:3] for place, sprite in zip(everything, everything[1:]) if place[0] == "ADD_BLIP_FOR_COORD" and sprite[0] == "CHANGE_BLIP_SPRITE" and sprite[1][-1] == SAFE_HOUSE]


def icon_of(tapes, low, high):
    x, y = (low[0] + high[0]) / 2, (low[1] + high[1]) / 2
    near = [tape for tape in tapes if abs(tape[0] - x) < ICON_NEAR and abs(tape[1] - y) < ICON_NEAR]
    return only(near, "tape by the door at %.0f, %.0f" % (x, y))


def read(scripts, key, natives):
    """All but the hotel's bed, which belongs to nobody's number: game/hotel_room.scr has it"""
    reader = reader_of(os.path.join(scripts, SCRIPT), key, natives)
    tapes = icons(reader_of(os.path.join(scripts, SALES), key, natives))
    end = len(reader.script.code)
    everything = calls(reader, reader.function, end)
    areas = [(at, values[-7:-1]) for name, values, at in everything if name == "IS_CHAR_IN_AREA_3D"]      # from the end: this script has its compiler's notes before them
    found = []
    for (begin, corners), (after, _) in zip(areas, [*areas[1:], (end, None)]):
        registers = {register for register, _, _ in tests(reader, begin, after)}
        if not registers:
            continue
        stands = own_numbers(reader, begin, after)
        low, high = ([pick(pair) for pair in zip(corners[:3], corners[3:])] for pick in (min, max))
        is_bed = any(name == "PRINT_HELP" for name, _, at in everything if begin < at < after)
        found.append(SavePlace(only(sorted(registers), "owner of a place to save"), low, high, SAVES if is_bed else None, [stands[X], stands[Y], stands[Z]], stands[HEADING],
                               None if is_bed else icon_of(tapes, low, high)))
    return found
