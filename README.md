# Vice City in GTA VI

A total conversion of GTA VI (Xbox build 1.0.2.1, under PengVIn): the city of the mod Vice City NextGen Edition in place of Rockstar's story, with its cutscenes and its missions.
This repository has the tools and the scripts that make it, and **no file of either game**. You build it from your own copies of both.

| Part | State |
|---|---|
| City: models, collision, doors, lights, water, roads, traffic, police, pedestrians | seen in the game |
| Map and minimap, GPS, parked cars, New Game, saving and loading, death and arrest | seen in the game |
| An Old Friend, The Party, Back Alley Brawl and Demolition Man, with their cutscenes | played in the game |
| The rest of the story's 55 missions, in one graph with what follows what | converted and in the pack; not all of them played yet, so expect faults |
| Ammu-Nation, Tommy's clothes, safe houses and businesses for sale | in the pack |
| Vehicles written from nothing: two limousines, the RC helicopter and plane | the limousines and the helicopter seen in the game |
| Faces | do not move |

## Build it

You need:
- **GTA VI**, Xbox build 1.0.2.1: the folder with `game_scarlett_master.exe`.
- **Vice City NextGen Edition**, installed: the folder with `GTAIV.exe`.
- **Linux** with git, gcc, make, [Rust by rustup](https://rustup.rs), Python 3.11 or newer, ffmpeg, OpenSSL, zlib, Capstone and curl, the last four with their headers; and about 25 GB of room.
- PengVIn to play it: `rad:z2K8fticzSEZb5PF9YDFk2GHY3V3b` on [Radicle](https://radicle.xyz). Its source is not needed to build.

```
git clone https://github.com/PhialsBasement/vi-vicecity
cd vi-vicecity
pip install -r requirements.txt
VICE_CITY=/path/to/vice-city GTA_VI=/path/to/gta-vi ./build_all.sh OUT
```

The first time, it gets [vi-interiors-vicecity](https://github.com/PhialsBasement/vi-interiors-vicecity) and [OpenVI](https://github.com/PhialsBasement/OpenVI) beside this folder, and asks before it looks for the
keys in your copy of the game. Both games are only read. It stops at the first check that fails, and says which.

Then, with the game closed:
1. Copy what is in `OUT/game` into GTA VI's folder.
2. Copy what is in `OUT/mods` into the mods folder that is set in PengVIn's launcher.
3. In the launcher, on the Mods tab, switch `addon-packs` on, and start a New Game.

To take it out again, delete the four `vicecity*` folders from the game's `pack` folder: the normal game is back.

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
| Missions of your own | `stdlib/README.md`, `stdlib/example.scr`, `vc_the_party.scr`, `vc_back_alley_brawl.scr` | The mission graph |
| Missions out of GTA IV's compiled scripts | `missions/README.md`, `describe_mission.py`, `translate_mission.py`, `stdlib/iv/` | Missions translated from GTA IV's scripts |
| Vehicles of your own | `build_vehicles.sh`, `new_car.py`, `new_car_records.py`, `own_handling.py` | 28 December |

`test_*.py` beside each says what has to be true of the result, and is often the quickest way to see how something works.

What stood in the way of this map, and will in that of others: no zone, so nobody appears; road nodes without spots; the player dying a minute outside of Leonida (the loader mod turns that rule off); the sea, which is
everywhere around Leonida and has to be cut out where your land is.

## What is where

| | |
|---|---|
| `build_all.sh` | everything, from the two games to the packs |
| `converter/` | the city (`build_city.sh`), the cutscenes, voices and texts (`build_scenes.sh`), the vehicles (`build_vehicles.sh`) and the missions (`unpack_missions.sh`, `describe_missions.sh`, `translate_missions.sh`) |
| `vicecity.scr`, `game/` | the main script. The game runs it where it would run `Story000`; the loader mod names it when the pack is there |
| `stdlib/` | what all scripts of the pack share, with a README on how to make a mission |
| `vc_*.scr` | two missions written by hand; the build takes the translated Back Alley Brawl in place of the one here |
| `missions/` | what we want on top of the original in some missions; the build puts the translated ones here |
| `port/` | makes `game/services.scr`, what `Story000` did for the game besides its story, out of your own copy; and the simulator that plays our scripts without the game |

`game/services.scr`, `game/parked_spots.scr`, `game/missions.scr` and `missions/*.scr` are made from the games' files when you build. They are not in this repository: do not publish them, nor `OUT`.

## License

GPL-3.0, see `LICENSE`. The scripts are in the language of OpenVI's compiler `scrcc`; archives are written by [vicerpf](https://github.com/0x000NULL/vicerpf). Grand Theft Auto, its files and its characters are Rockstar
Games'; Vice City NextGen Edition is its authors'. This project belongs to neither.
