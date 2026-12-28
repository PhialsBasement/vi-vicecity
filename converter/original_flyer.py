"""The original's radio-controlled helicopter (tourmav) and plane (rcbaron), for new_car.py: the same as original_car.Original is for a limousine.

They are toys, 1.5 m long. Nobody is seen in them: who flies one is hidden, as the original does it.
The game flies one only as far as its parts are there: a helicopter without a solid tail rotor spins round, a plane without a solid propeller does not move. So ours have all that the game's own have,
also what the original's models do not show, such as a tail rotor.
"""
import numpy as np

import iv_skeleton
import vehicle_glb

LIVERY = {"tourmav": "rcgoblin_sign_2"}           # the picture on the paint, which has coordinates of its own
BLUR = "rotor blur"                               # the shader of what is seen of a turning rotor; Body gives it the game's material for that
BLUR_PICTURE = "annihilator_bladesannihilator_blades_a"
MOST_AT_ROTOR = 0.05                              # metres, of a mesh's middle from the rotor's
# The rods that set the blades' pitch are a full-size helicopter's, inside the toy and unseen: the game moves them by as much as on any, and shorter ones flip over, so that each blade rolls round itself
FULL_LENGTH = 12.6                                # metres: of the game's two four-bladed ones on average
BLADE_MIDDLE = 0.45                               # metres from the hub: where a broken blade's outer half begins
HUB_RADIUS = 0.2                                  # metres: a triangle of the rotor that does not go past this is the hub's


class Flyer:
    kilos, litres, wheel_radius = 25.0, (5, 900), 0.0
    TURNS_AS, ROTORS, BLADE_ANGLES, DRAG, TWIST, TILTS, SLOWS = 1.0, (), None, None, None, None, None        # None: as all of its kind have them
    radii, weight_middle = (None, None, None), None      # how far its weight is from each axis, and where its middle is, in metres; None: as its size says
    air_scale, air_middle = 1.0, (0.0, 0.0, 0.0)      # by how much larger, and from where, than it is seen the air and the water meet it
    most_have = 0.8                               # a bone that this part of the game's flyers has is in ours too: five of six helicopters

    def __init__(self, dump, fragment, name):
        self.shaders, self.meshes = vehicle_glb.read_dump(dump)
        self.shaders = [list(s) for s in self.shaders]
        skeleton = iv_skeleton.read_fragment(fragment)
        self.names = skeleton.names
        places = iv_skeleton.place(skeleton.parents, skeleton.positions[None], skeleton.rotations[None])[0][0]
        self.place = dict(zip(self.names, places))
        for i, shader in enumerate(self.shaders):
            if shader[0] == vehicle_glb.LIVERY_SHADER:
                shader[:] = ["gta_vehicle_mesh", LIVERY[name], "", ""]
                for its_shader, vertices, _ in self.meshes:
                    if its_shader == i:
                        vertices["uv"] = vertices["livery"]
        still = [v["place"][np.unique(t)] for _, bone, v, t in self.drawn() if not any(word in bone for word in ("rotor", "slow_", "prop"))]
        self.body_box = np.min([p.min(axis=0) for p in still], axis=0).astype(float), np.max([p.max(axis=0) for p in still], axis=0).astype(float)
        self.length = float(self.body_box[1][1] - self.body_box[0][1])
        self.car_places = self.places_in_vehicle()

    def by_bone(self, meshes):
        """(shader, the original's bone, vertices, triangles) of each piece"""
        for shader, vertices, triangles in meshes:
            for bone in np.unique(vertices["bone"]):
                rows = triangles[vertices["bone"][triangles[:, 0]] == bone]
                if len(rows):
                    yield shader, self.names[bone], vertices, rows

    def usual_place(self, name, usual, all_usual):
        """Of a bone that the original has not: where the game's flyers have it, in parts of their length"""
        return np.array(usual) * self.length

    def box_of(self, word):
        """(low, high) of what the original shows on its bones whose names begin so"""
        points = np.concatenate([v["place"][np.unique(t)] for _, bone, v, t in self.by_bone(self.meshes) if bone.startswith(word)])
        return points.min(axis=0), points.max(axis=0)


class Helicopter(Flyer):
    # The original's rotor is a cross. As in the game's four-bladed helicopters each blade has a hinge of its own, on which it tilts and flaps as it goes round: all blades on one hinge would tip over with it.
    BLADES = {"e": (1, 0), "n": (0, 1), "w": (-1, 0), "s": (0, -1)}      # each by the way that it points
    weight_middle = (0.0, 0.0, -0.07)             # right under the rotor: beside it the lift tips and turns the toy
    # It weighs what such a model does. With lift for no more than that it did not leave the ground (190 N at most), so its rotor lifts 85 kg, as if who sits in it, hidden, weighed on it.
    # A blade lifts 0.6 * (speed * radius / 2)^2 * radius * width * 0.092 for each degree, and there are three: 85 kg hover at 2 degrees, and all it can do is 2.6 times that
    kilos = flying_mass = 5.0
    TURNS_AS = 16.0                               # times as hard to turn as its weight makes it, for a rotor that strong
    ROTORS = ((0.83, 0.06, 542.0), (0.3, 0.18, 270.0))      # main, tail: radius and width of a blade in metres, radians a second. The tail one is wide and slow, to hold the toy against turning
    TWIST = 0.0                                   # the main rotor does not turn the toy round, as the game has it for its drones: so there is nothing for the tail one to hold against, and it only steers
    BLADE_ANGLES = (2.0, 3.2, -3.5)               # degrees: with no key held, how many more going up and down. The game's have 0.5 to 2.8, 3.75 to 8.5, -4.2 to -9.8
    # A toy's blades hold it against swinging a tenth as well as a full-size one's, so it leans less far, and the air holds it more
    TILTS = (5.0, 3.5)                            # degrees that the blades change by to lean forward and sideways; the game's have 7 to 17 and 6 to 12
    SLOWS = ((0.3, 0.3, 0.05), (2.0, 2.0, 2.0))   # how much of its speed, and of its turning, it loses in a second, along each axis; the game's have 0.01
    PUSHES_AT = ((0.0, 0.0, 0.516), (0.0, -0.97, 0.03))      # metres from the weight
    DRAG = 0.0005                                 # theirs have 0.0001 to 0.0002, the game's drones 0.0006 to 0.035
    FIN_SCALE, FIN_PLACES = 0.4, 0.83 / 6.5       # the size of its fins to theirs, for its weight; and how far they are from it
    BLADE_FROM, BLADE_TO = 0.1, 0.8               # metres from the hub, of what is solid
    SMALL = ("engine_mesh", "rotor_main_transmission", "ROTOR_MAIN", "ROTOR_MAIN_FLAP_C", "gearbox", "ROTOR_REAR", "ROTOR_REAR_FLAP_C")
    REAR_BLADES = ("rotor_rear_slow_n", "rotor_rear_slow_s")
    solid_parts = {"chassis", "tail", "rotor_main_disc", "rotor_rear_disc", *SMALL, *REAR_BLADES, *(part % d for d in BLADES for part in ("rotor_main_slow_%s", "rotor_main_fast_%s", "slow_%s_01"))}
    turning_parts = {"rotor_main_mast", *(part % d for d in BLADES for part in ("rotor_main_fast_%s", "slow_%s_01"))}
    turns_with = {part % d: ("ROTOR_MAIN", (*way, 0)) for d, way in BLADES.items() for part in ("rotor_main_fast_%s", "slow_%s_01")}      # {bone: (its hub, which way from it its hinges may be)}

    def wheels(self):
        return {}                                 # it stands on its skids

    def drawn(self):
        """The game shows a still blade or, once it is fast, a turning one, which has the blur too; the hub is there always"""
        hub_is_drawn = False
        for shader, vertices, triangles in self.meshes:
            if np.linalg.norm(vertices["place"].mean(axis=0) - self.place["static_rotor1"]) > MOST_AT_ROTOR:
                yield from ((s, "chassis", v, t) for s, _, v, t in self.by_bone([(shader, vertices, triangles)]))
                continue
            is_blur = self.shaders[shader][1] == BLUR_PICTURE
            if is_blur:
                self.shaders[shader][0] = BLUR
            parts = self.by_blade(vertices, triangles)
            if not hub_is_drawn:
                yield shader, "rotor_main_mast", vertices, parts.pop("hub")
            for blade in self.BLADES:
                yield shader, ("rotor_main_fast_%s" if is_blur or hub_is_drawn else "slow_%s_01") % blade, vertices, parts[blade]
            hub_is_drawn = True                   # the original has the same rotor twice, for standing still and for turning

    def by_blade(self, vertices, triangles):
        """{blade, or hub: its triangles}"""
        flat = vertices["place"][triangles][..., :2] - self.place["static_rotor1"][:2]
        names, ways = list(self.BLADES), np.array(list(self.BLADES.values()))
        nearest = (flat.mean(axis=1) @ ways.T).argmax(axis=1)
        is_hub = np.linalg.norm(flat, axis=2).max(axis=1) <= HUB_RADIUS
        return {"hub": triangles[is_hub], **{name: triangles[~is_hub & (nearest == i)] for i, name in enumerate(names)}}

    def places_in_vehicle(self):
        own = self.place
        result = {"ROTOR_MAIN": own["static_rotor1"], "rotor_rear_disc": self.rear_hub(), "seat_dside_f": own["seat_dside_f"], "engine": own["engine"], "exhaust": own["exhaust"], "overheat": own["overheat"], "fuel_tank": own["petroltank"]}
        result.update({"wheel_" + w: own["wheel_" + w] for w in ("lf", "rf", "lr", "rr")})
        return result

    def usual_place(self, name, usual, all_usual):
        """What belongs to a rotor keeps its place beside that rotor's hub"""
        word = name.lower()
        if word.startswith(("rotor_rear", "gearbox")) or "_rr_" in word:
            return self.rear_hub() + (np.array(usual) - all_usual["rotor_rear_disc"][0]) * FULL_LENGTH
        if word.startswith("slow_") and word.endswith(("_frag", "_vfx")):      # a blade's outer half and its tip: solid, so at the toy's own size
            return self.place["static_rotor1"] + np.array([*self.BLADES[word[5]], 0]) * (BLADE_MIDDLE if word.endswith("_frag") else self.BLADE_TO)
        if word.startswith(("rotor_main", "ik_link", "slow_", "lever_rm")):
            return self.place["static_rotor1"] + (np.array(usual) - all_usual["ROTOR_MAIN"][0]) * FULL_LENGTH
        return super().usual_place(name, usual, all_usual)

    def rear_hub(self):
        return self.place["siren1"]

    def add_solids(self, shapes):
        low, high = self.body_box
        left, right = self.box_of("suspension_lf"), self.box_of("suspension_rf")
        shapes.box("chassis", [low[0], -0.5, left[1][2]], high, 0.8)
        shapes.box("chassis", *left, 0.05), shapes.box("chassis", *right, 0.05)
        shapes.box("chassis_dummy", low, high, 0.001), shapes.box("chassis_lowlod", low, high, 0.001)
        shapes.box("tail", [-0.12, low[1], 0.05], [0.12, -0.5, high[2] * 0.8], 0.1)
        hub, tail = self.place["static_rotor1"], self.place["siren1"]

        def around(name, half):                   # where it is seen, not where its bone is
            middle = tail if name.lower().startswith(("rotor_rear", "gearbox")) else hub
            shapes.box(name, middle - half, middle + half, 0.002)

        for name in self.SMALL:
            around(name, np.array([0.03, 0.03, 0.03]))
        for name in self.REAR_BLADES:
            around(name, np.array([0.015, 0.02, 0.06]))
        around("rotor_rear_disc", np.array([0.015, 0.12, 0.12])), around("rotor_main_disc", np.array([0.8, 0.8, 0.015]))
        half = np.array([0.03, 0.03, 0.015])
        for blade, way in self.BLADES.items():
            root, middle, tip = (hub + np.array([*way, 0]) * at for at in (self.BLADE_FROM, BLADE_MIDDLE, self.BLADE_TO))
            for name in ("rotor_main_slow_%s", "rotor_main_fast_%s"):
                shapes.box(name % blade, np.minimum(root, tip) - half, np.maximum(root, tip) + half, 0.002)
            shapes.box("slow_%s_01" % blade, np.minimum(root, middle) - half, np.maximum(root, middle) + half, 0.002)
            shapes.box("slow_%s_01_frag" % blade, np.minimum(middle, tip) - half, np.maximum(middle, tip) + half, 0.002)


class Plane(Flyer):
    """Its propeller, tail, wings and wheels are where they are seen"""
    wheel_radius, tail_radius, wheel_width = 0.09, 0.03, 0.04
    weight_middle = (0.0, 0.12, 0.0)              # at the wings, level with the propeller: a lower one tips it on its nose
    radii = (0.45, 0.51, 0.63)                    # as its size says
    kilos = flying_mass = 3.5
    TURNS_AS = 17.0
    ROTORS = ((0.25, 0.06, 941.0),)               # radius and width of a blade in metres, radians a second: pulls about half of 84 kg, as the helicopter lifts more than itself
    PUSHES_AT = ((0.0, 0.36, 0.0),)               # metres from the weight
    DRAG = 0.0005                                 # theirs have 0.0001 to 0.0009
    FIN_SCALE, FIN_PLACES = 0.63, 0.9 / 5.85      # wings and tail to theirs, unseen: these carry 84 kg from about 18 m/s; and how far they are from the weight
    SURFACES = ("rudder", "elevator_l", "elevator_r")
    solid_parts = {"chassis", *SURFACES, "wheel_lf", "wheel_rf", "wheel_lr", "prop_1", "prop_1_slow", "stabilizer_l", "stabilizer_r", "tail_fin", "aileron_l", "aileron_r", "fuel_tank"}
    turning_parts = {"prop_1_slow", "prop_1_fast", "rudder"}
    turns_with = {"prop_1_slow": ("prop_1", (0, 0, 0)), "prop_1_fast": ("prop_1", (0, 0, 0))}

    def drawn(self):
        """What the original shows of its propeller is a blur alone, which is both, still and turning"""
        for shader, bone, vertices, triangles in self.by_bone(self.meshes):
            if bone != "static_prop":
                yield shader, bone if bone in self.SURFACES else "chassis", vertices, triangles
                continue
            self.shaders[shader][0] = BLUR
            yield shader, "prop_1_slow", vertices, triangles
            yield shader, "prop_1_fast", vertices, triangles

    def seen_places(self):
        """Where the toy has, or would have, what the game moves. The original's plane has no ailerons: ours are at the back of the upper wing, and are not seen"""
        own = self.place
        result = {name: own["static_prop"] for name in ("prop_1", "prop_1_slow", "prop_1_fast")}
        result.update({name: own[name] for name in self.SURFACES})
        result.update({"stabilizer_l": own["elevator_l"], "stabilizer_r": own["elevator_r"], "tail_fin": own["rudder"], "wingtip_1": np.array([-0.83, 0.1, 0.0]), "wingtip_2": np.array([0.83, 0.1, 0.0])})
        result.update({"aileron_l": np.array([-0.5, -0.05, 0.0]), "aileron_r": np.array([0.5, -0.05, 0.0])})
        for wheel, place in (("lf", own["wheel_lf"]), ("rf", own["wheel_rf"]), ("lr", own["wheel_lr"] * [0, 1, 1])):
            result["wheel_" + wheel] = result["wheel_%s_drive" % wheel] = place
        return result

    def places_in_vehicle(self):
        result = self.seen_places()
        result.update({name: self.place[name] for name in ("engine", "overheat", "overheat_2", "seat_dside_f")}, fuel_tank=np.array([0, 0.2, 0.0]))
        return result

    def add_solids(self, shapes):
        low, high = self.body_box
        shapes.box("chassis", [-0.12, low[1], -0.15], [0.12, high[1], high[2]], 0.7)
        shapes.box("chassis", [low[0], -0.05, -0.12], [high[0], 0.3, 0.27], 0.2)      # both wings
        shapes.box("chassis_dummy", low, high, 0.001), shapes.box("chassis_lowlod", low, high, 0.001)
        for name in self.SURFACES:
            shapes.box(name, *self.box_of(name), 0.01)
        seen = {**self.seen_places(), "fuel_tank": self.car_places["fuel_tank"]}
        around = lambda name, half: shapes.box(name, seen[name] - half, seen[name] + half, 0.005)
        for name in ("prop_1", "prop_1_slow"):
            around(name, np.array([0.18, 0.015, 0.18]))
        for name in ("stabilizer_l", "stabilizer_r", "aileron_l", "aileron_r"):
            around(name, np.array([0.12, 0.04, 0.01]))
        around("tail_fin", np.array([0.01, 0.05, 0.08])), around("fuel_tank", np.array([0.05, 0.05, 0.05]))
        for wheel, (radius, width) in self.wheels().items():
            shapes.wheel("wheel_" + wheel, radius, width, 0.01)

    def wheels(self):
        """{wheel: (radius, width)}; they are drawn with the body, as the original does"""
        return {"lf": (self.wheel_radius, self.wheel_width), "rf": (self.wheel_radius, self.wheel_width), "lr": (self.tail_radius, self.wheel_width)}
