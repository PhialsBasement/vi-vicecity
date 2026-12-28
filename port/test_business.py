"""stdlib/business.scr with the original's print works: its sign before and while it is for sale, too poor, bought, and what is shown then. The buttons, the place and the purse are made up.

usage: STORY_BIN=vicecity.bin STORY_ASM=vicecity.sasm STORY_LISTING=story.sasm python3 test_business.py      (README.md says how to make them)"""
from pretend import *

PRICE = 70000                                          # dollars, as the original asks for the print works
AT_THE_SIGN = (-625.976, 15450.943)                    # the middle of the square where the original sells it, in our world
SHOTS_LAST = 10000                                     # milliseconds: two shots of 5 s
FRAME = 33                                             # milliseconds
OFFER, TOO_SOON, NO_CASH, ON_MISSION, BED = (joaat(label) for label in ('prnt_l', 'prnt_no', 'ne_no_buy', 'ne_mission_no', 'nehelp1'))
PRINT_WORKS = call('sale_0')[0]
BUSINESS = m.slot(PRINT_WORKS + 16)                    # of a Sale: after its node


def frames(count, button=0, on_sale=1, may_buy=1):
    """Whether it was bought in one of them"""
    m.button = button
    bought = 0
    for _ in range(count):
        m.now += FRAME
        bought += call('tick_business', BUSINESS, PLAYER, on_sale, may_buy)[0]
    return bought


def press(**how): return frames(3, CONFIRM, **how) + frames(2, **how)      # held for three frames, as a thumb does
def is_buying(): return bool(call('is_buying', BUSINESS)[0])


m.wallet = PRICE - 1
frames(3); expect('far away nothing is said', m.boxes, [])
m.place = AT_THE_SIGN
frames(2, on_sale=0); expect('before it is on sale: come back later', (told(), len(m.boxes)), (TOO_SOON, 1))
expect('and it cannot be bought', (press(on_sale=0), m.wallet), (0, PRICE - 1))
frames(2); expect('on sale: its price and the button', (told(), len(m.boxes)), (OFFER, 1))
expect('a dollar short: not bought, and nothing is taken', (press(), told(), m.wallet), (0, NO_CASH, PRICE - 1))
frames(70); expect('after 2 s the offer is shown again', told(), OFFER)
m.wallet = PRICE + 500
expect('not while he is on a mission', (press(may_buy=0), told(), m.wallet), (0, ON_MISSION, PRICE + 500))
frames(70)
expect('with the money it is bought, once, for its price', (press(), m.wallet), (1, 500))
expect('the text goes and the screen turns black', (m.boxes, is_buying(), [n for n, _ in m.done if 'SCREEN_FADE' in n]), ([], True, [GOES_BLACK]))
frames(30); expect('then it is shown, bright', [n for n, _ in m.done if 'SCREEN_FADE' in n], [GOES_BLACK, GOES_BRIGHT])
frames(5000 // FRAME); expect('the second shot says what is there', told(), BED)
frames(SHOTS_LAST // FRAME); expect('after both he is free again', (is_buying(), [a[2] for n, a in m.done if n == 'FREEZE_ENTITY_POSITION'][-1]), (False, 0))
expect('and it is not sold to him again', (press(), m.wallet), (0, 500))
finish()
