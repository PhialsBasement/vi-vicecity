"""The vehicles that are written anew: which kind each is, whose way of driving or flying it has (the one thing that is one vehicle's of the game's), and by which rule one sits in it."""
import os
from dataclasses import dataclass

from original_car import Original
from original_flyer import Helicopter, Plane


@dataclass
class Vehicle:
    kind: type                                    # reads the original
    handling: str                                 # a name in the game's data/vehiclehandling, or in ours
    sitting: str                                  # of new_car_seats.RULES
    handling_laws: str = ""                       # what the handlings of its kind have alike: `handling` is then one of our own, by own_handling.py

    def open(self, dump, fragment):
        return self.kind(dump, fragment) if self.kind is Original else self.kind(dump, fragment, os.path.splitext(os.path.basename(fragment))[0])


LIMOUSINE = Vehicle(Original, "emperor", "vc_limousine/seats")
VEHICLES = {"vcstretch": LIMOUSINE, "vclovecar": LIMOUSINE, "vcrcheli": Vehicle(Helicopter, "vc_rc_heli", "vc_rc_heli/seats", "helicopter_handling.json"), "vcrcplane": Vehicle(Plane, "vc_rc_plane", "vc_rc_plane/seats", "plane_handling.json")}
