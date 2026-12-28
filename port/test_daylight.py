"""The original's times of the day by the sun of GTA VI (stdlib/world.scr). Its sunrise and sunset are made up: a short day, as in winter, and a long one.

usage: STORY_BIN=vicecity.bin STORY_ASM=vicecity.sasm STORY_LISTING=story.sasm python3 test_daylight.py      (README.md says how to make them)"""
from pretend import *

SUNRISE, SUNSET = 0x03c0c8b0, 0x03c0c910
WINTER, SUMMER, LIKE_THE_ORIGINAL, UNKNOWN = (7.0, 17.5), (6.5, 20.5), (6.0, 20.0), (0.0, 0.0)          # hours
sun, clock = [WINTER], [0]
natives_of_pretend = m.natives


def natives(at, args, count):
    if at in (SUNRISE, SUNSET): return [bits(sun[0][at == SUNSET])]
    name = NAME_OF.get(at)
    if name == 'GET_CLOCK_HOURS': return [clock[0] // 60]
    if name == 'GET_CLOCK_MINUTES': return [clock[0] % 60]
    return natives_of_pretend(at, args, count)


m.natives = natives


def here(hour, minute, day):
    sun[0] = day
    minutes = call('time_here', hour, minute)[0]
    return minutes // 60, minutes % 60


def original(minutes): clock[0] = minutes; return call('original_time')[0]


expect('sunset is sunset, sunrise is sunrise', (here(20, 0, WINTER), here(6, 0, WINTER)), ((17, 30), (7, 0)))
expect('Four Iron begins at 18:55, an hour before sunset: earlier here in winter', here(18, 55, WINTER), (16, 41))      # 775 of 840 minutes of day: 581 of 630 after 7:00
expect('and a little later in summer', here(18, 55, SUMMER), (19, 25))
expect('late at night stays at night', here(4, 35, WINTER), (5, 5))                                                    # 515 of 600 minutes of night: 695 of 810 after 17:30
expect('with a sun like the original\'s nothing changes', [here(h, 10, LIKE_THE_ORIGINAL) for h in range(24)], [(h, 10) for h in range(24)])
expect('nor if the sun is not known', here(18, 55, UNKNOWN), (18, 55))
sun[0] = WINTER
back = [abs(call('time_here', *divmod(original(minutes), 60))[0] - minutes) for minutes in range(0, 1440, 7)]
expect('a mission that keeps the player\'s time and gives it back is a minute off at most', max(min(b, 1440 - b) for b in back) <= 1, True)
finish()
