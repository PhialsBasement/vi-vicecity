"""Whether the story's mission entries are whole. usage: test_offers.py OURS.xml STOCK.xml      both as `vicerpf convert` writes them"""
import sys
import xml.etree.ElementTree as ElementTree

from build_offers import CONTACTS, LISTED_ONLY, LOOKS, NOT_THE_STORYS, OFFERS, ROOT, SHOWS_UNLISTED, STATES, STORY, STORY_PARENT, TREE, names_in, number_of, our_name
from rpf9_rename import joaat

FAR = 0.01                                    # metres
MISSIONS, NAME, TAG = 0xD566F590, 0xACEC22BE, 0xB53667BE


def written(number):
    return '_0x%08X' % number


def expect(title, got, wanted):
    if got != wanted:
        sys.exit('FAILED: %s: expected %s, got %s' % (title, wanted, got))
    print('ok    ' + title)


def entries(field):
    """{key: value} of a map"""
    return {number_of(item.get('key')): item.find('value') for item in field.findall('Item')}


def number(value, name):
    return number_of(value.findtext(written(name)))


def groups_of(holder):
    """(name, group) of all in a file, from the top down"""
    for name, group in entries(holder.find(written(TREE))).items():
        yield name, group
        yield from groups_of(group)


def without_group(files):
    """The missions that the game would leave without a group, as it takes its files (sub_141EDF030, sub_142F669F0): every mission is known by its name; of
    groups with one name only the first is kept; then the missions of the groups that are kept get their group"""
    known, kept = set(), {}
    for file in files:
        for name, group in groups_of(file):
            known |= {number(m, NAME) for m in group.find(written(MISSIONS)).findall('Item')}
            kept.setdefault(name, group)
    linked = {number(m, NAME) for group in kept.values() for m in group.find(written(MISSIONS)).findall('Item')}
    return known - linked


def main(ours_path, stock_path):
    ours, stock = (ElementTree.parse(path).getroot() for path in (ours_path, stock_path))
    expect('nothing else of the game is in it', [len(ours.find(written(name))) for name in NOT_THE_STORYS], [0] * len(NOT_THE_STORYS))
    group, path = ours, []
    for _ in range(3):
        (name, group), = entries(group.find(written(TREE))).items()
        path.append(name)
    expect('the game would give each mission a group, its own and ours', without_group((stock, ours)), set())
    expect('and with our file first too', without_group((ours, stock)), set())
    expect('its groups have names of our own', path, [our_name(name) for name in (ROOT, STORY_PARENT, STORY)])
    expect('the last has the story\'s tag', number(group, TAG), STORY)
    missions = group.find('_0xD566F590').findall('Item')
    expect('it has our missions', [number(m, 0xACEC22BE) for m in missions], [joaat(o.title) for o in OFFERS])

    own = {name: value for field in (STATES, LOOKS) for name, value in entries(ours.find(written(field))).items()}
    games = {name: value for field in (STATES, LOOKS) for name, value in entries(stock.find(written(field))).items()}
    expect('its logic has names of its own', sorted(set(own) & set(games)), [])
    used = {name for value in own.values() for name in names_in(value)}
    expect('its logic uses nothing of the game\'s', sorted(used & set(games)), [])

    unlisted = [value.findtext(written(SHOWS_UNLISTED)) for value in own.values() if value.get('type') == written(LISTED_ONLY)]
    expect('missions that the game does not list are shown', unlisted, ['true'])

    tables = entries(ours.find(written(CONTACTS)))
    expect('it has one table of contacts, which the logic uses', [name in used for name in tables], [True])
    contacts = entries(next(iter(tables.values()))[0])
    for mission, offer in zip(missions, OFFERS, strict=True):
        expect(offer.title + ' has a style that is there', number(mission, 0xB69B0F02) in own, True)
        expect(offer.title + ' has its icon', number(contacts[number(mission, 0x51CCAEA7)], 0xA859EED5), joaat(offer.icon))
        place = [float(v) for v in mission.find('_0xCE559722/Item/_0xF6852AB6').text.split(',')[:3]]
        expect(offer.title + ' is at its place', all(abs(a - b) < FAR for a, b in zip(place, offer.place, strict=True)), True)
    print('ALL AS EXPECTED')


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(*sys.argv[1:])
