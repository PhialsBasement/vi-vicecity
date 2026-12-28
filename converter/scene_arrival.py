"""The arrival at Ken's office and the storm warning on the car's radio, as scenes like those of export_scenes.py: GTA IV's script `intro` plays them.
Also the bike that comes to Rafael's in The Party, a scene of nothing but its way.

  A car recording (.rrr) is 32 bytes a record: u32 milliseconds, i16 velocity x 3, i8 right x 3, i8 forward x 3 (/ 127), i8 steering, throttle, brake and
  hand brake, f32 place x 3. The scene has the car's way, the script's three cameras, and its four lines one after the other. The people sit in
  the car by the main script, and Ken gets out and leaves by it.
usage: scene_arrival.py CARREC.img KEY american.gxt SCENES      SCENES: from export_scenes.py, with the voices in SCENES/audio; adds int_r, int_l and law_r
"""
import json
import os
import struct
import sys

import numpy as np

import iv_audio
import iv_text

FRAMES_PER_SECOND, MILLISECONDS = 30, 1000
RECORDING, SPEED = "carrec2992.rrr", 1.15
BIKE, BIKE_RECORDING, BIKE_ORIGIN = "bobber", "carrec2993.rrr", (511.0, -590.0, 4.7)          # who rides past Rafael's as Tommy comes out (The Party)
RECORD = np.dtype([("time", "<u4"), ("velocity", "<i2", 3), ("right", "i1", 3), ("forward", "i1", 3), ("steering", "i1"), ("pedals", "i1", 3), ("place", "<f4", 3)])
STEERING_UNITS = 20.0                    # for a radian of the front wheels
WHEEL_RADIUS = 0.34                      # metres, of the stand-in
CAR, FRONT, REAR = "admiral", ("whel_lf", "whel_rf"), ("whel_lr", "whel_rr")
LINES = (("R1_AA", "INTRO1"), ("R1_BA", "INTRO2"), ("R1_BB", "INTRO3"), ("R1_BC", "INTRO4"))
RADIO_LINE = "R1_BD"
BETWEEN_LINES = 0.25                     # seconds; the original waits for each line to load, which is not written anywhere
KEN_GETS_OUT, KEN_LEAVES = 3.0, 2.0      # seconds, each with the camera on it
SECOND_CAMERA_AT = 2.0                   # seconds
FIELD_OF_VIEW = 45.0
CAMERAS = (((549.583, -263.821, 5.423), (549.573, -264.821, 5.414)),      # where from, where to
           ((537.880, -275.433, 6.108), (538.771, -275.888, 6.091)),
           ((546.655, -282.814, 5.029), (547.307, -283.570, 5.083)))
ORIGIN = (555.0, -285.0, 5.0)            # a round place near the car's end
SOUND_RATE = 48000                       # a second
RADIO_GAIN = 5.0                         # the warning plays beside a running engine: louder, with its peaks rounded off
LOUDEST = 32767
IMG_HEADER, IMG_ENTRY, IMG_BLOCK, IMG_MAGIC, IMG_UNUSED = 20, 16, 2048, 0xA94E2A52, 0x7FF


def read_recording(path, key, name):
    with open(path, "rb") as archive:
        magic, version, count, table_bytes = struct.unpack("<4I", iv_audio.unscramble(archive.read(16), key))
        if (magic, version) != (IMG_MAGIC, 3):
            raise ValueError("%s is no version 3 archive" % path)
        archive.seek(IMG_HEADER)
        table = iv_audio.unscramble(archive.read(table_bytes), key)
        names = table[count * IMG_ENTRY:].split(b"\0")
        _, _, block, blocks, flags = struct.unpack_from("<3I2H", table, names.index(name.encode("ascii")) * IMG_ENTRY)
        archive.seek(block * IMG_BLOCK)
        data = archive.read(blocks * IMG_BLOCK - (flags & IMG_UNUSED))
    return np.frombuffer(data[:len(data) // RECORD.itemsize * RECORD.itemsize], RECORD)


def smooth(at, times, values):
    """A curve through the values, with the mean slope of both sides at each"""
    slopes = np.gradient(values, times, axis=0)
    i = np.clip(np.searchsorted(times, at, side="right") - 1, 0, len(times) - 2)
    span = times[i + 1] - times[i]
    t = np.clip((at - times[i]) / span, 0, 1)[:, None]
    span = span[:, None]
    return ((1 + 2 * t) * (1 - t) ** 2 * values[i] + t * (1 - t) ** 2 * span * slopes[i] + t * t * (3 - 2 * t) * values[i + 1] - t * t * (1 - t) * span * slopes[i + 1])


def unit(vectors):
    return vectors / np.linalg.norm(vectors, axis=-1, keepdims=True)


def turn_of(right, forward):
    """The rotations (x, y, z, w) with these axes x and y"""
    forward = unit(forward)
    right = unit(right - (right * forward).sum(-1, keepdims=True) * forward)
    m = np.stack([right, forward, np.cross(right, forward)], axis=-1)
    trace = m[:, 0, 0] + m[:, 1, 1] + m[:, 2, 2]
    squares = np.stack([1 + 2 * m[:, 0, 0] - trace, 1 + 2 * m[:, 1, 1] - trace, 1 + 2 * m[:, 2, 2] - trace, 1 + trace], axis=-1) / 4
    largest = squares.argmax(-1)
    products = np.empty((len(m), 4, 4))
    for i, j, value in ((0, 1, m[:, 0, 1] + m[:, 1, 0]), (0, 2, m[:, 0, 2] + m[:, 2, 0]), (1, 2, m[:, 1, 2] + m[:, 2, 1]),
                        (0, 3, m[:, 2, 1] - m[:, 1, 2]), (1, 3, m[:, 0, 2] - m[:, 2, 0]), (2, 3, m[:, 1, 0] - m[:, 0, 1])):
        products[:, i, j] = products[:, j, i] = value / 4
    for i in range(4):
        products[:, i, i] = squares[:, i]
    return unit(products[np.arange(len(m)), largest])


def about(axis, angles):
    turns = np.zeros((len(angles), 4))
    turns[:, axis], turns[:, 3] = np.sin(angles / 2), np.cos(angles / 2)
    return turns


def multiply(a, b):
    ax, ay, az, aw = a.T
    bx, by, bz, bw = b.T
    return np.stack([aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx, aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz], axis=-1)


def camera(frames, cuts):
    """cuts: the first frame of each camera"""
    of_frame = np.searchsorted(cuts, np.arange(frames), side="right") - 1
    places, targets = (np.array([c[i] for c in CAMERAS]) for i in (0, 1))
    ahead = unit(targets - places)
    turns = turn_of(np.cross(ahead, np.broadcast_to([0.0, 0.0, 1.0], ahead.shape)), ahead)
    return {"camera/position": places[of_frame], "camera/rotation": turns[of_frame], "camera/field_of_view": np.full(frames, FIELD_OF_VIEW),
            "camera/first_of_shot": np.isin(np.arange(frames), cuts)}


def way_of(recording, recorded, times):
    """Where a vehicle is at these times, and how it is turned"""
    return smooth(times, recorded, recording["place"].astype(float)), turn_of(*(smooth(times, recorded, recording[axis].astype(float)) for axis in ("right", "forward")))


def drive(recording, frames, speed=SPEED):
    """The car's own bone and its four wheels, for each frame"""
    recorded = recording["time"] / MILLISECONDS / speed
    times = np.minimum(np.arange(frames) / FRAMES_PER_SECOND, recorded[-1])
    places, turns = way_of(recording, recorded, times)
    rolled = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(places, axis=0), axis=1))]) / WHEEL_RADIUS
    rolling = about(0, -rolled)
    steered = multiply(about(2, np.interp(times, recorded, recording["steering"] / STEERING_UNITS)), rolling)
    still = np.zeros_like(places)
    return np.stack([places] + 4 * [still], axis=1), np.stack([turns, steered, steered, rolling, rolling], axis=1)


def resampled(samples, rate):
    count = len(samples) * SOUND_RATE // rate
    return np.interp(np.arange(count) * rate / SOUND_RATE, np.arange(len(samples)), samples.astype(float))


def read_sound(folder, name):
    """All channels, side by side"""
    with iv_audio.wave.open(os.path.join(folder, name + ".wav")) as f:
        samples = np.frombuffer(f.readframes(f.getnframes()), "<i2").reshape(-1, f.getnchannels())
        return np.stack([resampled(channel, f.getframerate()) for channel in samples.T], axis=1)


def read_voice(folder, name):
    return read_sound(folder, name)[:, 0]


def write_scene(folder, name, seconds, sound, description, arrays):
    """sound: (when, samples), of one channel, or of a left and a right one"""
    frames = round(seconds * FRAMES_PER_SECOND) + 1
    whole = np.zeros((round(seconds * SOUND_RATE), 2))
    for start, samples in sound:
        at = round(start * SOUND_RATE)
        whole[at:at + len(samples)] += samples.reshape(len(samples), -1)
    iv_audio.save(os.path.join(folder, "audio", name.upper() + ".wav"), SOUND_RATE, whole.clip(-32768, 32767).astype("<i2"))
    with open(os.path.join(folder, name + ".json"), "w", encoding="utf-8") as f:
        json.dump({"name": name, "frames": frames, "frames_per_second": float(FRAMES_PER_SECOND), "duration_ms": seconds * MILLISECONDS, "audio": "audio/%s.wav" % name.upper(),
                   "lights": [], "is_heard": bool(sound), **description}, f, ensure_ascii=False, indent=1)
    np.savez_compressed(os.path.join(folder, name + ".npz"), **arrays)


def ride_past(recording, scenes):
    recorded = recording["time"] / MILLISECONDS
    frames = int(recorded[-1] * FRAMES_PER_SECOND) + 1
    places, turns = way_of(recording, recorded, np.arange(frames) / FRAMES_PER_SECOND)
    actor = {"name": BIKE + "-0", "model": BIKE, "in_cast": True, "bones": [{"name": BIKE, "id": 0, "parent": -1}]}
    write_scene(scenes, "law_r", (frames - 1) / FRAMES_PER_SECOND, [], {"offset": BIKE_ORIGIN, "subtitles": [], "actors": [actor]},
                {actor["name"] + "/positions": places[:, None], actor["name"] + "/rotations": turns[:, None]})
    print("law_r: %.2f s" % recorded[-1])


def main(carrec, key_path, texts, scenes):
    key = open(key_path, "rb").read()
    ride_past(read_recording(carrec, key, BIKE_RECORDING), scenes)
    recording = read_recording(carrec, key, RECORDING)
    lines = iv_text.read(texts, iv_text.MAIN, [text for _, text in LINES])
    now, sound, subtitles = 0.0, [], []
    for wave, text in LINES:
        samples = read_voice(os.path.join(scenes, "audio"), wave)
        sound.append((now, samples))
        length = len(samples) / SOUND_RATE
        subtitles.append({"id": text, "start_ms": round(now * MILLISECONDS), "length_ms": round(length * MILLISECONDS), "text": lines[text]})
        now += length + BETWEEN_LINES
    leaving = round((now - BETWEEN_LINES + KEN_GETS_OUT) * FRAMES_PER_SECOND)
    frames = leaving + round(KEN_LEAVES * FRAMES_PER_SECOND) + 1
    places, turns = drive(recording, frames)
    actor = {"name": CAR + "-0", "model": CAR, "in_cast": True,
             "bones": [{"name": name, "id": i, "parent": min(i, 1) - 1} for i, name in enumerate((CAR,) + FRONT + REAR)]}
    write_scene(scenes, "int_r", (frames - 1) / FRAMES_PER_SECOND, sound, {"offset": ORIGIN, "subtitles": subtitles, "actors": [actor], "ken_gets_out_ms": round((now - BETWEEN_LINES) * MILLISECONDS)},
                {**camera(frames, [0, round(SECOND_CAMERA_AT * FRAMES_PER_SECOND), leaving]), actor["name"] + "/positions": places, actor["name"] + "/rotations": turns})
    radio = LOUDEST * np.tanh(RADIO_GAIN * read_voice(os.path.join(scenes, "audio"), RADIO_LINE) / LOUDEST)
    write_scene(scenes, "int_l", len(radio) / SOUND_RATE, [(0.0, radio)], {"offset": ORIGIN, "subtitles": [], "actors": []}, {})
    print("int_r: %.2f s, Ken gets out at %.2f s, the car stands from %.2f s; int_l: %.2f s"
          % ((frames - 1) / FRAMES_PER_SECOND, now - BETWEEN_LINES, np.flatnonzero(np.linalg.norm(np.diff(places[:, 0], axis=0), axis=1) > 0.002)[-1] / FRAMES_PER_SECOND, len(radio) / SOUND_RATE))


if __name__ == "__main__":
    if len(sys.argv) != 5:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
