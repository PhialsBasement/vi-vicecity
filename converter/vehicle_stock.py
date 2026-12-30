"""Takes the files of GTA VI that a new vehicle starts from out of the game: the lists of all vehicles, what joins their models, who sits where, and how they drive.

usage: vehicle_stock.py OUT
"""
import os
import sys

import build_vehicle_clone as openvi
import rpf9_fs

import new_car_seats
import own_handling

VEHICLES = "levels/levels/americas/vehicles"
CARS, FLYERS = "vehicles_cars_sedan", "vehicles_flyers"      # an archive, and in it the file of that name, which joins its vehicles' models


def main(out):
    browser = rpf9_fs.Browser()
    os.makedirs(out, exist_ok=True)
    handling = browser.resolve("data/data/vehiclehandling")
    files = {"index.bin": openvi.member(browser, openvi.VEHICLE_METADATA, openvi.INDEX_NAME)[0],
             "common.bin": openvi.member(browser, openvi.VEHICLE_METADATA, "common_vehicle")[0],
             "class.bin": openvi.member(browser, VEHICLES + "/" + CARS, CARS)[0],
             "class_flyers.bin": openvi.member(browser, VEHICLES + "/" + FLYERS, FLYERS)[0],
             "sitting_rules.bin": openvi.member(browser, new_car_seats.RULES_ARCHIVE, new_car_seats.RULES_FILE)[0],
             own_handling.STOCK: handling.archive.read(handling.entry)}
    for name, data in files.items():
        with open(os.path.join(out, name), "wb") as f:
            f.write(data)
        print("%s: %d bytes" % (name, len(data)))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(sys.argv[1])
