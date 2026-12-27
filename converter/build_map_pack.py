"""Puts the converted city in an add-on pack: its models, textures, collision, definitions and placements.

usage: build_map_pack.py UNPACKED OUT NAME PACK_FOLDER      writes PACK_FOLDER/pack/NAME
       UNPACKED: holds city.tsv and template/ (from templates.sh); OUT: from convert_models, convert_textures and
       convert_collision, the last with the place in SEA_SPOT
Needs VI_INTERIORS, VICERPF (the program) and RPF9_GAME.

A model is defined in the type file of the one map that places it, or in the shared one if several do. There are no
low-detail versions: each model shows in full as far as GTA IV's stand-in for it did.
"""
import collections
import itertools
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.environ.get('VI_INTERIORS', os.path.join(HERE, '..', '..', 'vi-interiors')))
import build_interior_pack as pack
from build_layout_pack import (BOX_MAX, BOX_MIN, CENTRE, ENTITY_TYPE, ID, MODEL, MODEL_JOAAT, MODEL_NAME, MODEL_TYPE, POSITION,
                               RADIUS, REFERENCE_OFFSET_SHIFT, ROTATION, TYPES_LIST, VIRTUAL_BASE, BlockWriter, field_offsets, rotated)
import map_lights
import map_signals
from ground_tiles import ground_files
from rpf9_namehash import name_hash
from rpf9_rename import joaat

# Metres: where GTA IV's 0, 0, 0 goes, in open sea north of Leonida. The city's own sea is at 1, the game's at 0.3.
# Further south the game has walkable sea of its own (navmeshes, up to y 13184), where the city's own would have to go.
SEA_SPOT = (0.0, 15200.0, -0.7)
GROUND_WEST, GROUND_NORTH = -3072, 18944  # metres: the corner of the city's ground heights, on the game's grid of them
CELL = 400.0                             # metres: side of the squares that share a map file
MOST_ENTITIES = 1500                     # in a map file; the game's largest has 1,686
TEXTURE_SHARE = 0.15                     # of GTA IV's draw distance: how near the largest textures are wanted
FARTHEST = 2700.0                        # metres: as far as GTA IV's stand-ins showed
FARTHER, SIZE_SHARE = 3.0, 30.0          # for what had no stand-in: this many times GTA IV's distance, or its own size, whichever is more

TYPES_FILE, MAP_FILE = 'f70ac3b208412304.ztyp', '672cbd0cb0b51d89.zmap'      # small stock files: one definition, one placement
DOORS_FILE = 'doors.ztyp'                # the game's plain doors
STREETLIGHTS_FILE = 'streetlights.ztyp'
SIGNALS_FILE = 'signals.ztyp'           # the game's traffic lights
TIMED_FILE, TIMED_TYPE = 'timed.ztyp', 0x76B0C56C        # one with a definition that has hours, and every type of block that lights need
HOURS_AT = 0xB8                          # in such a definition: a bit for each hour; the rest of it is as in others
BIRDS = 'vc_pticy'                       # stiff birds that hang in the sky by day
SWINGING_DOOR = 17                       # which of them is of the ordinary kind that swings
OPENS = 1.5708                           # radians, to each side
DOOR, INTERIOR_KIND, NO_LINK = 'd', 'm', -1
INTERIOR_FILE = '.mlo'
PLAIN_CONTENT, LEVEL_ALONE = 1, 5         # the map's own field for what is in it; a placement without other versions
FULL_LIGHT = 255

DICTIONARY, ASSET, DRAW_DISTANCE, TEXTURE_DISTANCE = 0x3594390A, 0x99D56B7B, 0xBF74DFA7, 0xAD5D5B4C
SHORT_NAMES = (0x66D9CB52, 0xE6E17F14, 0xD3C717FC, 0x9A77C7C5)
KIND_FLAGS, FLAGS, GUID = 0xC067A638, 0x67D26872, 0x9A7B6E6D
PLAIN_KIND, PLAIN_FLAGS = 128, 128
# What a placed model becomes: 1 a part of the city, 3 a thing of its own, which the game updates. All of its traffic lights are 3, with these flags.
CLASS, THING, THING_FLAGS = 0x07D164A8, 3, 1 << 17 | 1 << 20 | 1 << 24
PARENT_ENTITY, PARENT_MAP, CHILD_DISTANCE, CHILD_COUNT, LEVEL = 0xD89231BD, 0x84799847, 0xCA974BCD, 0xA687AC89, 0x6C8F1715
FRAGMENT = 0xD76AC020
# A door's own values: in the first of its definition's extensions. Its limits are how far it turns to each side.
EXTENSIONS, DOOR_EXTENSION, DOOR_VALUES, DOOR_VALUES_TYPE, DOOR_LIMITS = joaat('Extensions'), 0x752DC011, 0x687EAEE1, 0x6BB2EDB8, (0xF0F9B1E8, 0xF789D15B)
CHILD_RANK, LIGHT_A, LIGHT_B, ENTITY_FLAGS = 0xE74C3C23, 0x0DC5F270, 0x540CA436, 0x67D26872
SCALE_XY, SCALE_Z, PLAIN_ENTITY = 0x9CA32637, 0x10FB7C42, 1573008
MAP_NAME, MAP_NAME64, MAP_GROUP, MAP_CONTENT = 0xE6E17F14, 0x8BFB6095, 0x6C0F9C8C, 0x6A675035
# A map with this flag shows only while a script asks for its group, by the group's 64-bit name (REQUEST_IPL and REMOVE_IPL of the game).
MAP_FLAGS, BY_SCRIPT, MAP_STATE = 0x67D26872, 1, 0x65876A4D
STREAM_LOW, STREAM_HIGH, THINGS_LOW, THINGS_HIGH = 0xDD22821F, 0xA22EA335, 0x1C75BCF1, 0x6D074437
# The maps a map needs, twice: by 32-bit name, and by 64-bit name in a list that has its count, twice, in front.
NEEDED_MAPS, NEEDED_MAPS64, POINTER_TYPE = 0x75D16ADF, 0x86AAB4BF, 0x7
BLOCK_MASK = (1 << REFERENCE_OFFSET_SHIFT) - 1
PAGE_MAP_AT, PIECES_AT = 8, 8            # where a file points to its page map, and where in that the number of its pieces is

ZONES_ITEM = '''    <Item>
      <filename>$(root)/levels/{name}_zones/{name}/layermanifest</filename>
      <fileType>GAME_SHAPE_LAYER_FILE</fileType>
    </Item>
'''

STORE_ITEM = '''    <Item>
      <filename>$(root)/ttdb/{name}</filename>
      <fileType>TILED_TEXTURE_FILE</fileType>
      <flags>Persistent</flags>
    </Item>
'''

# distance: GTA IV's own draw distance; seen: how far it shows here; turn, bottom: how convert_models turned and lowered a door, in radians and metres
Model = collections.namedtuple('Model', 'name system_size distance seen low high kind turn bottom hours')
Thing = collections.namedtuple('Thing', 'source model position rotation is_inside')      # source: GTA IV's name of the model; rotation as stored: from the world to the model


def read_models(path):
    models = {}
    with open(path) as f:
        for line in f:
            name, source, _, system_size, distance, *box, kind, turn, bottom, hours = line.rstrip('\n').split('\t')
            box = [float(v) for v in box]
            models[source] = Model(name, int(system_size), float(distance), float(distance), tuple(box[:3]), tuple(box[3:]), kind, float(turn), float(bottom), int(hours))
    return models


def seen_from(model, file, distance, far_distance):
    """How far one placement of a model is to show, in metres. far_distance: that of its low-detail stand-in, if it had one"""
    if file.endswith(INTERIOR_FILE) or model.kind == DOOR:
        return distance
    if far_distance > distance:
        return far_distance
    return min(FARTHEST, max(distance * FARTHER, math.dist(model.low, model.high) * SIZE_SHARE))


def multiplied(a, b):
    """The rotation b, then a, both x, y, z, w"""
    (ax, ay, az, aw), (bx, by, bz, bw) = a, b
    return [aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx, aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz]


def placed_as(model, position, stored):
    """Where a model goes so that it stands as GTA IV's did: only a door's differs, by its turn and height"""
    to_world = [-v for v in stored[:3]] + [stored[3]]
    position = [p + s + v for p, s, v in zip(position, SEA_SPOT, rotated(to_world, (0.0, 0.0, model.bottom)))]
    return position, multiplied([0.0, 0.0, -math.sin(model.turn / 2), math.cos(model.turn / 2)], stored)


def read_things(path, models):
    """([Thing], counts of what is left out)"""
    rows, seen, left_out = [], {}, collections.Counter()
    with open(path) as f:
        next(f)
        for line in f:
            file, _, source, _, kind, *numbers = line.split('\t')
            distance, far_distance = float(numbers[7]), float(numbers[8])
            if kind == INTERIOR_KIND:          # the things in it have lines of their own
                continue
            if source == BIRDS or source not in models:
                left_out['birds' if source == BIRDS else 'no model'] += 1
                continue
            seen[source] = max(seen.get(source, 0), seen_from(models[source], file, distance, far_distance))
            length = math.hypot(*map(float, numbers[3:7]))
            rows.append((source, [float(v) for v in numbers[:3]], [float(v) / length for v in numbers[3:7]], file.endswith(INTERIOR_FILE)))
    models = {source: models[source]._replace(seen=distance) for source, distance in seen.items()}
    return [Thing(source, models[source], *placed_as(models[source], position, rotation), is_inside) for source, position, rotation, is_inside in rows], left_out


def box_of(thing):
    turn = [-v for v in thing.rotation[:3]] + [thing.rotation[3]]
    points = [[p + v for p, v in zip(thing.position, rotated(turn, corner))]
              for corner in itertools.product(*zip(thing.model.low, thing.model.high))]
    return [min(a) for a in zip(*points)], [max(a) for a in zip(*points)]


def in_maps(things, name, side):
    """{map name: [Thing]}: those in one square, cut in parts if there are many"""
    cells = collections.defaultdict(list)
    for thing in things:
        cells[tuple(math.floor(v / side) for v in thing.position[:2])].append(thing)
    maps = {}
    for number, cell in enumerate(sorted(cells)):
        for part, start in enumerate(range(0, len(cells[cell]), MOST_ENTITIES)):
            maps['%s_%d_%d' % (name, number, part)] = cells[cell][start:start + MOST_ENTITIES]
    return maps


class Record:
    """A stock record with fields put in by their hash."""

    def __init__(self, record, offsets):
        self.bytes, self.offsets = bytearray(record), offsets

    def put(self, field, form, *values):
        struct.pack_into('<' + form, self.bytes, self.offsets[field], *values)

    def get(self, field, form):
        return struct.unpack_from('<' + form, self.bytes, self.offsets[field])


def with_pieces(content):
    """The file with the number of pieces that the game loads it in: its whole pages, and the rest"""
    content = bytearray(content)
    at = struct.unpack_from('<Q', content, PAGE_MAP_AT)[0] - VIRTUAL_BASE
    content[at + PIECES_AT] = (len(content) >= pack.PAGE) + (len(content) % pack.PAGE != 0)
    return bytes(content)


class Template:
    """A small stock file with records of the wanted type; new ones start as its number `index`."""

    def __init__(self, path, record_type, index=0):
        with open(path, 'rb') as f:
            self.content = f.read()
        writer = self.writer()
        self.record_block = writer.block_of(record_type)
        definition = writer.resource.structs[record_type]
        start = writer.resource.blocks[self.record_block - 1]['pos'] + index * definition['size']
        self.record, self.offsets = self.content[start:start + definition['size']], field_offsets(definition)

    def writer(self):
        return BlockWriter(self.content, len(self.content))

    def new_record(self):
        return Record(self.record, self.offsets)

    def file(self, list_field, records, head=lambda root: {}, writer=None, references=()):
        """The stock file's own records stay, outside the list: a door's record points to more of the file.
        head: puts the root's own fields in, and gives the other lists of BlockWriter.finish; writer: with what the records point to;
        references: to records that it has already"""
        writer = writer or self.writer()
        block = writer.resource.root_block()
        start, end = block['pos'], block['pos'] + block['size']
        root = Record(writer.content[start:end], field_offsets(writer.resource.structs[block['type']]))
        lists = head(root)
        writer.content[start:end] = root.bytes
        references = [*references, *(writer.add(self.record_block, bytes(r.bytes)) for r in records)]
        return with_pieces(writer.finish({**lists, list_field: (writer.add_pointers(writer.block_of(POINTER_TYPE), references), len(references))}))


def door_template(folder):
    template = Template(os.path.join(folder, DOORS_FILE), MODEL_TYPE, SWINGING_DOOR)
    resource, content = template.writer().resource, bytearray(template.content)

    def follow(reference):
        return resource.blocks[(reference & BLOCK_MASK) - 1]['pos'] + (reference >> REFERENCE_OFFSET_SHIFT)
    extensions = follow(struct.unpack_from('<Q', template.record, template.offsets[EXTENSIONS])[0])
    values = follow(struct.unpack_from('<Q', content, extensions)[0]) + field_offsets(resource.structs[DOOR_EXTENSION])[DOOR_VALUES]
    for limit in DOOR_LIMITS:
        struct.pack_into('<f', content, values + field_offsets(resource.structs[DOOR_VALUES_TYPE])[limit], OPENS)
    template.content = bytes(content)
    return template


def definition(template, name, model):
    r, half = template.new_record(), [(a + b) / 2 for a, b in zip(model.low, model.high)]
    for field in (MODEL_NAME, DICTIONARY, FRAGMENT if model.kind == DOOR else ASSET):
        r.put(field, '8s', name_hash(model.name))
    for field in SHORT_NAMES:
        r.put(field, 'I', joaat(model.name))
    for field in (ID, GUID):
        r.put(field, '8s', name_hash('%s/%s' % (name, model.name)))
    if model.kind != DOOR:
        r.put(KIND_FLAGS, 'Q', PLAIN_KIND), r.put(FLAGS, 'I', PLAIN_FLAGS)
    r.put(DRAW_DISTANCE, 'f', model.seen), r.put(TEXTURE_DISTANCE, 'f', max(1, round(model.distance * TEXTURE_SHARE)))
    r.put(BOX_MIN, '3f', *model.low), r.put(BOX_MAX, '3f', *model.high), r.put(CENTRE, '3f', *half)
    r.put(RADIUS, 'f', math.dist(model.low, model.high) / 2)
    return r


def entity_id(map_name, index):
    return name_hash('%s/%d' % (map_name, index))


def placement(template, map_name, index, thing):
    r = template.new_record()
    r.put(ID, '8s', entity_id(map_name, index))
    r.put(MODEL, '8s', name_hash(thing.model.name)), r.put(MODEL_JOAAT, 'I', joaat(thing.model.name))
    r.put(POSITION, '3f', *thing.position), r.put(ROTATION, '4f', *thing.rotation)
    r.put(SCALE_XY, 'f', 1), r.put(SCALE_Z, 'f', 1), r.put(ENTITY_FLAGS, 'I', PLAIN_ENTITY)
    r.put(DRAW_DISTANCE, 'f', -1)
    r.put(PARENT_MAP, 'b', NO_LINK), r.put(PARENT_ENTITY, 'h', NO_LINK), r.put(CHILD_RANK, 'h', NO_LINK)
    r.put(CHILD_COUNT, 'I', 0), r.put(CHILD_DISTANCE, 'f', 0), r.put(LEVEL, 'B', LEVEL_ALONE)
    r.put(LIGHT_A, 'B', FULL_LIGHT), r.put(LIGHT_B, 'B', FULL_LIGHT)
    return r


def map_file(template, group, name, things, state=None):
    """state: the group that a script shows and hides it with"""
    records = [placement(template, name, i, t) for i, t in enumerate(things)]
    boxes = [box_of(t) for t in things]
    low, high = [min(a) for a in zip(*(b[0] for b in boxes))], [max(a) for a in zip(*(b[1] for b in boxes))]
    seen = [([p - t.model.seen for p in t.position], [p + t.model.seen for p in t.position]) for t in things]
    seen_low, seen_high = [min(a) for a in zip(low, *(s[0] for s in seen))], [max(a) for a in zip(high, *(s[1] for s in seen))]

    def head(root):
        root.put(MAP_NAME, 'I', joaat(name)), root.put(MAP_NAME64, '8s', name_hash(name)), root.put(MAP_GROUP, 'I', joaat(group))
        root.put(MAP_CONTENT, 'I', PLAIN_CONTENT)
        root.put(MAP_FLAGS, 'I', BY_SCRIPT if state else 0), root.put(MAP_STATE, '8s', name_hash(state) if state else bytes(8))
        for field, corner in ((STREAM_LOW, seen_low), (STREAM_HIGH, seen_high), (THINGS_LOW, low), (THINGS_HIGH, high)):
            root.put(field, '4f', *corner, corner[0])
        root.put(NEEDED_MAPS64, 'IIQ', 0, 0, 0)
        return {'0x%X' % NEEDED_MAPS: (0, 0)}
    return template.file(pack.ENTITIES, records, head)


def special_files(folder, plain, name, models, lights, inside):
    """{file name: content} with the models that have lights or hours. inside: the GTA IV names of those that only stand indoors"""
    template = Template(os.path.join(folder, TIMED_FILE), MODEL_TYPE)
    if template.offsets != plain.offsets:
        raise ValueError('the two stock files have other definitions')
    streetlights = Template(os.path.join(folder, STREETLIGHTS_FILE), map_lights.LIGHT_TYPE)
    lamp = map_lights.stock_lamp(streetlights, Record)
    parts, count = [[]], 0
    for source, model in models:
        if count + len(lights.get(source, ())) > map_lights.MOST_IN_FILE:
            parts.append([])
            count = 0
        parts[-1].append((source, model))
        count += len(lights.get(source, ()))
    files = {}
    for number, part in enumerate(parts):
        writer, references = template.writer(), []
        timed = writer.block_of(TIMED_TYPE)
        for source, model in part:
            record = definition(plain, name, model)
            if source in lights:
                hours = model.hours or (map_lights.ALWAYS if source in inside else map_lights.NIGHT)
                extensions = map_lights.add_lights(writer, lambda: Record(lamp, streetlights.offsets), lights[source], hours)
                record.put(EXTENSIONS, 'QHH', extensions, 1, 1)
            if model.hours:
                references.append(writer.add(timed, bytes(record.bytes).ljust(HOURS_AT, b'\0') + struct.pack('<II', model.hours, 0)))
            else:
                references.append(writer.add(template.record_block, bytes(record.bytes)))
        files['%s_special_%d_types.ztyp' % (name, number)] = template.file(TYPES_LIST, [], writer=writer, references=references)
    return files


def signal_file(folder, plain, name, models):
    """The file with the models that are traffic lights"""
    template, by_light = (Template(os.path.join(folder, SIGNALS_FILE), kind) for kind in (MODEL_TYPE, map_lights.LIGHT_TYPE))
    stock = map_signals.stock_lights(by_light, Record)
    writer, references = template.writer(), []
    heads = map_signals.list_of_heads(writer, plain.offsets[EXTENSIONS], MODEL_TYPE, plain.offsets[SHORT_NAMES[0]])
    for source, model in models:
        lights = map_signals.head_lights(map_signals.SIGNALS[source], lambda colour: Record(stock[colour], by_light.offsets))
        extensions = [heads, map_lights.add_extension(writer, lights)]
        record = definition(plain, name, model)
        record.put(CLASS, 'B', THING), record.put(KIND_FLAGS, 'Q', THING_FLAGS), record.put(FLAGS, 'I', THING_FLAGS)
        record.put(EXTENSIONS, 'QHH', writer.add_pointers(writer.block_of(POINTER_TYPE), extensions), len(extensions), len(extensions))
        references.append(writer.add(template.record_block, bytes(record.bytes)))
    return template.file(TYPES_LIST, [], writer=writer, references=references)


def type_files(template, doors, name, maps, special):
    """{file name: content}: a type file for each map with models of its own, one for those that several maps place, and one for doors.
    special: models that have a file elsewhere"""
    users = collections.defaultdict(set)
    for map_name, things in maps.items():
        for thing in things:
            users[thing.model].add(map_name)
    kinds = collections.defaultdict(list)
    for model, used_by in users.items():
        if model in special:
            continue
        kinds[name + '_doors' if model.kind == DOOR else min(used_by) if len(used_by) == 1 else name + '_shared'].append(model)
    files = {}
    for file, models in kinds.items():
        source = doors if models[0].kind == DOOR else template
        files[file + '_types.ztyp'] = source.file(TYPES_LIST, [definition(source, name, m) for m in models])
    return files


def read_states():
    """{model: the state of the city that it belongs to}"""
    with open(os.path.join(HERE, 'states.tsv')) as f:
        return {model: state for state, model, _ in (line.split() for line in f)}


def maps_of(things, name):
    """({map name: [Thing]}, the same for the maps that a script shows)"""
    state_of, states, plain = read_states(), collections.defaultdict(list), []
    for thing in things:
        state = state_of.get(thing.source)
        (states['%s_%s' % (name, state)] if state else plain).append(thing)
    return in_maps(plain, name + '_map', CELL), states


def metadata_files(folder, name, things, lights):
    maps, states = maps_of(things, name)
    types = Template(os.path.join(folder, TYPES_FILE), MODEL_TYPE)
    doors = door_template(folder)
    signals = sorted({(t.source, t.model) for t in things if t.source in map_signals.SIGNALS})
    special = sorted({(t.source, t.model) for t in things if (t.source in lights or t.model.hours) and t.model.kind != DOOR} - set(signals))
    outside = {t.source for t in things if not t.is_inside}
    files = type_files(types, doors, name, {**maps, **states}, {model for _, model in special + signals})
    files[name + '_signals_types.ztyp'] = signal_file(folder, types, name, signals)
    files.update(special_files(folder, types, name, special, lights, {source for source, _ in special} - outside))
    print('%d models with lights and %d with hours; %d lights stand in the city' %
          (sum(s in lights for s, _ in special), sum(m.hours > 0 for _, m in special), sum(len(lights.get(t.source, ())) for t in things)))
    print('%d type files, %d maps, %d that a script shows: %s' % (len(files), len(maps), len(states), ', '.join(states)))
    template = Template(os.path.join(folder, MAP_FILE), ENTITY_TYPE)
    for map_name, items in {**maps, **states}.items():
        files[map_name + '.zmap'] = map_file(template, name, map_name, items, map_name if map_name in states else None)
    return files


def sized(data, system_size):
    """A resource with the sizes of its two parts in front, as vicerpf takes it"""
    return struct.pack('<4s3I', b'VRES', 1, system_size, len(data) - system_size) + data


def model_files(out, models):
    """(file name, content) of each"""
    for model in models:
        file = model.name + ('.zft' if model.kind == DOOR else '.zdr')
        with open(os.path.join(out, 'models', file), 'rb') as f:
            data = f.read()
        yield file, sized(data, model.system_size)


def minimap_files(out):
    """The tiles of the map and the minimap"""
    with open(os.path.join(out, 'minimap_sizes.json')) as f:
        sizes = json.load(f)
    for file, system_size in sizes.items():
        with open(os.path.join(out, 'minimap', file), 'rb') as f:
            yield file, sized(f.read(), system_size)


def folder_files(folder):
    """(file name, content) of each file there, all of them of one part"""
    for file in sorted(os.listdir(folder)):
        with open(os.path.join(folder, file), 'rb') as f:
            data = f.read()
        yield file, sized(data, len(data))


def plain_files(folder):
    """The same for files that are no resources"""
    for file in sorted(os.listdir(folder)):
        with open(os.path.join(folder, file), 'rb') as f:
            yield file, f.read()


def zone_files(folder, name):
    """The zones, which have the folder in their name"""
    return (('%s/%s' % (name, file), data) for file, data in plain_files(os.path.join(folder, name)))


def write_archive(template, files, path):
    exe = os.path.join(os.environ['RPF9_GAME'], 'game_scarlett_master.exe')
    with tempfile.TemporaryDirectory(dir=os.path.dirname(path)) as folder:
        for file, data in files:
            os.makedirs(os.path.dirname(os.path.join(folder, file)), exist_ok=True)
            with open(os.path.join(folder, file), 'wb') as f:
                f.write(data)
        subprocess.run([os.environ['VICERPF'], 'repack', '--exe', exe, '--only', '-o', path, template, folder], check=True)
    subprocess.run([os.environ['VICERPF'], 'verify', '--deep', '--exe', exe, path], check=True)


def write_pack(name, folder, out, archives, more_items=''):
    """more_items: of the change set, for files that are there already"""
    root = os.path.join(folder, 'pack', name)
    os.makedirs(os.path.join(root, 'levels'), exist_ok=True), os.makedirs(os.path.join(root, 'ttdb'), exist_ok=True)
    for file, (template, files) in archives.items():
        write_archive(template, files, os.path.join(root, 'levels', file))
    shutil.copyfile(os.path.join(out, 'vcne.ttpf'), os.path.join(root, 'ttdb', name + '.ttpf'))
    items = STORE_ITEM.format(name=name) + ''.join(pack.CHANGESET_ITEM.format(name=file, kind='') for file in archives) + (ZONES_ITEM.format(name=name) if name + '_zones.rpf' in archives else '') + more_items
    pack.write(os.path.join(root, 'setup2.xml'), pack.SETUP2.replace(pack.EARLY_GROUP, pack.GROUP).format(new=name))
    pack.write(os.path.join(root, 'content.xml'), pack.CONTENT.format(new=name))
    pack.write(os.path.join(root, 'changesets', 'ccs_%s_vehicle.meta' % name), pack.CHANGESET.format(new=name, items=items))


def main(unpacked, out, name, folder):
    things, left_out = read_things(os.path.join(unpacked, 'city.tsv'), read_models(os.path.join(out, 'models.tsv')))
    templates = os.path.join(unpacked, 'template')
    lights = map_lights.read_lights([(os.path.join(out, 'lights.tsv'), False), (os.path.join(HERE, 'lamps.tsv'), True)])
    models = {t.model for t in things}
    door_models = {m for m in models if m.kind == DOOR}
    print('%d things of %d models; left out of the city: %s' % (len(things), len(models), dict(left_out)))
    write_pack(name, folder, out, {
        name + '_models.rpf': (os.path.join(templates, 'models.rpf'), model_files(out, models - door_models)),
        name + '_doors.rpf': (os.path.join(templates, 'doors.rpf'), model_files(out, door_models)),
        name + '_ground.rpf': (os.path.join(templates, 'ground.rpf'),
                               [(file, sized(data, size)) for file, data, size in ground_files(templates, out, GROUND_WEST, GROUND_NORTH)]),
        name + '_collision.rpf': (os.path.join(templates, 'models.rpf'), folder_files(os.path.join(out, 'collision'))),
        name + '_minimap.rpf': (os.path.join(templates, 'minimap.rpf'), minimap_files(out)),
        name + '_blips.rpf': (os.path.join(templates, 'blips.rpf'), plain_files(os.path.join(out, 'blips'))),
        name + '_offers.rpf': (os.path.join(templates, 'offers.rpf'), plain_files(os.path.join(out, 'offers'))),
        name + '_roads.rpf': (os.path.join(templates, 'roads.rpf'), folder_files(os.path.join(out, 'roads'))),
        name + '_navmesh.rpf': (os.path.join(templates, 'navmesh.rpf'), folder_files(os.path.join(out, 'navmesh'))),
        name + '_pavements.rpf': (os.path.join(templates, 'pavements.rpf'), plain_files(os.path.join(out, 'pavements'))),
        name + '_zones.rpf': (os.path.join(templates, 'zones.rpf'), zone_files(os.path.join(out, 'zones'), name)),
        name + '_metadata.rpf': (os.path.join(templates, 'metadata.rpf'), [(file, sized(data, len(data))) for file, data in metadata_files(templates, name, things, lights).items()])})


if __name__ == '__main__':
    if len(sys.argv) != 5:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
