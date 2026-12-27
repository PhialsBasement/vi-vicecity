"""stdlib/shop.scr with Ammu-Nation's goods: the player walks into the marker, looks, buys and leaves. The buttons, the place and the purse are made up here.

usage: STORY_BIN=vicecity.bin STORY_ASM=vicecity.sasm STORY_LISTING=story.sasm python3 test_shop.py      (README.md says how to make them)"""
from pretend import *

MARKER, BUY = (369.4, 14251.3), CONFIRM
SHOP = call('make_ammunation')[0]
def frames(count, button=0):
    m.button = button
    for _ in range(count): m.now += 33; call('tick_shop', SHOP, PLAYER, DRESSER)
def press(button): frames(3, button); frames(2)                      # held for three frames, as a thumb does
def is_open(): return bool(call('is_shopping', SHOP)[0])
def given(): return [(a, b) for a, b in m.done if a in ('GIVE_WEAPON_TO_PED', 'SET_PED_AMMO_BY_TYPE')]
def label(name): return joaat('VC_SHOP_' + name)

m.wallet = 450
frames(5); expect('far away: closed', is_open(), False)
m.place = MARKER; frames(1, BUY); expect('in the marker: open', is_open(), True); expect('with the Colt first', told(), label('COLT'))
frames(5, BUY); expect('a button that was down already buys nothing', (m.wallet, given()), (450, []))
frames(2)
for name in ('MAC', 'SHOTGUN', 'RUGER', 'VEST', 'COLT'): frames(1, RIGHT); expect('to the right, in the same frame and as the only box: ' + name, (told(), len(m.boxes)), (label(name), 1)); frames(2)
press(LEFT); expect('to the left of the first is the last', told(), label('VEST'))
press(RIGHT); press(BUY); expect('the Colt costs $100', m.wallet, 350)
expect('one weapon and its rounds', [n for n, _ in given()], ['GIVE_WEAPON_TO_PED', 'SET_PED_AMMO_BY_TYPE'])
expect('and it is the Colt', joaat('WEAPONSPEC_PISTOL_MILITARY_DEFAULT') in [v & 0xFFFFFFFF for v in given()[0][1]] + [v >> 32 for v in given()[0][1]], True)
press(RIGHT); press(RIGHT); m.done = []; press(BUY)
expect('a shotgun for $500 with $350: told so, nothing given or taken', (label('POOR') in [a[1] & 0xFFFFFFFF for n, a in m.done if n == 'MAKE_MESSAGE'], given(), m.wallet), (True, [], 350))
frames(70); expect('after 2 s the shotgun is shown again', (told(), len(m.boxes)), (label('SHOTGUN'), 1))
press(RIGHT); press(RIGHT); press(BUY); expect('the vest costs $200, and he is dressed with it', (m.wallet, call('is_dressing', DRESSER)[0], dresser('has_vest')), (150, 1, 1))
press(LEAVE); expect('left, and no box stays behind', (is_open(), m.boxes), (False, [])); frames(5); expect('it stays closed in the marker', is_open(), False)
m.place = FAR_AWAY; frames(2); m.place = MARKER; frames(2); expect('and opens for who comes back', is_open(), True)
SPRINT, ARROW_RIGHT, BACK = joaat('input_sprint'), joaat('input_frontend_right'), joaat('input_frontend_cancel')
from_here, money = told(), m.wallet
press(SPRINT); expect('Shift does nothing', (told(), m.wallet), (from_here, money))
press(ARROW_RIGHT); expect('the arrow goes on as well', told(), label('MAC'))
press(BACK); expect('and the menu\'s back button leaves', is_open(), False)
finish()
