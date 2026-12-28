"""Whether people get models that fit their side. usage: test_sides.py"""
import sys

from describe_mission import Description
from iv_code import Seen, Value, whole
from lookalikes import NO_GANG, lookalike

HATES, PLAYERS_GROUP, OTHER_GROUP = 5, 0, 5
JAMAICAN = "m_m_gjam_hi_01"                   # a gang's man in GTA IV
JAMAICANS_GANG = "g_m_m_fap_02"
ATTACKER, DRIVER, FRIEND = 10, 11, 12         # registers


def expect(title, got, wanted):
    if got != wanted:
        sys.exit("FAILED: %s: expected %s, got %s" % (title, wanted, got))
    print("ok    " + title)


def enemies(*calls):
    """What a mission with these calls has as models of enemies"""
    seen = Seen()
    for name, *given in calls:
        seen.call(name, given)
    mission = Description.__new__(Description)
    mission.seen = seen
    return mission.enemies()


def made(register):
    return ("CREATE_CHAR", whole(1), whole(JAMAICAN_NUMBER), whole(0), whole(0), whole(0), whole(register), whole(1))


def in_register(register):
    return Value("int", "r%d" % register, register=register)


JAMAICAN_NUMBER = 1234                        # any number: which model it is does not matter here
HATES_PLAYER = ("SET_CHAR_RELATIONSHIP", in_register(ATTACKER), whole(HATES), whole(PLAYERS_GROUP))
IS_FRIEND = ("SET_CHAR_RELATIONSHIP_GROUP", in_register(FRIEND), whole(PLAYERS_GROUP))

expect("who hates the player is an enemy", enemies(made(ATTACKER), HATES_PLAYER), {JAMAICAN_NUMBER})
expect("so is one of the same model whom the script gives no side", enemies(made(ATTACKER), made(DRIVER), HATES_PLAYER), {JAMAICAN_NUMBER})
expect("a model that a friend has too is no enemy's", enemies(made(ATTACKER), made(FRIEND), HATES_PLAYER, IS_FRIEND), set())
expect("who has no side is no enemy", enemies(made(DRIVER)), set())
expect("an enemy is of the gang", lookalike(JAMAICAN, JAMAICAN_NUMBER, is_enemy=True)[0], JAMAICANS_GANG)
expect("a friend is of no gang", lookalike(JAMAICAN, JAMAICAN_NUMBER)[0], NO_GANG[JAMAICANS_GANG])
