"""The parked cars, on a made-up .wpl with one placement and one spot. usage: python3 test_parked_cars.py"""
import math
import os
import struct
import tempfile
import unittest

import parked_cars

SLOT = 0x12345678                        # any car
CITY_NORTH, CITY_LOWER = 15200.0, 0.7    # metres that Vice City is moved in GTA VI's world
WHEELS_TO_ORIGIN = 0.50                  # metres, of the made-up stand-in


def wpl_with_one_spot(facing_x, facing_y, spots_told=1):
    header = [0] * parked_cars.WPL_HEADER
    header[0], header[parked_cars.PLACEMENTS_FIELD], header[parked_cars.SPOTS_FIELD] = parked_cars.WPL_VERSION, 1, spots_told
    spot = struct.pack('<6fI4iI2I', 10.0, 20.0, 5.0, facing_x, facing_y, 0.0, SLOT, -1, -1, -1, -1, 0, 0, 0)
    data = struct.pack('<%dI' % len(header), *header) + bytes(parked_cars.PLACEMENT) + spot[:parked_cars.SPOT]
    file = tempfile.NamedTemporaryFile(suffix='.wpl', delete=False)
    with file:
        file.write(data)
    return file.name


def spots_of(path):
    try:
        return parked_cars.read_spots(path)
    finally:
        os.unlink(path)


class ParkedCars(unittest.TestCase):
    def test_spot_is_moved_with_the_city(self):
        spot, = spots_of(wpl_with_one_spot(0.0, 1.0))
        for found, expected in zip(spot.position, (10.0, 20.0 + CITY_NORTH, 5.0 - CITY_LOWER)):
            self.assertAlmostEqual(found, expected, places=3)

    def test_heading_is_0_to_the_north_and_a_quarter_turn_to_the_west(self):
        north, = spots_of(wpl_with_one_spot(0.0, 1.0))
        west, = spots_of(wpl_with_one_spot(-1.0, 0.0))
        self.assertAlmostEqual(north.heading, 0.0)
        self.assertAlmostEqual(west.heading, math.pi / 2)

    def test_file_that_ends_before_its_spots_is_refused(self):
        with self.assertRaises(ValueError):
            spots_of(wpl_with_one_spot(0.0, 1.0, spots_told=2))

    def test_car_stands_on_its_wheels(self):
        ground = 7.0
        spot = parked_cars.Spot((0.0, 0.0, ground + parked_cars.OVER_GROUND), 0.0, SLOT)
        stand_in = parked_cars.StandIn('any', 'primo', WHEELS_TO_ORIGIN, 'BASE')
        line, = parked_cars.lines_of([spot], {SLOT: stand_in}, {'primo': {'BASE': [1]}})
        self.assertAlmostEqual(float(line.split(',')[3]), ground + WHEELS_TO_ORIGIN, places=2)

    def test_only_what_has_doors_is_locked(self):
        spot = parked_cars.Spot((0.0, 0.0, 0.0), 0.0, SLOT)
        for model, has_doors in (('primo', '1'), ('sanchez', '0'), ('squalo', '0')):
            stand_in = parked_cars.StandIn('any', model, WHEELS_TO_ORIGIN, 'BASE')
            line, = parked_cars.lines_of([spot], {SLOT: stand_in}, {model: {'BASE': [1]}})
            self.assertEqual(line.split(', ')[-1], has_doors + ');', model)

    def test_taxi_never_gets_the_look_of_a_plain_car(self):
        plain, taxi = 0xA, 0xB
        stand_in = parked_cars.StandIn('Taxi', 'stanierg2', WHEELS_TO_ORIGIN, 'TAXI')
        self.assertEqual(parked_cars.looks_of(stand_in, {'BASE': [plain], 'TAXI': [taxi]}), [taxi])

    def test_police_car_without_a_police_look_is_refused(self):
        stand_in = parked_cars.StandIn('Police', 'primo', WHEELS_TO_ORIGIN, 'POLICE')
        with self.assertRaises(ValueError):
            parked_cars.looks_of(stand_in, {'BASE': [0xA], 'POLICE': []})


if __name__ == '__main__':
    unittest.main()
