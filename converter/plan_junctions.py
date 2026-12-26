"""Plans when the city's traffic lights are green, for the loader mod: what the game's own file `junctions` says of Leonida's.

usage: plan_junctions.py NODES OUT CITY.tsv PACK      as for convert_roads.py; writes OUT/junctions.json, for the loader mod's folder

A crossing has two phases, one for each of its two roads. The game adds 3.5 s of amber and red after each, and counts all junctions' phases by one
clock, so junctions that have phases of the same lengths change together. The junctions of a road with a divider need that: they are planned as one.
"""
import collections
import json
import math
import os
import sys

import build_map_pack as build
import convert_roads as roads
import map_signals
from road_junctions import heading, turn_between

SECONDS = 10.0                                       # of green; the game's most common
PHASES = 2
ONE_CROSSING = 30.0                                  # metres between linked junctions that are planned as one
RIGHT, STRAIGHT, LEFT, BACK = 'right', 'straight', 'left', 'back'
BEND = {RIGHT: 0.42, STRAIGHT: 0.27, LEFT: 0.12, BACK: 0.18}      # how a car's way bends: the median of the game's own, of its length
TURN_FROM, BACK_FROM, QUARTER = math.radians(30), math.radians(150), math.radians(90)

Signal = collections.namedtuple('Signal', 'id position headings')      # headings: for each head, that of the cars which it is for, in radians


def kind_of_turn(nodes, before, junction, after):
    turn = turn_between(heading(nodes, before, junction), heading(nodes, junction, after))
    if abs(turn) > BACK_FROM:
        return BACK
    if abs(turn) < TURN_FROM:
        return STRAIGHT
    return LEFT if turn > 0 else RIGHT


def read_signals(out, city_path, name):
    """[Signal] with the ids that build_map_pack gives them"""
    things, _ = build.read_things(city_path, build.read_models(os.path.join(out, 'models.tsv')))
    maps, _ = build.maps_of(things, name)
    signals = []
    for map_name, members in maps.items():
        for index, thing in enumerate(members):
            if thing.source not in map_signals.SIGNALS:
                continue
            to_world = [-v for v in thing.rotation[:3]] + [thing.rotation[3]]
            against = [build.rotated(to_world, (0.0, -head.faces, 0.0)) for head in map_signals.SIGNALS[thing.source]]
            signals.append(Signal(int.from_bytes(build.entity_id(map_name, index), 'little'), tuple(thing.position), [math.atan2(y, x) for x, y, _ in against]))
    return signals


def crossings(nodes, signalled):
    """[[junction]]: those that are planned as one"""
    found, seen = [], set()
    for start in sorted(signalled):
        if start in seen:
            continue
        group, waiting = [], [start]
        seen.add(start)
        while waiting:
            here = waiting.pop()
            group.append(here)
            near = [a for a in signalled - seen if math.dist(nodes[a].position, nodes[here].position) < ONE_CROSSING]
            seen.update(near)
            waiting += near
        found.append(group)
    return found


def main_heading(nodes, group):
    """The heading of one of a crossing's two roads, as if they were at right angles, in radians: as near as can be to the arm farthest from both"""
    angles = sorted(heading(nodes, a, b) % QUARTER for a in group for b in nodes[a].links)
    gap, after = max((after - before, after) for before, after in zip([angles[-1] - QUARTER, *angles], angles))
    return after + (QUARTER - gap) / 2


def phase_of(direction, main):
    return 0 if abs(math.cos(direction - main)) >= math.sqrt(0.5) else 1


def exits_of_lanes(nodes, before, junction):
    """[[(next node, its lane, kind of turn)]] for each lane that leads into a junction, the leftmost first"""
    lanes = nodes[junction].links[before][1]
    ways = [(b, kind_of_turn(nodes, before, junction, b), there) for b, (there, _) in sorted(nodes[junction].links.items()) if there]
    forward = [way for way in ways if way[0] != before and way[1] != BACK] or ways
    exits = [[] for _ in range(lanes)]
    for b, kind, there in forward:
        if kind == LEFT:
            exits[0].append((b, 0, kind))
        elif kind == RIGHT:
            exits[-1].append((b, there - 1, kind))
        else:
            for lane in range(lanes):
                exits[lane].append((b, min(lane, there - 1), kind))
    return [lane or exits[0] or exits[-1] for lane in exits]


def lanes_into(nodes, junction, address, main):
    made = []
    for before, (_, lanes) in sorted(nodes[junction].links.items()):
        if not lanes:
            continue
        green = 1 << phase_of(heading(nodes, before, junction), main)
        for lane, exits in enumerate(exits_of_lanes(nodes, before, junction)):
            if not exits:
                continue
            made.append({'node': address[before], 'lane': lane, 'green': green, 'exits': [
                {'node': address[b], 'lane': to_lane, 'length': round(roads.distance(nodes, before, b), 3), 'bend': [BEND[kind]] * 2, 'on_red': kind == RIGHT}
                for b, to_lane, kind in exits]})
    return made


def plan(nodes, signalled, signals):
    """The junctions as the loader mod reads them"""
    _, address = roads.in_tiles(nodes)
    main_of = {a: main_heading(nodes, group) for group in crossings(nodes, signalled) for a in group}
    lit = {a: [[] for _ in range(PHASES)] for a in signalled}
    for signal in signals:
        junction = min(signalled, key=lambda a: math.dist(nodes[a].position[:2], signal.position[:2]))
        for number, direction in enumerate(signal.headings):
            lit[junction][phase_of(direction, main_of[junction])].append((signal.id, number))
    return [{'node': address[a], 'lanes': lanes_into(nodes, a, address, main_of[a]), 'phases': [{'seconds': SECONDS, 'signals': heads} for heads in lit[a]]}
            for a in sorted(signalled)]


def main(folder, out, city_path, name):
    nodes, _, _ = roads.city_roads(folder, out)
    signalled, signals = roads.with_signals(nodes, city_path), read_signals(out, city_path, name)
    junctions = plan(nodes, signalled, signals)
    with open(os.path.join(out, 'junctions.json'), 'w') as f:
        json.dump({'pack': name, 'junctions': junctions}, f)
    print('%d junctions in %d crossings, %d lanes, %d traffic lights' % (len(junctions), len(crossings(nodes, signalled)), sum(len(j['lanes']) for j in junctions), len(signals)))


if __name__ == '__main__':
    if len(sys.argv) != 5:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
