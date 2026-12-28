"""Writes the records of the game's own cars again with record_file.py, and reads them with OpenVI: the same tree has to come out.

usage: test_record_file.py RECORDS.json      RECORDS: the layouts, as new_car_records.py takes them; needs the installed game, which OpenVI finds
"""
import json
import sys

import build_vehicle_clone as openvi
import rpf9_fs
from psolib_path import ParsedResource
from record_file import Layouts, RecordFile

LEAST_WRITTEN = 300                               # of the game's 327 cars; a few have maps, which our cars do not
CAR, SURFACES, VOLUME = "0xe59aa857", "0xf14244fd", "0x9db7742e"


def same(a, b):
    """Floats are rounded by the reader, so two that differ in the last place are the same"""
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(map(same, a, b))
    if isinstance(a, float) and isinstance(b, float):
        return a == b or a != a and b != b or abs(a - b) <= 1.1e-4 * max(1, abs(a))
    return a == b


def where(a, b, path=""):
    """The first place where two trees differ"""
    if isinstance(a, dict) and isinstance(b, dict) and a.keys() == b.keys():
        return next(where(a[k], b[k], path + "/" + k) for k in a if not same(a[k], b[k]))
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return next(where(x, y, path + "[%d]" % i) for i, (x, y) in enumerate(zip(a, b)) if not same(x, y))
    return path, str(a)[:80], str(b)[:80]


def main(path):
    with open(path, encoding="utf-8") as f:
        given = json.load(f)
    layouts, browser = Layouts(given["forms"], given["enums"]), rpf9_fs.Browser()
    written, different, refused = {CAR: 0, SURFACES: 0, VOLUME: 0}, [], {}
    for name, _ in browser.children(browser.resolve(openvi.VEHICLE_METADATA)):
        member = browser.resolve(openvi.VEHICLE_METADATA + "/" + name)
        data = member.archive.read(member.entry)
        if data[16:20] != b"0DRP":
            continue
        tree = ParsedResource(data, {}, len(data)).root()
        kind = next((r["_type"] for r in tree.get("0xb411fa7e", []) if isinstance(r, dict) and r["_type"] in written), None)
        if not kind:
            continue
        try:
            again = RecordFile(layouts).write(tree)
        except (ValueError, KeyError) as problem:
            refused[str(problem)[:60]] = refused.get(str(problem)[:60], 0) + 1
            continue
        written[kind] += 1
        back = ParsedResource(again, {}, len(again)).root()
        if not same(tree, back):
            different.append((name, where(tree, back)))
    print("written and read back:", written, "not written:", refused, "different:", different[:5], len(different))
    return bool(different) or min(written.values()) < LEAST_WRITTEN


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    raise SystemExit(main(sys.argv[1]))
