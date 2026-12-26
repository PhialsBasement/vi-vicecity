# A story of our own, in place of the game's

The game runs `vicecity` where it would run `Story000`, which never starts. The loader mod of vi-interiors (`loader-mod/src/story.rs`) names our
script when the `vicecity` pack is in the game's `pack` folder. Take the pack out for the normal game.

`vicecity.scr` is ours. What `Story000` did for the game besides its story is in `game/services.scr`, which `port/port.py` makes from your own copy of
the game's script; it is not in this repository, and neither are any files of either game. `converter/` makes the city's map from GTA IV's Vice City
NextGen, `NOTES.md` has all formats and the log.
`build.sh OUT` compiles, checks and packs it: `OUT/pack/vicecity`.

| Part | State |
|---|---|
| City: models, collision, doors, lights, roads, traffic, police, pedestrians | seen in the game |
| New Game, map, phone, saving and loading, death | seen in the game |
| First mission and its cutscene | not begun |
