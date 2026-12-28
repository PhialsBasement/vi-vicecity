"""A car of the original, for new_car.py: where its parts are, how large they are, and its body and wheels as meshes on the bones that GTA VI's cars have."""
import os

import numpy as np

import iv_skeleton
import vehicle_glb

VERTEX = np.dtype([("place", "<3f4"), ("normal", "<3f4"), ("uv", "<2f4"), ("colour", "4u1"), ("tint", "4u1")])
PLAIN = (255, 255, 255, 255)
SHARED = ("vehshare", "vehshare_truck", "vehicle")      # dictionaries that every car of the original may take from
DOORS = ("door_dside_f", "door_pside_f", "door_dside_r", "door_pside_r")
WINDOWS = {"window_lf": "door_dside_f", "window_rf": "door_pside_f", "window_lr": "door_dside_r", "window_rr": "door_pside_r"}
ON_PARTS = {**{d: d for d in DOORS}, **WINDOWS, "bonnet": "bonnet", "boot": "boot", "hub_lf": "hub_lf", "hub_rf": "hub_rf", "hub_lr": "hub_lr", "hub_rr": "hub_rr"}
WHEEL_BONES = {name: name for name in ("wheel_lf", "wheel_rf", "wheel_lr", "wheel_rr")}      # hubs steer, but do not spin
WHEEL_RADIUS = 0.32                               # metres, measured in __init__; this is what it may not be far from
STEERING_WHEEL = (-0.43, 1.38, 0.30)              # its middle in the limousine, whose own is part of the dashboard


BLUR_PICTURE = 0x346394EA                         # which picture of the game's material for turning rotors is the one that is seen
WHEEL_WIDTH = 0.21                                # metres
USUAL_WHEELBASE = 3.0                             # metres, of the game's four-door cars; the limousine's is 4.54
FRONT_ENDS, REAR_ENDS = ("_lf", "_rf", "_f", "_lf_mover", "_rf_mover", "_f_attach"), ("_lr", "_rr", "_r", "_lr_mover", "_rr_mover", "_r_attach")      # of the names of what belongs to a front or a rear seat, door or wheel


class Original:
    kilos, litres = 2250.0, (5000, 16000)
    radii, weight_middle, air_scale, air_middle = (None, None, None), None, 1.0, (0.0, 0.0, 0.0)      # as its size says
    most_have = 0.9                               # a bone that this part of the four-door cars has is in ours too
    solid_parts = {"chassis", "bonnet", "boot", *DOORS, *WHEEL_BONES}
    turning_parts, turns_with = set(WHEEL_BONES), {}

    def __init__(self, dump, fragment):
        self.shaders, meshes = vehicle_glb.read_dump(dump)
        skeleton = iv_skeleton.read_fragment(fragment)
        self.names = skeleton.names
        places = iv_skeleton.place(skeleton.parents, skeleton.positions[None], skeleton.rotations[None])[0][0]
        self.place = dict(zip(self.names, places))
        self.wheel, self.body = vehicle_glb.split_wheel(meshes, self.names, places)
        corners = np.concatenate([v["place"] for _, v, _ in self.wheel]) - self.place["wheel_lf"]
        self.wheel_radius = float(np.abs(corners[:, 1:]).max())
        if abs(self.wheel_radius - WHEEL_RADIUS) > 0.08:
            raise SystemExit("the wheel is %.2f m" % self.wheel_radius)
        boxes = self.boxes()
        self.body_box = np.min([b[0] for b in boxes.values()], axis=0), np.max([b[1] for b in boxes.values()], axis=0)
        self.part_boxes = {ON_PARTS[n]: boxes[n] for n in (*DOORS, "bonnet", "boot")}
        self.cabin = float(self.place["windscreen"][1]), float(self.place["windscreen_r"][1])
        self.car_places = self.places_in_car()

    def drawn(self):
        """(shader, bone of GTA VI's, vertices, triangles) of each piece"""
        for shader, vertices, triangles in self.body:
            for bone in np.unique(vertices["bone"]):
                yield shader, ON_PARTS.get(self.names[bone], "chassis"), vertices, triangles[vertices["bone"][triangles[:, 0]] == bone]
        for name, bone in WHEEL_BONES.items():
            side = vehicle_glb.WHEELS[name]
            for shader, vertices, triangles in self.wheel:
                turned = vertices.copy()
                turned["place"], turned["normal"] = (vertices["place"] - self.place["wheel_lf"]) * [side, side, 1] + self.place[name], vertices["normal"] * [side, side, 1]
                yield shader, bone, turned, triangles

    def wheels(self):
        """{wheel: (radius, width)}"""
        return {wheel: (self.wheel_radius, WHEEL_WIDTH) for wheel in ("lf", "rf", "lr", "rr")}

    def add_solids(self, shapes):
        low, high = self.body_box
        waist = low[2] + 0.58 * (high[2] - low[2])
        front, rear = self.cabin
        shapes.box("chassis", low + [0, 0, 0.02], [high[0], high[1], waist], 0.55)
        shapes.box("chassis", [low[0] * 0.8, rear, waist], [high[0] * 0.8, front, high[2]], 0.15)
        shapes.box("chassis_dummy", low, high, 0.001), shapes.box("chassis_lowlod", low, high, 0.001)
        for name, box in self.part_boxes.items():
            shapes.box(name, *box, 0.02)
        for wheel, (radius, width) in self.wheels().items():
            shapes.wheel("brakedisc_" + wheel, 0.15, 0.03, 0.005), shapes.wheel("wheel_" + wheel, radius, width, 0.012)

    def usual_place(self, name, usual, _):
        """Of a bone that the original has not: a limousine is longer in its middle only, so what is in front keeps its metres from the front axle, what is behind from the rear one"""
        x, along, up = usual
        front, rear = (self.car_places["wheel_l" + end] for end in "fr")
        is_front = name.endswith(FRONT_ENDS) or not name.endswith(REAR_ENDS) and along >= 0.5
        y = front[1] + (along - 1) * USUAL_WHEELBASE if is_front else rear[1] + along * USUAL_WHEELBASE
        return np.array([x * abs(front[0]), y, up + rear[2]])

    def boxes(self):
        corners = {}
        for _, vertices, _ in self.body:
            for bone in np.unique(vertices["bone"]):
                corners.setdefault(self.names[bone], []).append(vertices["place"][vertices["bone"] == bone])
        return {name: (np.concatenate(p).min(axis=0), np.concatenate(p).max(axis=0)) for name, p in corners.items()}

    def places_in_car(self):
        """{bone of GTA VI's: place}"""
        own, result = self.place, {}
        for door in DOORS:
            result[door] = result[door.replace("door_", "door_droop_")] = result[door.replace("door_", "doorcard_")] = own[door]
        for window in WINDOWS:
            result[window] = result[window + "_mover"] = own[window]
        for part in ("bonnet", "boot"):
            result[part] = result[part + "_mesh"] = own[part] * [0, 1, 1]
        for end in ("lf", "rf", "lr", "rr"):
            result.update({part + "_" + end: own["wheel_" + end] for part in ("wheel", "hub", "brakedisc", "caliper", "spacer_wheel", "spacer_sus", "camber")})
        result.update({name: own[name] for name in ("windscreen", "windscreen_r", "headlight_l", "headlight_r", "taillight_l", "taillight_r", "brakelight_l", "brakelight_r", "reversinglight_l", "reversinglight_r",
                                                    "indicator_lf", "indicator_rf", "indicator_lr", "indicator_rr", "engine", "exhaust", "seat_dside_f", "seat_pside_f", "seat_dside_r", "seat_pside_r") if name in own})
        for side, seat in (("lf", "seat_dside_f"), ("rf", "seat_pside_f")):
            result["seat_base_" + side] = result["seat_base_%s_mover" % side] = own[seat] - [0, 0.04, 0.3]
        result["steeringwheel"] = np.array(STEERING_WHEEL)
        return result


def key(dictionary, name):
    """As vi_texture_key of vi_names.h"""
    number = 0xCBF29CE484222325
    for byte in ("vcne_" + dictionary + "/" + name).encode():
        number = (number ^ byte) * 0x100000001B3 % (1 << 64)
    return number


class Body:
    """`kinds`: {word in the name of an original's shader: material}, `solid`: of the others; `flat`: the picture for what has no bump"""

    def __init__(self, original, own_dictionary, folder, colour, bones, kinds, solid, flat):
        self.dictionaries, self.folder, self.colour, self.bones = (own_dictionary, *SHARED), folder, colour, bones
        self.kinds, self.solid, self.flat, self.used = kinds, solid, flat, {}
        numbers = [self.material(*shader) for shader in original.shaders]
        self.materials = []
        for kind, textures in numbers:
            if (kind, textures) not in self.materials:
                self.materials.append((kind, textures))
        self.meshes = self.joined(original.drawn(), numbers)

    def joined(self, parts, numbers):
        """[(material, bone's number, vertices, indices)]: all of one material on one bone is one mesh"""
        found = {}
        for shader, bone, vertices, triangles in parts:
            if not len(triangles):
                continue
            used, again = np.unique(triangles, return_inverse=True)
            out = np.zeros(len(used), VERTEX)
            out["place"], out["normal"], out["uv"] = vertices["place"][used], vertices["normal"][used], vertices["uv"][used]
            out["colour"], out["tint"] = PLAIN, 255
            corners, indices = found.setdefault((self.materials.index(numbers[shader]), self.bones.number[bone]), ([], []))
            indices.append(again.reshape(-1).astype("<u4") + sum(map(len, corners))), corners.append(out)
        return [(material, bone, np.concatenate(corners), np.concatenate(indices).astype("<u4")) for (material, bone), (corners, indices) in found.items()]

    def texture(self, name, use):
        dictionary = next((d for d in self.dictionaries if os.path.exists(os.path.join(self.folder, d, name + ".dds"))), None)
        if not name or not dictionary:
            return 0
        self.used[dictionary, name] = use
        return key(dictionary, name)

    def material(self, file, diffuse, bump, _):
        kind = next((kind for word, kind in self.kinds.items() if word in file), self.solid)
        if kind == self.kinds["glass"]:            # with the game's own pictures: the original's is a grey that its shader makes clear
            return kind, {}
        if vehicle_glb.PAINT in file:
            self.used["paint", self.colour] = "c"
            return kind, {"diffusetex": key("paint", self.colour), "bumptex": self.flat}
        texture = self.texture(diffuse, "c")
        if not texture:
            raise SystemExit("the picture %s of %s is missing" % (diffuse, file))
        if kind == self.kinds.get("blur"):
            return kind, {BLUR_PICTURE: texture}
        return kind, {"diffusetex": texture, "bumptex": self.texture(bump, "n") or self.flat}

    def texture_rows(self):
        return ["%016x\t%s\t%s\t%s\n" % (key(*texture), *texture, use) for texture, use in sorted(self.used.items())]
