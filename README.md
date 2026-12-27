# Vice City in GTA VI

A total conversion of GTA VI (Xbox build 1.0.2.1, under PengVIn): the city of the mod Vice City NextGen Edition in place of Rockstar's story, with its cutscenes and its missions.
This repository has the tools and the scripts that make it, and **no file of either game**. You build it from your own copies of both.

| Part | State |
|---|---|
| City: models, collision, doors, lights, water, roads, traffic, police, pedestrians | seen in the game |
| Map and minimap, GPS, parked cars, New Game, saving and loading, death | seen in the game |
| Missions An Old Friend and The Party, with their cutscenes | played in the game |
| The rest of the story | not begun |
| Faces | do not move |

## Build it

You need:
- GTA VI's folder, with `game_scarlett_master.exe`, and Vice City NextGen's, with `GTAIV.exe`. Both are only read.
- [vi-interiors-vicecity](https://github.com/PhialsBasement/vi-interiors-vicecity) beside this folder and called `vi-interiors`: it is vi-interiors with the loader mod that this needs, and private as long as this is.
  `git clone https://github.com/PhialsBasement/vi-interiors-vicecity vi-interiors`. Set it up with its own `./setup.sh GTA_VI_FOLDER`. That gets OpenVI, and finds the keys in your copy of the game.
- Linux with gcc, make, Rust, Python, ffmpeg, OpenSSL, zlib and Capstone; `pip install -r OpenVI/requirements.txt`; about 16 GB of room.

```
./build_all.sh VICE_CITY_FOLDER OUT
```

It stops at the first check that fails. Then, with the game closed, copy what is in `OUT/game` into GTA VI's folder, and what is in `OUT/mods` into PengVIn's mods folder.

The loader mod is a program of its own, in vi-interiors' `loader-mod`, and needs PengVIn's source to build: `PENGVIN=its folder ./build_all.sh ...`, with that folder beside vi-interiors. Without it `OUT/mods`
has only the mod's data files, and you need the mod's `addon-packs.so` from somebody who has built the same version.

To take it out again, delete the three `vicecity*` folders from the game's `pack` folder: the normal game is back.

## How it is done, for your own map

`NOTES.md` has the formats and every finding, with the addresses in the game. The programs say at their top what they read, write and take for granted. Where to look:

| You want | Read | In `NOTES.md` |
|---|---|---|
| **Traffic** | `converter/convert_roads.py`: road nodes, one file for each tile of 512 m, and the *spots*, the only places where the game makes cars | Traffic: Roads, Spots |
| Junctions, who gives way, traffic lights | `road_junctions.py`, `map_signals.py`, `plan_junctions.py` | Traffic: Junctions, Right of way, Traffic lights |
| Police and GPS that find their way | `plan_graph.py`: the graph of all junctions; the loader mod's `graph.rs` puts it in the game's | Traffic: The graph |
| Anybody at all, on foot or in cars | `build_zones.py`: a place in no zone gets no traffic, no people and no police | Traffic: A zone, Police |
| People on the pavements, and where they can walk | `convert_pavements.py`, `convert_navmesh.py` | the log, 26 December |
| Models, textures, collision | `convert_models.c`, `convert_textures.c`, `convert_collision.c`, and the `vi_*` files that write GTA VI's formats | What it writes |
| Lights, neon, windows by night | `map_lights.py`, `iv_glow.c` | What it writes |
| Water and ground heights | `plan_water.py`, `ground_tiles.py` | What it writes |
| The map and the minimap | `convert_minimap.py`, `vi_map_tile.py`, `build_blips.py` | The map and the minimap |
| Cutscenes with your own animations | `vi_actor.py`, `build_scene_pack.py`, and OpenVI's `rpf9_animscene_write.py` | The opening |
| Missions | `stdlib/README.md`, `stdlib/example.scr`, `vc_the_party.scr`, `vc_back_alley_brawl.scr` | The mission graph |

`test_*.py` beside each says what has to be true of the result, and is often the quickest way to see how something works.

What stood in the way of this map, and will in that of others: no zone, so nobody appears; road nodes without spots; the player dying a minute outside of Leonida (the loader mod turns that rule off); the sea, which is
everywhere around Leonida and has to be cut out where your land is.

## What is where

| | |
|---|---|
| `build_all.sh` | everything, from the two games to the packs |
| `converter/` | the city (`build_city.sh`) and the cutscenes (`build_scenes.sh`) |
| `vicecity.scr`, `game/` | the main script. The game runs it where it would run `Story000`; the loader mod names it when the pack is there |
| `stdlib/` | what all scripts of the pack share, with a README on how to make a mission |
| `vc_*.scr` | the missions, one file each |
| `port/` | makes `game/services.scr`, what `Story000` did for the game besides its story, out of your own copy; and the simulator that plays our scripts without the game |

`game/services.scr` and `game/parked_spots.scr` are made from the games' files when you build. They are not in this repository: do not publish them, nor the packs.

## License

GPL-3.0, see `LICENSE`. The scripts are in the language of OpenVI's compiler `scrcc`; archives are written by [vicerpf](https://github.com/0x000NULL/vicerpf). Grand Theft Auto, its files and its characters are Rockstar
Games'; Vice City NextGen Edition is its authors'. This project belongs to neither.
