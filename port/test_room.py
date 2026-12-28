"""Tommy's room: the wardrobe with the outfits that he has, and the bed that saves.

usage: STORY_BIN=vicecity.bin STORY_ASM=vicecity.sasm STORY_LISTING=story.sasm python3 test_room.py      (README.md says how to make them)"""
from pretend import *

THE_PARTY, FOUR_IRON = 0x5ec70003, 0x5ec7000d
AT_WARDROBE, AT_BED, IN_ROOM = (663.92, 14470.35), (661.254, 14468.192), (660.0, 14463.0)
CLASSIC, PARTY_SUIT, GOLF_CLOTHES = 0, 1, 3                                             # as Dresser.clothing
SAVER = m.allocate(16, ROOT)
STATICS = statics(c, '../vicecity.scr')
GRAPH = m.allocate(96, CLASS + CLASSES.index('StoryGraph')); m.write(STATICS['story_graph'], 8, GRAPH)
GRAPH_FIELDS = re.findall(r'^    \w+ (\w+);', re.search(r'class StoryGraph : object \{(.*?)\n\}', open('../game/graph.scr').read(), re.S)[1], re.M)
m.write(GRAPH + 8 + 8 * GRAPH_FIELDS.index('finished'), 8, SAVER)      # any list: which missions are in it is made up in pretend.py
ROOM = call('make_hotel_room')[0]
def frames(count, button=0):
    m.button = button
    for _ in range(count): m.now += 33; let_dress(); call('tick_hotel_room', ROOM, DRESSER, SAVER)
def press(button): frames(3, button); frames(2)
def label(name): return joaat('VC_' + name)

m.place = IN_ROOM; frames(3); expect('in the room: no text', m.boxes, [])
m.place = AT_WARDROBE; frames(2); expect('at the wardrobe: classic Tommy', (told(), dresser('clothing'), len(m.boxes)), (label('FIT_CLASSIC'), CLASSIC, 1))
press(RIGHT); expect('before The Party there is nothing else', (told(), dresser('clothing')), (label('FIT_CLASSIC'), CLASSIC))
press(LEAVE); expect('left', m.boxes, []); frames(5); expect('it stays closed', m.boxes, [])

m.finished.add(THE_PARTY); m.place = IN_ROOM; frames(2); m.place = AT_WARDROBE; frames(2)
press(RIGHT); expect('after The Party: its suit, worn at once', (told(), dresser('clothing')), (label('FIT_PARTY'), PARTY_SUIT))
press(LEAVE); expect('left without choosing: in his old clothes', (dresser('clothing'), m.boxes), (CLASSIC, []))
m.place = IN_ROOM; frames(2); m.place = AT_WARDROBE; frames(2); press(LEFT); press(CONFIRM)
expect('chosen: he keeps the suit on', (dresser('clothing'), m.boxes), (PARTY_SUIT, []))
m.place = IN_ROOM; frames(2); m.place = AT_WARDROBE; frames(2); expect('next time it begins with what he wears', told(), label('FIT_PARTY')); press(LEAVE)

m.finished.add(FOUR_IRON); m.place = IN_ROOM; frames(2); m.place = AT_WARDROBE; frames(2)
press(RIGHT); expect('after Four Iron: the golfer\'s clothes come next', (told(), dresser('clothing')), (label('FIT_GOLF'), GOLF_CLOTHES)); press(LEAVE)

m.place, m.hour, m.done = AT_BED, 20, []; frames(2); expect('at the bed: its text', (told(), len(m.boxes)), (label('BED'), 1))
expect('nothing is saved yet', m.saves, 0)
press(CONFIRM); expect('the text goes and the screen turns black', (m.boxes, [n for n, _ in m.done if 'SCREEN_FADE' in n]), ([], [GOES_BLACK]))
frames(90); expect('six hours later, 20 to 2, bright again and saved once', (m.hour, [n for n, _ in m.done if 'SCREEN_FADE' in n], m.saves), (2, [GOES_BLACK, GOES_BRIGHT], 1))
frames(60); expect('and only once', m.saves, 1)

ICON = m.slot(ROOM + 8)                                                # HotelRoom.icon is its first field
def map_shows(wanted): call('show_map_icon', ICON, int(wanted)); return m.icons
expect('its icon waits for the pictures', map_shows(True), [])
m.pictures = True; map_shows(True); expect('then it is there once, with its name', map_shows(True), [(joaat('vc_radar_safehouse'), 1)])
expect('and goes for a mission', map_shows(False), [])
finish()
