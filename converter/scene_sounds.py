"""The sound table of the introduction's scenes, for the waves of build_scene_sound.sh. A scene's sound is a set of one sound, which plays the four
channels of its wave file together, as Rockstar's cutscenes have it: here the records of one of them, with our names and lengths."""
import struct

from rpf9_rename import joaat
from rpf9_sounds import VERSION, PLACE_OFFSET, Table, write

WAVES = "vicecity.scenes"                                 # the wave archive, without its ending
TABLE = "dlcvicecity_sounds_common"
CHUNK_LIST = "ViceCityCommon:dlcViceCity_sounds_common:Sounds\r\n"
RECORD_KIND = 2                                           # what the table says of every record that another one names
# A set: its flags, 1 entry, the entry's key. Then the numbers of the sound and of the bank.
SET = bytes.fromhex("31aaaaaaaa0100e0932eff")
# Sounds together: flags, then the length in milliseconds, then the number of channels and their numbers.
TOGETHER, TOGETHER_CHANNELS = bytes.fromhex("080b000105aaaaaaaa6aa8aaaa2c0126b6017f"), b"\x0c\x04"
# One channel: where it is heard, the wave file, the stream in it, and no more. By the streams in the wave file.
MIDDLE, LEFT, RIGHT, LOW = (bytes.fromhex(b) for b in ("0c11004004", "0c11004001", "0c11004002", "0c19000440aa152b3f04"))
CHANNELS = (("left", LEFT, 0x20920D29), ("right", RIGHT, 0x4B58E2CE), ("low", LOW, 0xF7CAE96B), ("middle", MIDDLE, 0xFA02401E))
CHANNEL_END = bytes(3)


def sound_name(scene):
    """What the scene file names"""
    return "vicecity_%s_sound" % scene


class Writer:
    def __init__(self):
        self.table = Table(b"", [], [], {})
        self.data = bytearray(VERSION)

    def record(self, name):
        self.table.index[joaat(name)] = len(self.data)

    def place(self, places):
        """Notes that the next number is one that the game looks up"""
        places.append(len(self.data) + PLACE_OFFSET)

    def name_record(self, name):
        self.place(self.table.reference_places)
        reference = (joaat(name), RECORD_KIND)
        if reference not in self.table.references:
            self.table.references.append(reference)
        self.data += struct.pack("<I", self.table.references.index(reference))

    def add(self, scene, milliseconds):
        name, together = sound_name(scene), sound_name(scene) + "_all"
        container = "%s\\%s" % (WAVES, scene)
        self.record(name)
        self.data += SET
        self.name_record(together)
        self.place(self.table.bank_places)
        self.data += struct.pack("<I", len(self.table.banks))
        self.table.banks.append([joaat(scene)])
        self.record(together)
        self.data += TOGETHER + struct.pack("<I", milliseconds) + TOGETHER_CHANNELS
        for channel, _, _ in CHANNELS:
            self.name_record("%s_%s" % (name, channel))
        self.table.containers.append(container)
        for channel, head, wave in CHANNELS:
            self.record("%s_%s" % (name, channel))
            self.data += head
            self.place(self.table.container_places)
            self.data += struct.pack("<II", joaat(container.replace("\\", "/")), wave) + CHANNEL_END

    def file(self):
        self.table.records = bytes(self.data)
        return write(self.table)


def files(lengths):
    """{name in the metadata archive: content}; lengths: {scene: milliseconds}"""
    writer = Writer()
    for scene, milliseconds in lengths.items():
        writer.add(scene, milliseconds)
    return {"config/chunklist.txt": CHUNK_LIST.encode("ascii"), "config/%s.dat166.rel" % TABLE: writer.file()}
