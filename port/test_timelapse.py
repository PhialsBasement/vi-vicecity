"""stdlib/timelapse.scr, and Rub Out, which the original plays from 19:30 on: the hours run by before it, and only if they have to. The clock and the player are made up.

usage: STORY_BIN=vicecity.bin STORY_ASM=vicecity.sasm STORY_LISTING=story.sasm python3 test_timelapse.py      (README.md says how to make them)"""
from pretend import *

RUNS, READY, ENDS, OVER = 1, 2, 3, 4                   # what tick_timelapse says
MORNING, NEEDED = 8 * 3600 + 15 * 60, 19 * 3600 + 30 * 60          # seconds of the day
EVENING = NEEDED - 10 * 60                             # ten minutes before: near enough
AT_NIGHT = 23 * 3600                                   # later than it is needed: the lapse goes over midnight
A_DAY, FRAME = 24 * 3600, 33                           # seconds; milliseconds
LONGEST_JUMP = 1200                                    # seconds of the clock in one frame, for a smooth sky
ADD_TIME, SET_TIME = 0x03ccd6d0, 0x03cd69a0
RUB_OUT = 172.483, 15240.766, 4.296
clock, jumps = [MORNING], []
natives_of_pretend = m.natives


def natives(at, args, count):
    if at == ADD_TIME: jumps.append(args[0] * 3600 + args[1] * 60 + args[2]); clock[0] = (clock[0] + jumps[-1]) % A_DAY; return []
    if at == SET_TIME: clock[0] = args[0] * 3600 + args[1] * 60; return []
    name = NAME_OF.get(at)
    if name == 'GET_CLOCK_HOURS': return [clock[0] // 3600]
    if name == 'GET_CLOCK_MINUTES': return [clock[0] // 60 % 60]
    return natives_of_pretend(at, args, count)


m.natives = natives


def lapse(begin, skip_after=None):
    """What it says, frame by frame, and the clock as it is ready"""
    clock[0] = begin; jumps.clear(); m.done.clear(); m.button = 0
    made = call('begin_timelapse', *map(bits, RUB_OUT), bits(0.0), bits(15400.0), 19, 30)[0]
    says, at_ready = [], None
    while not says or says[-1] != OVER:
        m.now += FRAME
        m.button = CONFIRM if skip_after and len(says) > skip_after else 0
        says.append(call('tick_timelapse', made)[0])
        if says[-1] == READY: at_ready = clock[0]
        if len(says) > 1000: break
    return says, at_ready


for name, begin in (('from the morning', MORNING), ('over midnight', AT_NIGHT)):
    says, at_ready = lapse(begin)
    expect('%s: it runs, is ready once, and ends' % name, [s for i, s in enumerate(says) if i == 0 or says[i - 1] != s] + [says.count(READY)], [RUNS, READY, ENDS, OVER, 1])
    expect('the clock is right then', at_ready, NEEDED)
    expect('it ran there by itself, always forward and without a jump', (abs(sum(jumps) - (NEEDED - begin) % A_DAY) < 600, min(jumps) > 0, max(jumps) < LONGEST_JUMP), (True, True, True))
    expect('the screen goes black twice, and is bright at the end', [n for n, _ in m.done if n in (GOES_BLACK, GOES_BRIGHT)], [GOES_BLACK, GOES_BRIGHT, GOES_BLACK, GOES_BRIGHT])
whole = len(says)
says, at_ready = lapse(MORNING, skip_after=60)
expect('skipped: it is shorter, and the clock is right all the same', (len(says) < whole, at_ready), (True, NEEDED))


def needs(now): clock[0] = now; return call('needs_timelapse', 19, 30)[0]


expect('ten minutes before or after it is not worth one', (needs(EVENING), needs(NEEDED + 600), needs(MORNING)), (0, 0, 1))
finish()
