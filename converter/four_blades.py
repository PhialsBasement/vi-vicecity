"""Puts how GTA VI's four-bladed helicopters have their main rotor in the place of what all its helicopters have.

usage: four_blades.py HELICOPTERS FOUR_BLADED      both from vehicle_model_laws.py; changes HELICOPTERS
"""
import re
import sys

from vehicle_model_laws import read_json, write_json

OF_THE_ROTOR = re.compile(r"^(rotor_main|slow_[nesw]_|ik_link_pitch_[nesw]_rm|ik_link_(act|antidrive)|lever_rm)", re.I)
FILES = ("laws", "laws2", "places")


def main(folder, four_folder):
    laws, laws2, places = (read_json(folder, name) for name in FILES)
    four, four2, four_places = (read_json(four_folder, name) for name in FILES)
    for table in (laws["bones"], laws["groups"], places["place"], places["turn"]):
        for name in filter(OF_THE_ROTOR.match, list(table)):
            del table[name]
    added = [name for name, (*_, count) in four["bones"].items() if OF_THE_ROTOR.match(name) and count == four["cars"]]
    for name in added:
        laws["bones"][name] = [*four["bones"][name][:3], laws["cars"]]
        places["place"][name], places["turn"][name] = [four_places["place"][name][0], places["cars"]], four_places["turn"][name]
    for name in filter(OF_THE_ROTOR.match, four["groups"]):
        laws["groups"][name], laws2["shapes"][name], laws2["marks"][name] = four["groups"][name], four2["shapes"][name], four2["marks"][name]
    for name, content in zip(FILES, (laws, laws2, places)):
        write_json(folder, name, content)
    print("%d bones of the main rotor" % len(added))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
