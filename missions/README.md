# Missions translated from GTA IV's scripts

`converter/describe_missions.sh` reads all 55 missions from the original's scripts, each into a description, and `converter/translate_missions.sh` makes scripts of them on `stdlib/iv`. A file here says what we want besides. With `adds = true` it goes on top of what was found: `riot.toml`, `demolition_man.toml`, `bombs_away.toml` and `phnom_penh_86.toml`. Without, it is the whole description, as `back_alley_brawl.toml`. `nodes.tsv` has the number of each mission in the story, and in the player's saves. The result holds the original's script: it is made anew by everybody and never published.

| Key | What |
|---|---|
| `script`, `function` | the `.sco`, and where in it the function begins that the mission is in |
| `start`, `end` | its first instruction after the contact's marker, and the first after its clearing up, before the words MISSION FAILED or PASSED: these are the library's |
| `result` | the script's register that says how it ended: 1.0 failed, 2.0 passed |
| `name`, `title`, `reward` | of our script, the label of its title, and dollars |
| `[cast]` | who plays a model of GTA IV's, by its name or its number: `{ who = [...] }` with names of `converter/cast.py` or `{ model, look }`, one for each that the script makes; `{ car = ... }`; or `"in scenes"` for an object that our scenes show |
| `[cutscenes]` | `player`: the role that he has; `set`: the part of the map with its set; `place`: where he waits, in GTA VI's world, if not where the script puts him |
| `[animations]`, `[drives]` | the scene and the role in it, for an animation or a car recording |
| `[[stages]]` | where Retry can begin, the first at `start`. `at`: an instruction that the script comes to once, with the mission still going well. `needs`: what has to be done before that, in order: `[from, to]` is a stretch of the original, a text is a line of our own |
| `[[overrides]]` | `code` in the place of the original `from` ... `to`, or before `from` if there is no `to`; `why` says what for |

Lines of our own are in the language of our scripts, on `stdlib/iv`. `{l4}` and `{own4}` are the original's registers, `{&l4}` is the number of one, `{@4f00}` a place in the original to go to, `"LAW2_6"` the number of a text,
and `wait;` lets a frame pass. What is said in play needs a row in `converter/scene_talk.py`. To find places, `converter/iv_script.py` shows the script as text.

What is still missing is listed by the translator, all at once: natives that `stdlib/iv` does not have, parts, scenes, lines, icons, weapons and colours. A native that does nothing on purpose is in `stdlib/iv/no_effect.tsv`, with the reason.
