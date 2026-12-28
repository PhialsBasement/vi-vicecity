# What every script of the pack shares

A mission is one file beside `vicecity.scr` and includes one line: `include "stdlib/mission.scr";`. `example.scr` is a whole one, in 60 lines. The mission gives:

| Function | What |
|---|---|
| `mission_hash()` | joaat of the script's name |
| `mission_title()` | label of its title, in `vcint` |
| `mission_reward()` | dollars, any amount from 0 to 999,999,999 |
| `first_stage()`, `mission_stages()` | numbers of its stages, in a `stage_list(count)`; each is a checkpoint for Retry |
| `make_stage(number)` | the stage of a number, a class based on `MissionStage` |
| `at_mission_end(mission)` | what is its own as it ends: a help text, or the player's place after a Retry. May be empty |

It ends with `finish_mission(mission)` or `fail_mission(mission, reason)`. The library does the rest of a passed mission as Vice City's scripts do: the tune, MISSION PASSED and the reward for 4 s, the
money, then the next mission is offered. `load_mission_end()` some seconds before, so that nothing has to be waited for.

| File | What is in it |
|---|---|
| `mission.scr` | Rockstar's mission class with its failure screen and Retry; `pay`; includes all others |
| `stages.scr` | `MissionStage`: parts of a stage, black screens, cameras; the last stage of every mission |
| `passed.scr` | the screen at a mission's end |
| `common.scr` | places, help texts, titles, objectives on the map |
| `scenes.scr` | cutscenes, with their set, clock and weather |
| `pickups.scr` | a thing that floats, turns and has a pink border, to be picked up |
| `arrows.scr` | an arrow over a car or a person that the player is to go to |
| `world.scr` | the clock, the weather, traffic, black screens |
| `cameras.scr` | cameras that stand, cut and move |
| `numbers.scr` | distances and angles |
| `talk.scr` | lines said in play |
| `phone.scr` | a call on the player's phone: it rings, he answers, declines or hangs up |
| `actors.scr` | people (`make_person_later`, always with a look by name), cars (`make_car_later`) and cameras |
| `companion.scr` | somebody who comes along |
| `riders.scr` | somebody gets into a seat of a car, and stays there |
| `cars.scr` | a car's doors, engine, paint, and blowing it up |
| `police.scr` | the player's stars |
| `clothes.scr` | what Tommy wears |
| `money.scr` | how much the player has, and paying |
| `shop.scr` | a shop: a seller, a marker, goods to look at and buy |
| `weapons.scr` | giving weapons to anybody, and drawing them |
| `buttons.scr` | choosing with four buttons |
| `wardrobe.scr` | changing into an outfit that the player has |
| `bed.scr` | sleeping and saving |
| `gunwheel.scr` | every gun that the player owns on the weapon wheel, away from his car too |
| `owned_guns.scr` | which guns are the player's for good, and losing the others |
| `iv/` | GTA IV's natives on all of this, for missions that `converter/translate_mission.py` makes of GTA IV's own scripts (`missions/README.md`); `iv/no_effect.tsv` lists those that do nothing, and why |

`game/` is the main script's own. The main script includes `common`, `scenes`, `actors` and `clothes` one by one.
Rockstar's class can tick a stage twice in a frame: draw by `GET_FRAME_COUNT`, count by the clock.
