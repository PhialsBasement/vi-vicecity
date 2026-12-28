"""Finds the waves of a sound that a GTA IV script plays by its name, and gives them as one.

SOUNDS.DAT15 has the sounds: u32 _, u32 bytes of all records, the records; at the end the names, each {u8 length, name, u32 place, u32 bytes}. A record names other records by
their places, and its waves by hash; the waves are in the banks of the archives.
"""
import os
import struct

import numpy as np

import iv_audio
from iv_text import hash_name

RECORDS = 8
ARCHIVES = ("resident", "SCRIPT_MISSION", "GENERAL", "SCRIPT_AMBIENT", "ambient_streams")
DEEPEST = 6


class Sounds:
    def __init__(self, game, key):
        self.folder, self.key, self.names, self.waves = os.path.join(game, "pc", "audio"), key, {}, {}
        with open(os.path.join(self.folder, "Config", "SOUNDS.DAT15"), "rb") as f:
            self.data = f.read()
        self.read_names()
        self.places = dict(self.names.values())
        self.by_hash = {hash_name(name): place for name, (place, _) in self.names.items()}

    def read_names(self):
        size, = struct.unpack_from("<I", self.data, 4)
        at = self.first_name(RECORDS + size)
        while at < len(self.data):
            length = self.data[at]
            name = self.data[at + 1:at + 1 + length]
            if not length or at + 9 + length > len(self.data) or not name.isascii():
                break
            self.names[name.decode().upper()] = struct.unpack_from("<2I", self.data, at + 1 + length)
            at += 9 + length

    def first_name(self, at):
        """Behind the list of banks: from where on names and places follow each other"""
        for start in range(at, min(at + (1 << 20), len(self.data) - 64)):
            here = start
            for _ in range(6):
                length = self.data[here]
                if not 2 < length < 80 or not self.data[here + 1:here + 1 + length].replace(b"_", b"a").isalnum() or struct.unpack_from("<I", self.data, here + 1 + length)[0] > at:
                    break
                here += 9 + length
            else:
                return start
        raise ValueError("SOUNDS.DAT15 has no names")

    def bank_waves(self):
        """{wave's hash: (archive's path, bank's hash)} of all banks of plain waves"""
        if not self.waves:
            for archive in ARCHIVES:
                path = os.path.join(self.folder, "Sfx", archive + ".rpf")
                for bank, _, offset in iv_audio.members(path, self.key):
                    for wave in iv_audio.wave_names(path, offset):
                        self.waves.setdefault(wave, (path, bank))
        return self.waves

    def parts(self, place, depth=0):
        """Hashes of all waves under a record"""
        found = []
        if depth > DEEPEST or place not in self.places:
            return found
        record = self.data[RECORDS + place:RECORDS + place + self.places[place]]
        for at in range(len(record) - 3):
            number, = struct.unpack_from("<I", record, at)
            if number in self.bank_waves():
                found.append(number)
            elif self.by_hash.get(number, place) != place:
                found += self.parts(self.by_hash[number], depth + 1)
            elif number != place and number > 1 << 8 and number in self.places:
                found += self.parts(number, depth + 1)
        return list(dict.fromkeys(found))

    def waves_of(self, name):
        if name.upper() not in self.names:
            raise KeyError("SOUNDS.DAT15 has no %s" % name)
        return self.parts(self.names[name.upper()][0])
