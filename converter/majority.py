"""One record out of many of the same kind: in each field the value that most of them have, and nothing where each has its own."""
import collections
import json

from rpf9_namehash import name_hash
from rpf9_rename import joaat

SELF, SELF64, FULL_LIST = "OWN", "OWN64", 256
TIERS = ("", "_mid", "_hi")


def own(value, name):
    """The record with words in place of the numbers of the vehicle's own name"""
    text = json.dumps(value)
    words = [(hex(int.from_bytes(name_hash(name + tier), "little")), SELF64 + tier) for tier in TIERS] + [(hex(joaat(name)), SELF)]
    for number, word in words:
        text = text.replace('"%s"' % number, '"%s"' % word)
    return json.loads(text)


def is_record(value):
    return isinstance(value, dict) and "_type" in value


def nothing(value):
    if isinstance(value, list):
        return [0.0] * len(value) if value and all(isinstance(v, float) for v in value) else []
    return "0x0" if isinstance(value, str) and value.startswith("0x") else type(value)()


class Majority:
    """`few`: what fewer vehicles have is theirs alone, and is not taken"""

    def __init__(self, few):
        self.few = few

    def value(self, values, everyone):
        """The most common of `values` that enough of all the vehicles have, else the most common of all the vehicles'"""
        of_all = collections.Counter(json.dumps(v) for v in everyone)
        enough = collections.Counter(text for text in (json.dumps(v) for v in values) if of_all[text] >= self.few)
        text, count = (enough or of_all).most_common(1)[0]
        is_shared = enough or count >= self.few or len(everyone) <= self.few
        return json.loads(text) if is_shared else nothing(json.loads(text))

    def item(self, values, everyone):
        return self.record(values, everyone) if is_record(values[0]) else self.value(values, everyone)

    def field(self, values, everyone):
        if all(is_record(v) for v in everyone) and len({v["_type"] for v in everyone}) == 1:
            return self.record(values, everyone)
        if all(isinstance(v, list) and len(v) == 1 and is_record(v[0]) for v in everyone):
            return [self.record([v[0] for v in values], [v[0] for v in everyone])]
        if all(isinstance(v, list) and len(v) == FULL_LIST for v in values):
            full = [v for v in everyone if len(v) == FULL_LIST]
            return [self.item([v[i] for v in values], [v[i] for v in full]) for i in range(FULL_LIST)]
        return self.value(values, everyone)

    def record(self, rows, everyone=None):
        """`rows`: of the vehicles most like ours; `everyone`: of all"""
        everyone = everyone or rows
        return {key: self.field([r[key] for r in rows if key in r], [r[key] for r in everyone if key in r]) for key in rows[0]}
