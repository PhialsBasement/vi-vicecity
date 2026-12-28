"""The numbers that the original's scripts share: each contact, business and job keeps in one how far its story is. A Step is such a number and what it has got to."""
from collections import namedtuple

from iv_code import LOAD, SHARED, STORE
from iv_flow import number_at
from iv_script import BINARY

BUSY = 10                                         # the shared number that says that a mission, a call or a sale is on

Step = namedtuple("Step", "register value")


def stores(reader, begin, end):
    """[(place, Step)]: shared numbers that get a plain value"""
    found, ops = [], reader.list
    for k in range(3, len(ops)):
        at, op = ops[k]
        if begin <= at < end and op == STORE and ops[k - 1][1] == SHARED:
            register, value = (number_at(reader.script, ops[k - n][0]) for n in (2, 3))
            if register not in (None, BUSY) and value:
                found.append((at, Step(register, value)))
    return found


def tests(reader, begin, end):
    """[(shared number, sign, value)] that the script compares"""
    found, ops, last = [], reader.list, None
    for k in range(1, len(ops)):
        at, op = ops[k]
        if not begin <= at < end:
            continue
        if op == LOAD and ops[k - 1][1] == SHARED:
            last = number_at(reader.script, ops[k - 2][0])
        if op in BINARY and last is not None:
            value = number_at(reader.script, ops[k - 1][0])
            if last != BUSY and value is not None:
                found.append((last, BINARY[op], value))
            last = None
    return found
