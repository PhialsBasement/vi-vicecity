"""The time of day that a mission needs. GTA IV's missions set the clock for their opening scene. Most give back the player's own time afterwards, out of a variable; what gives it back needs no
time. The others are played in the time that they set.
"""
from property_sales import calls


def needed(reader, about):
    """(hour, minute) that the mission begins with, or None"""
    times = [values for name, values, _ in calls(reader, about["start"], about["end"]) if name == "FORWARD_TO_TIME_OF_DAY"]
    gives_back = any(len(values) != 2 for values in times)      # what comes out of a variable is no plain value
    return tuple(times[0]) if times and not gives_back else None
