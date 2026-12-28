"""The introduction's voices from GTA IV's sound archives (RPF version 3), as WAV.

  archive  "RPF3", u32 table bytes, u32 entries; the table is at 0x800, scrambled with the game's key: u32 name hash, size, offset, _
  bank of waves     i64 waves' list, i64 _, u32 waves, u32 _, u32 header bytes
  bank of channels  i64 blocks' list, u32 blocks, i64 block bytes, i64 channels' list, i64 _, u32 channels, u32 _, u32 header bytes
  either list       16 bytes a wave: i64 where its description is, after the list; u32 name hash; u32 description bytes
  description       +0x00 i64 data, +0x0C u32 bytes, +0x10 u32 samples, +0x18 u16 a second, +0x34 u32 states;
                    a state, for each 2048 bytes: i16 value, u8 step
  block             i64 _, i64 packets' list, i64 _, 16 bytes a channel: u32 first packet, u32 packets, _, _; a packet: u32 first and last
                    sample. The 2048-byte packets follow on the next multiple of 2048
Sound is IMA ADPCM, low half of a byte first; in the bank of the tune at a mission's end it is plain 16-bit samples, and a description ends before the states.
The first channel is the left one: both names' hashes, taken back over _LEFT and _RIGHT, give one and the same beginning.
usage: iv_audio.py KEY SFX_FOLDER OUT
"""
import os
import struct
import subprocess
import sys
import wave
from dataclasses import dataclass

import numpy as np

from iv_text import hash_name

TABLE_AT, ENTRY_BYTES, FOLDER = 0x800, 16, 0x80000000
CIPHER_ROUNDS, CIPHER_BLOCK = 16, 16
PACKET, SAMPLES_IN_PACKET, LIST_BYTES = 2048, 4096, 16
STATES, STATE_BYTES = 0x34, 3
SCENES = ("INT_A", "INT_M", "INT_D", "INT_B", "LAW_1A", "LAW_1B", "LAW_2A", "LAW_2B", "LAW_2C")
LINES = ("R1_AA", "R1_BA", "R1_BB", "R1_BC", "R1_BD", "R1_BE", "R1_BE_XXX1", "R1_BE_XXX2", "R1_BE_XXX3", "R1_BF", "R1_BF_XXX1", "R1_BF_XXX2", "R1_BG", "R1_BH", "R14_VR",
         "R1_BH_XXX2", "R1_BI", "R1_BI_XXX1", "R1_BI_XXX2", "R1_BI_XXX3", "R1_BJ", "R1_BK")
TUNE = ("MISSION_COMPLETE_1", "HAPPYLEVELS6_LEFT", "HAPPYLEVELS6_RIGHT")        # bank and waves of the sound MISSION_COMPLETE_01, by SOUNDS.DAT15
STEP_CHANGE = np.array([-1, -1, -1, -1, 2, 4, 6, 8])
STEPS = np.array([
    7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45, 50, 55, 60, 66, 73, 80, 88, 97, 107, 118, 130, 143, 157, 173,
    190, 209, 230, 253, 279, 307, 337, 371, 408, 449, 494, 544, 598, 658, 724, 796, 876, 963, 1060, 1166, 1282, 1411, 1552, 1707, 1878, 2066,
    2272, 2499, 2749, 3024, 3327, 3660, 4026, 4428, 4871, 5358, 5894, 6484, 7132, 7845, 8630, 9493, 10442, 11487, 12635, 13899, 15289, 16818,
    18500, 20350, 22385, 24623, 27086, 29794, 32767])


@dataclass
class Description:
    name: int                  # hash
    data: int
    size: int
    samples: int
    rate: int                  # a second
    values: np.ndarray         # the decoder's state at the start of each packet
    steps: np.ndarray


def unscramble(data, key):
    """AES-256-ECB, 16 times over, on whole blocks"""
    whole = len(data) // CIPHER_BLOCK * CIPHER_BLOCK
    command = ["openssl", "enc", "-d", "-aes-256-ecb", "-nopad", "-K", key.hex()]
    body = data[:whole]
    for _ in range(CIPHER_ROUNDS):
        body = subprocess.run(command, input=body, capture_output=True, check=True).stdout
    return body + data[whole:]


def members(path, key):
    """(name's hash, a function that reads it) of all files of an archive"""
    with open(path, "rb") as archive:
        magic, table_bytes, entries = struct.unpack("<4s2I", archive.read(12))
        if magic != b"RPF3":
            raise ValueError("%s is not a version 3 archive" % path)
        archive.seek(TABLE_AT)
        table = unscramble(archive.read(table_bytes), key)
    return [(found, size, offset) for found, size, offset, _ in struct.iter_unpack("<4I", table[:entries * ENTRY_BYTES]) if not offset & FOLDER]


def read_at(path, size, offset):
    with open(path, "rb") as archive:
        archive.seek(offset)
        return archive.read(size)


def read_member(path, key, name):
    wanted = name if isinstance(name, int) else hash_name(name)
    for found, size, offset in members(path, key):
        if found == wanted:
            return read_at(path, size, offset)
    raise KeyError("%s has no %s" % (path, name))


def wave_names(path, offset):
    """The hashes of a bank's waves, or none if it is a bank of channels or no bank"""
    with open(path, "rb") as archive:
        archive.seek(offset)
        waves_at, _, count, _, header = struct.unpack("<2q3I", archive.read(28))
        if not 0 < waves_at < 1 << 16 or not 0 < count < 1 << 12:
            return []
        archive.seek(offset + waves_at)
        return [name for _, name, _ in struct.iter_unpack("<q2I", archive.read(LIST_BYTES * count))]


def read_descriptions(bank, at, count):
    after = at + LIST_BYTES * count
    found = []
    for i in range(count):
        offset, name, _ = struct.unpack_from("<q2I", bank, at + LIST_BYTES * i)
        start = after + offset
        data, _, size, samples, _, rate = struct.unpack_from("<q4IH", bank, start)
        states = struct.unpack_from("<I", bank, start + STATES)[0]
        raw = np.frombuffer(bank, np.uint8, states * STATE_BYTES, start + STATES + 4).reshape(-1, STATE_BYTES)
        values = raw[:, :2].copy().view("<i2")[:, 0].astype(np.int64)
        found.append(Description(name, data, size, samples, rate, values, raw[:, 2].astype(np.int64)))
    return found


def decode(packets, values, steps):
    """(packets, 2048) bytes and the state at each one's start -> (packets, 4096) samples"""
    codes = np.stack([packets & 15, packets >> 4], axis=2).reshape(len(packets), -1).astype(np.int64)
    out = np.empty(codes.shape, "<i2")
    for i in range(codes.shape[1]):
        code, step = codes[:, i], STEPS[steps]
        change = (step >> 3) + (code >> 2 & 1) * step + (code >> 1 & 1) * (step >> 1) + (code & 1) * (step >> 2)
        values = np.clip(np.where(code & 8, values - change, values + change), -32768, 32767)
        steps = np.clip(steps + STEP_CHANGE[code & 7], 0, len(STEPS) - 1)
        out[:, i] = values
    return out


def round_up(size):
    return -(-size // PACKET) * PACKET


def read_wave(bank, name):
    """one wave of a bank of waves: (a second, (samples, 1))"""
    waves_at, _, count, _, header = struct.unpack_from("<2q3I", bank)
    waves = read_descriptions(bank, waves_at, count)
    found = next(w for w in waves if w.name == (name if isinstance(name, int) else hash_name(name)))
    data = bank[header + found.data:header + found.data + found.size].ljust(round_up(found.size), b"\0")
    packets = np.frombuffer(data, np.uint8).reshape(-1, PACKET)
    if len(packets) != len(found.values):
        raise ValueError("%s: %d packets, %d states" % (name, len(packets), len(found.values)))
    return found.rate, decode(packets, found.values, found.steps).reshape(-1, 1)[:found.samples]


def read_any_wave(bank, wave):
    """One wave by its hash, packed or not: (a second, its samples)"""
    waves_at, _, count, _, header = struct.unpack_from("<2q3I", bank)
    for i in range(count):
        offset, name, _ = struct.unpack_from("<q2I", bank, waves_at + LIST_BYTES * i)
        if name != wave:
            continue
        data, _, size, samples, _, rate = struct.unpack_from("<q4IH", bank, waves_at + LIST_BYTES * count + offset)
        if size == 2 * samples:
            return rate, np.frombuffer(bank, "<i2", samples, header + data)
        start = waves_at + LIST_BYTES * count + offset
        states, = struct.unpack_from("<I", bank, start + STATES)
        raw = np.frombuffer(bank, np.uint8, states * STATE_BYTES, start + STATES + 4).reshape(-1, STATE_BYTES)
        packets = np.frombuffer(bank[header + data:header + data + size].ljust(round_up(size), b"\0"), np.uint8).reshape(-1, PACKET)
        packets = packets[:len(raw)]              # some banks say more bytes than the wave has
        return rate, decode(packets, raw[:, :2].copy().view("<i2")[:, 0].astype(np.int64), raw[:, 2].astype(np.int64)).reshape(-1)[:samples]
    raise KeyError("the bank has no wave %08x" % wave)


def read_plain_waves(bank, names):
    """waves of one length without packing, side by side: (a second, (samples, waves))"""
    waves_at, _, count, _, header = struct.unpack_from("<2q3I", bank)
    found = {}
    for i in range(count):
        offset, name, _ = struct.unpack_from("<q2I", bank, waves_at + LIST_BYTES * i)
        data, _, size, samples, _, rate = struct.unpack_from("<q4IH", bank, waves_at + LIST_BYTES * count + offset)
        if size != 2 * samples:
            raise ValueError("%08x is packed" % name)
        found[name] = np.frombuffer(bank, "<i2", samples, header + data)
    return rate, np.stack([found[hash_name(name)] for name in names], axis=1)


def read_packets(bank, block, channels):
    """for each packet of a block: (channel, first sample, last sample, its bytes)"""
    packets_at = struct.unpack_from("<q", bank, block + 8)[0]
    owners = [struct.unpack_from("<2I", bank, block + 24 + 16 * c) for c in range(channels)]
    count = max(first + number for first, number in owners)
    data = block + round_up(packets_at + 8 * count)
    for channel, (first, number) in enumerate(owners):
        for i in range(first, first + number):
            start, end = struct.unpack_from("<2I", bank, block + packets_at + 8 * i)
            yield channel, start, end, np.frombuffer(bank, np.uint8, PACKET, data + PACKET * i)


def join_packets(packets, channel):
    """one channel's samples. The mod's encoder left out a last packet that wasn't full, so less than one may be missing"""
    starts = np.array([start for start, _, _ in packets])
    lengths = np.array([end + 1 - start for start, end, _ in packets])
    whole = SAMPLES_IN_PACKET * np.arange(len(packets))
    missing = channel.samples - starts[-1] - lengths[-1]
    if not np.array_equal(starts, whole) or (lengths[:-1] != SAMPLES_IN_PACKET).any() or not 0 <= missing < SAMPLES_IN_PACKET:
        raise ValueError("the packets do not make up the channel's %d samples" % channel.samples)
    data = np.stack([data for _, _, data in packets])
    return decode(data, channel.values[:len(data)], channel.steps[:len(data)]).reshape(-1)[:lengths.sum()]


def read_channels(bank):
    """a bank of channels: (a second, (samples, channels), the channels' name hashes)"""
    _, blocks, block_bytes, list_at, _, count, _, header = struct.unpack_from("<qI3q3I", bank)
    channels = read_descriptions(bank, list_at, count)
    packets = [[] for _ in channels]
    for b in range(blocks):
        for channel, start, end, data in read_packets(bank, header + block_bytes * b, count):
            packets[channel].append((start, end, data))
    if len({(c.rate, c.samples) for c in channels}) != 1:
        raise ValueError("the channels differ in rate or length")
    return channels[0].rate, np.stack([join_packets(p, c) for p, c in zip(packets, channels)], axis=1), [c.name for c in channels]


def save(path, rate, samples):
    with wave.open(path, "wb") as out:
        out.setnchannels(samples.shape[1])
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(samples.tobytes())


def main():
    key_path, folder, out = sys.argv[1:4]
    key = open(key_path, "rb").read()
    os.makedirs(out, exist_ok=True)
    sounds = {}
    for name in SCENES:
        sounds[name] = read_channels(read_member(os.path.join(folder, "cutscenes.rpf"), key, name))[:2]
    banks = {bank: read_member(os.path.join(folder, "scripted_speech.rpf"), key, bank) for bank in {name.split("_")[0] for name in LINES}}
    for name in LINES:
        sounds[name] = read_wave(banks[name.split("_")[0]], name + "_01")
    sounds["PASSED"] = read_plain_waves(read_member(os.path.join(folder, "gps.rpf"), key, TUNE[0]), TUNE[1:])
    for name, (rate, samples) in sounds.items():
        save(os.path.join(out, name + ".wav"), rate, samples)
        print("%-6s %6d a second, %d channels, %7.3f s" % (name, rate, samples.shape[1], len(samples) / rate))


if __name__ == "__main__":
    main()
