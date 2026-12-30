# Living notes: Vice City in GTA VI

What is true now, what was tried, and what is next. Change a line when it stops being true; add to the log at the end.
A fact says how it is known: **seen** (in the game), **checked** (by a tool or in files), **read** (in code or notes), or **guess**.

## Goal

A total conversion: Vice City NextGen (built on GTA IV) in GTA VI, Xbox build 1.0.2.1 under PengVIn. Our own story script, the whole map, its
cutscenes, characters and missions. No copy of `Story000`, no stock file replaced, nothing for the player to set up but the pack.

## Decisions

| Decision | Why |
|---|---|
| Our main script is our own source. What `Story000` does besides its story is ported to it, function by function (`port/README.md`) | the owner's: everything but the story, rewritten as source instead of its code carried over |
| Packs are made and mounted the way vi-interiors does it | the game then loads them itself |
| The whole map goes through one converter, not one district | the owner's |
| Vice City goes in the sea beside Leonida first, Leonida goes later | our default, the owner has not chosen: a working map to compare with |
| Map before cutscenes | the scenes play in its places |
| No file of either game, and nothing built from one, is published | build on the computer that plays |

## State

| Part | State |
|---|---|
| Our script as main script, markers, New Game | seen, 25 December 2026 |
| Rockstar's services: stars up to six, Tab menu, map, phone; New Game with them | seen by the owner, 26 December 2026 |
| Rockstar's services: death and arrest, shops, saving and loading a Vice City save | ported, not each confirmed |
| Saves of our own | to do: it autosaves into Rockstar's story slot, and a loaded Rockstar save brings its place and progress |
| Map converter | writes the whole city as the pack `vicecity_map`: textured, lit, ground to stand on: seen 26 December 2026 |
| Cutscenes, missions, vehicles | converted, all 55 missions in one story; which were played is in README.md |
| The build | `build_all.sh` makes all of it from the two games alone, since 30 December 2026 |

## The source: Vice City NextGen

- Game: the folder of Vice City NextGen Edition. Read only.
- Archives are IMG version 3 with a scrambled table: AES-256-ECB, 16 times over; the key is in its `GTAIV.exe` at 0xbe7540 (checked).
- Map (checked): 38 archives, 2.3 GB: 4,133 `wdr` models, 835 `wtd` texture files, 110 `wbn` + 38 `wbd` collision, 94 `wft`, 31 `wpl` in archives and 26 beside them.
- Placements (checked): 11,898 of 3,760 models, from (-1720, -1842, -189) to (1716, 2247, 449): 3.4 by 4.1 km.
- `wpl` version 3: header 0x44 bytes, u32 +4 = instances; an instance is 0x30 bytes: position f32 x3 +0, rotation quaternion +0xC, model name hash +0x1C.
- Cutscenes (checked): `pc/anim/cuts.img`, 71 scenes: a text `.cut` (cast, subtitles with times, offset, camera) and a `.wad` of animations. `law_1a`: 9 animations, 86.4 s at 30 a second.
- Voices: `pc/audio/Sfx/cutscenes.rpf`. Not opened.

## The target: GTA VI

- Format notes: `rpf9-toolset-private/research/packs/README.md`. Story start, New Game, links: `rpf9-toolset-private/research/story/loop/README.md`.
- Geometry (read in miami-car-importer, agrees with our notes): a vertex buffer and a meshlet buffer; a meshlet has at most 128 vertices and 128
  triangles, a geometry at most 65,535 vertices and 2,047 meshlets. Positions are packed in 64 bits, normal and tangent in 32.
- No buffer may cross the end of the block's largest 64 KiB multiple.
- When New Game loads a pack's script again, the game has lost its list of libraries (seen in the log, 0 of 5). The loader mod writes it back.

## The converter

In `converter/`: `unpack.sh GAME OUT` takes the map's files out; `iv_model.c` and `iv_texture.c` read them; the `census` tools check that over all.

Models (checked over all 4,132, none unread): 18,150 meshes, 11.1 million triangles, 16.4 million vertices, all with normals and texture
coordinates; 99.96% of the triangles face as their normals say. 283 meshes have vertices outside of their model's own box (not looked into).
Their materials are 14 kinds: gta_default 11,727, gta_spec 1,834, gta_normal_spec 1,287, gta_normal 1,115, gta_emissive 821,
gta_cutout_fence 597, gta_trees 594, gta_glass 114, and 6 rare ones.

Textures (checked): 13,338 of 6,572 names, 1.4 GB: DXT1 11,977, DXT5 1,120, DXT3 239, BGRA8 2. The models ask for 6,238 names; 19 are in no
dictionary of the map (`script_rt`, `spec`, ...). One name can be several textures: a model's own dictionary, from its IDE line, decides.

Collision (checked over all 147 files): 710 solids, 352 of them by model (`wbd`, moves with the model), the rest pieces of the map in world
coordinates (`wbn`); 1.9 million triangles, 99.96% along the direction the file gives. Type byte +4: 10 and 4 meshes, 12 a composite, 3 a box
(one, skipped). A face's material is a line of `common/data/materials/materials.dat`.

City (checked, `iv_city` writes `city.tsv`): 4,206 definitions; of 11,898 placements 2 have no definition and 1 no texture file. 2,996 have a
low-detail stand-in, by index in the area's main `wpl`. 7 are interiors (`mlo`), whose insides are in the `ide`: not read yet.
**A placement's rotation is stored inverted**: turned the other way, twice as many vertices land on the map's collision (93,293 to 41,690 of 498,288).

### What it writes

`converter/build_city.sh` does all of it. Checked by reading the pack back with vicerpf (other people's code) and with our own check scripts.

| Part | Form | Checked |
|---|---|---|
| Models | 2,659 `zdr` and 7 doors (`zft`), two stock materials (0xBCF03FC1; 0xE0B4C573 for decals), made from nothing; vertex colours 255, 0, 0, 255 | all read back, 0 problems |
| Textures | 9,289 in one store, `ttdb/vicecity_map.ttpf`; DXT data as it was, only tiled | 0 of 847 compared differ; 10,133 have a form the game's own have |
| Collision | 3.05 million triangles in 886 tiles of 128 m; the props' own is baked in where they stand | all read back; roads lie where the road models are |
| Definitions, placements | 88 type files, 84 maps (400 m) and 4 that a script shows, 8,922 placements | each at its place |

- Vice City's 0, 0, 0 is at **0, 15200, -0.7**, 3 km north of Leonida: no stock model reaches past y 10,250 (checked). GTA IV's sea is at 1 there, the
  game's at 0.3. The start is on Ocean Drive, 655, 14328, 5.17. The game has walkable sea (navmeshes)
  up to y 13184, so the city is north of that. Earlier places: 7000, 0, 0 and 0, 14000, -0.7.
- **The game's ground heights** (`watersystemheightmap-N.ztd`): 512 m tiles, a 16-bit point for each metre, -800 to 800 m, 20480 (-300 m) for none.
  The water's depth, and so its waves, are taken from them: a city without them stands in deep sea. They do not say where water is. The grid is 32 tiles across from -13312, 24576; N counts along the
  rows. It goes over the sea north of Leonida but not over that in the east, which is why the city moved. The game finds tiles by name (sub_141C9E5E0),
  so ours, 69 of the unused numbers below 912, need no patch. The grid's bounds place other maps of the water too: do not change them.
  `watersystemheightmap_gfb` has the whole grid at 16 m a point; ours is not in it. `convert_collision` makes the heights, the sea floor under bridges.
  Where GTA IV has no sea they are at least 2 m, or a sunken square open to the sky is flooded.
- GTA IV's `water.dat` lists where its water is: 102 areas of sea at 1.0, and 68 pools and lakes at their own heights (not used yet).
- A texture descriptor's bit 21 of the second word must be set. The game opens a `ttpf` from a pack of ours (log); whether it draws from it is not seen yet.
- A model's row in the archive must list its textures, or it draws blank from 10 m (vicerpf's finding; its `repack` writes the list).
- A map names the maps it needs twice: 32-bit names (0x75D16ADF) and 64-bit ones (0x86AAB4BF).
- **No low-detail versions.** GTA IV's 2,996 stand-ins are left out (`iv_city`); the full model shows as far as its stand-in did (about 2 to 2.7 km).
  What had none shows 3 times as far as in GTA IV, or 30 times its size. At the start point: 3,717 things, 334 MB of models (GTA IV's distances: 263, 25 MB).
- **Doors that swing**: GTA IV marks them with use 6 in the definition (7 models, 21 placed). Each is a copy of the stock fragment
  `prop_am_door_comind_11a_l` with our leaf on its bone 3 and a box that fits it, defined like the stock door 17 of `am_ld_doors.ztyp`, its limits
  set to 90 degrees both ways. Whether a door swings or slides is in the fragment: its bone `DoorMoverLimit` has flag 0x08 (turn) or 0x80 (move). GTA IV hangs a door at 0, 0 of its model to any side; the converter turns it to go along x from z 0, and its placement back.
- **Lights** belong to a model's definition: extension 0x27922C43 with a list of lights 0xF54B227B. Extension 0x7AF058F7 has lists with a name, and none
  shows unless a placement asks for it by name (sub_14107FB00); ours were there at first and stayed dark. A light (672 bytes; position 0x30ECA388, `direction`,
  colour 0x5BDC13E3, `Intensity`, `Falloff`, cones 0x455C3938 and 0xF8D9E344 in degrees, kind 0x1CBBBE30: 1 point, 2 spot, 4 capsule, 32 area; hours
  0x8609D52C, a bit for each; fade 0x575E428D). A block of a file is at most 1 MiB. GTA IV has them in the `wdr`: pointer at +0x80, count at +0x84,
  0x6C bytes each. `convert_lights`, `lamps.tsv` (jointed street lamps have none in their file), `map_lights.py`. Outside from 19:00 to 6:00, inside
  always; GTA VI's intensity is taken as 15 times GTA IV's.
- **Models with hours**: definition type 0x76B0C56C, a plain one with a bit for each hour at +0xB8. 294 of ours: lit windows and neon, 19:00 to 7:00.
  261 stiff birds (`vc_pticy`, by day) are left out.
  The game's pool for them is small (looked up in its gameconfig at 0x145ABBE40), and it stops itself when it is full: the loader mod makes room for 2,000.
- **What glows**: material 0xF119F925, slots as in the main one and a glow map in slot 6 (ours is the texture itself); strength at +0x18 of its values
  (stock 1 to 10,000), colour at +0x20. The light's tint is the **second vertex colour** (slot 25, word 12 of the vertex header): without it all glows yellow.
  For GTA IV's `gta_emissive`, `gta_emissivenight` and `gta_glass_emissivenight`, whose vertex colours are the tint: 6 for windows, 20 for signs and bulbs.
- **Light on a wall**: material 0xF5BA53DA in pass 1, on stock models named `..._lightmap`: a bump map, a grey light map, the tint, a strength (stock 1 to 7).
  It only adds, and takes no transparency. For neon that shows at night: GTA IV's textures are white with the shape in the transparency, so
  `iv_glow.c` makes the shape the brightness (kind `g` in `textures.tsv`).
- If far versions are ever wanted, as the game has them: far ones level 1, child count 0xA687AC89, child distance 0xCA974BCD, in a map of their own. Near ones: level 0, parent map 0x84799847 (a number
  in the needed maps) and parent number 0xD89231BD. Checked on 3,504 parents of North Beach.
- A map or definition file says at +0x4E how many 4 KiB pages of it the game keeps after loading, 0 for all; the rest is given away. A file made larger
  than its template must have 0 there. One over 64 KiB is filled up to whole 64 KiB, as its header has room for one piece.
- The page map that a resource points at (+0x08) needs 0x10 bytes and 8 for each piece in memory, up to 4: the game writes there at load.
- Vertex colours of the material are no tint: green is nearly always 0 in the game's models (median 1). What each channel does is not known.
- A texture reference in a model needs 0x980 at +0x10 (in all 9,522 uses of our material in North Beach). `check_model_fields.py` finds such fields.
- GTA IV: a jointed model's (`wft`) bone matrices (skeleton +0x10) are relative to the parent bone (parents: skeleton +0x04).
- 1,745 jointed props have their collision inside the `wft`, not read yet: each part gets its box.
- The game kills whoever is a minute outside of Leonida, every 5 seconds (sub_1428537D0; its record, read live, had the last kill). The loader mod turns it off.
  The engine then revives the player on the spot, which looks like a teleport.
- **Where water is**: a list of rectangles with a level (44 bytes; west, south, east, north in whole metres; level at +0x18; shape at +0x1C, 0 for a
  rectangle and 1 to 4 for a triangle), read from every data file of type 63 (stock: `platform:/LEVELS/americas/WATER`) by sub_142923730, then cut in
  cells of 512 m from -19456, -17408 (60 x 68) by sub_145132790. No rectangle, no water, to see or to swim in; an interior's rooms can have a level of
  their own. Room for 7,232 after the cut, of which the game uses 7,216; what is over is dropped, from the east. The sea is at 0.3.
  The loader mod changes the list in between (`water.rs`, `water.json` in its folder). `plan_water.py` makes that file from GTA IV's `water.dat`:
  low floors stay dry first, then as much land as 170 rectangles allow; under the rest of the land the sea stays, unseen.
- The watery strip far down a road is most likely the game's own mirage.
- **Parts of the map that a script shows and hides**: map flag 1 (0x67D26872 of the root) and a 64-bit group name in 0x65876A4D; hidden until
  `REQUEST_IPL(name)` 0x04469f30, away with `REMOVE_IPL(name)` 0x04469d40 (read in the code; the same in all 138 such maps of North Beach). Ours:
  `converter/states.tsv`, the construction site and the Haitian factory, each whole and ruined. Their models carry their own collision (+0xC8).
- Decals need a material of their own, 0xE0B4C573: the main one is only ever solid or cut out in the game, and draws a decal's empty parts.
- GTA IV: an interior (`mlo`) lists its things with the rotation the right way round, unlike a `wpl`; a 1 after the rotation marks a stand-in for
  outside. Its walls and floor are a solid with the interior's own name in a `wbd`; other solids end in `col` or `_col`.
- GTA IV has no collision for the sea floor; ours uses the triangles of its models.
- `0x03cd69a0(hour, minute, second, 0)` sets the clock.
- A map takes at most 31 type files; the game's largest map has 1,686 placements.

Left out: real interiors (the 7 stand as ordinary things), pools and lakes, paths, minimap, vertex colours, shine maps.

### Traffic

- **Roads** (`convert_roads.py`): GTA IV's car paths (`paths.img`, `nodes*.nod`) become road nodes, one file `nodesN` per tile of 512 m,
  N = floor((y + 20480) / 512) * 60 + floor((x + 15360) / 512). The game looks the tile up by that name (sub_14165D0B0), so no patch. Boat nodes (flag bit 25) left out.
  A node's z is in 1/64 m, but the height used is that of the collision under it (`road_floors.c`). Flag bit 26 is for beach tracks, alleys and lots:
  they become side ways (node flag 0x1000, link flag 0x40, no spots), which cars enter only with a reason.
  Each node also names the two key nodes that its road runs between, and its distance from the first. Key nodes: junctions, dead ends, and every node
  next to a junction (no exception in 20,000); a key node names itself and the one that its first link leads to.
- **Spots** (0x21FA92C9 of a tile, 52 bytes each): the only places where the game makes cars (spawner sub_144A74240, sub_144A75E50; filled by
  sub_144A77D20). One for a link, 30% along it, 2 m to the right on a two-way road. The spawner has a grid of 21 by 21 squares of 128 m round the
  player, with room for 136 spots in each and no check. Both nodes of a spot must be in its own tile, or it crashes
  (0x144A763BA). None touches a dead end. Nodes must be sorted by y and spots by their node: both are found by binary search.
- No stock node with flag 0x1000 has a spot: it is for side ways. Every link and spot has the number
  of a road in the game's list of all its roads (32,586: `17676d8d47281cdf.zmt`), under which the game counts cars. It must be a real one: 65535 is
  a crash (0x1404AC40D). Ours borrow the numbers of 805 Leonida roads with the same lanes and about the same length, which are empty meanwhile.
- **The graph of all junctions** (`plan_graph.py`, the loader mod's `graph.rs`): drivers with a goal, the police first of all, find their way in it. Two files:
  63,808 nodes of 60 bytes (a node as its tile has it, without flag 0x100 and with its number for address; its real address; its first link) and 145,518
  links of 20 bytes (to the next key node: metres, lanes, exits allowed there as a mask, the road). The last 2 nodes and 8 links are the start and end
  of a way that is looked for, and must stay last. 65,000 means "none", so there is room for 1,192 nodes; the city needs 1,127. sub_1435EA090 takes the
  files; right before it the mod gives them longer lists. The planner, run on the game's own tiles, gives the game's own graph: all nodes byte for byte.
- **Junctions** (`road_junctions.py`): every key node has flag 0x100. With 3 links, one in and two out is a fork (0x104), two in and one out a merge
  (0x102); nearly all others on streets are full junctions (0x110) with a record in list 0xD5B0DF93 and heights in 0x6C82E61D: cells of 3 m, x and y in
  1/32 m, lowest and highest in 1/16 m. Bit 31 means that the game leaves the junction alone, see right of way. List 0xA1541E1F is not known.
- **Traffic lights** (`map_signals.py`): any model is one if its definition has extension 0xEE0AC1CD: its heads, each with the names of its red, amber and
  green light (0x353CB072, 0xC152EEAF, 0x4D1F9A41) and what it is for (0x695F8B79 cars, 0xE82DF833 people). The lights are ordinary ones in 0x27922C43,
  whose field 0xCA4BA271 is the name. Each stock light brings its glowing glass, at the offset 0x39A625E4 from it. VC's are `vc2_svetafors1` and `2`
  (271 in the city). A junction with one within 25 m has no bit 31, as 72% of the game's.
- **Right of way**: bit 29 of a node next to a junction (0x20000000) makes cars from there give way, bit 30 most likely stop; the game hands both to the
  lanes of a live junction (sub_1435F0570). It brings only full junctions without bit 31 to life (sub_1435F29D0). At the game's round streets 9 of 10
  one-way entries have bit 29. Ours: the one roundabout without lights, by the Apache for 100% (GTA IV 381, -1037); `roundabouts` finds such rings.
- **When a light is green** (`plan_junctions.py`): the game's one file `junctions` (1,546 junctions, 369 with phases) has for each junction the lanes
  that lead in, with a bit for each phase in which they have green, their ways out, and the phases: seconds and which heads (64-bit id of the placement,
  number of the head) are green. A light that no junction names stays green. All count by one clock, with 3.5 s of amber and red after each phase. A live
  junction has room for 16 lanes and 16 phases, and there are at most 128 live ones around the player. The game copies the file into a table that grows;
  the loader mod (`junctions.rs`) has it copy ours from `junctions.json` right after. Ours: 109 junctions in 93 crossings, two phases of 10 s.
- **Camber** (0x3DC99871 of a link): 1 to 14 leans as in a left bend, 15 to 28 as in a right one, 0 is flat. Only cars far away show it.
- **A zone** (`build_zones.py`): a place in no population zone gets no traffic and no pedestrians. Ours is the stock zone over South Beach (0x1800D0E1,
  schedule 0xC09435B4), stretched to 6 by 6 km. The way to it has three files: a manifest
  (0xB00FFAFC, named in a changeset as `GAME_SHAPE_LAYER_FILE`), a layer (0x5852702F), the shapes (0xD52B2D2F). A file of another kind is dropped silently.
- **Police** (`build_zones.py`): which force comes is up to the zone at the place, by its part 0x9F84D0AE: force, ambulance and fire service, police
  station, names of places for the radio. Leonida has 12 such districts, in shapes `7beb5ca4a7d0ef2c`. In no district the game falls back to 0x11CA4541
  (sub_141706860), the parent of all 24 forces, which has no kinds of units: wanted, but nobody comes. Read live: a pursuit at level 2, 400 points, with
  force 0x11CA4541. Ours is the district of Vice Beach (force 0x3F0DC507) over the whole city, without Leonida's place names.
- **The HUD** (`data.rpf`): its screens are readable layouts in `7586dd004de05e68.rpf` (`hud`: name `MV_HUD`), which read values such as
  `ScriptDatastoreRoot.wantedInfo.wantedLevel` (names hashed by joaat without lower case). `cc3531cd229a1588.zmt` has the rules: 126 slots
  (`UI_VISIBILITY_SLOT_WANTED` and so on), each with conditions to show, hide or force it, most of them contexts. A script switches a context with
  the object of native 0x022D3120 (class 0xE38 of `native`: method 0 on, returns a value; 1 off). Context 0xBD879435 is "wanted": it forces the
  stars and the radar, and shows the compass; 0x36797AA3 the player's heat. The catalog calls the native an asset request group: wrong.
- **A chase** (`vicecity.scr`): the engine runs the pursuit, a script tells the rest, as `shared` func_7f1cf3 and func_79fb1c do: the context, the values
  of wantedInfo (numberOfStarsVisible 6, wantedLevel, state 1 wanted, 2 searched, 4 dead or arrested, isOutline), the level (0x04464DD0), the audio
  (0x04BF9650 0xD411401B chase, 0x875A01C9 searched, 0x9872324C caught; 0x04BF8530 on; 0x04BF84E0 stars hidden).
- **Names of layers**: a file's name is the hash of the last two parts of its path (`ap_gameshapes/ap_layer`); the manifest has the 32-bit hash of that too.
  The manifest loads a layer at the start if 0xB012DEBA is 1. Do not bring a `POPSCHED_FILE`: it takes the place of all schedules.
- vicerpf writes a 64-bit hash with its bytes the other way round from our `#hash` names.

## Projects we learn from

In `research/`, each at the commit in `research/SOURCES.md`. Read them; do not run them.

## Not known

- How anybody else put a map in: two people showed Liberty City in GTA VI (r/GTAIV, 14 and 24 December 2026), no tool published. No trace found of a gm_bigcity one.
- Whether the game takes a map file outside the bounds of Leonida, and a texture store from a pack of ours.
- How GTA IV's shine maps would go into the material.

## Log

- **25 December 2026** Our script ran as main script; markers. Starting `Story000` beside it crashed: its Prologue started during a teleport.
- A relinked copy of `Story000` crashed on New Game, and was rejected as a copy.
- New Game with our own script needed, in this order of finding: close the start link, say the mode has started, finish the save, ask for the mode. Seen working.
- Opened Vice City NextGen's archives; measured the map. Found miami-car-importer's geometry writer.
- Started the converter: all models and textures of the map read. Pulled the three projects into `research/`.
- Collision, definitions and placements read for the whole city; rotation settled by measuring.
- **26 December 2026** The whole city written for GTA VI and installed: models, textures, collision, placements with far versions. The start moved to Ocean Drive.
- First run of the city crashed when loading ended (0x1453b9548): a near map kept its template's used size of one page, and its placements were overwritten.
- Second run (seen by the owner): the city loaded, everything black, and it crashed after some seconds. The crash: 873 models had too small a page map, so
  freeing one freed a vtable (read in the core dump). The black: not known yet; tried next with other vertex colours, at noon.
- Third run (seen by the owner, two screenshots): no crash for over two minutes, the whole skyline stands, 80 to 170 frames a second. Still black, and palms
  without leaves: read live, our textures are registered and loaded, but the models' references to them lacked 0x980. Fixed, not yet seen.
- Fourth run (seen by the owner, a screenshot): textures, palm crowns, sun and shadows on Ocean Drive. Traffic lights lay on the road: joints were not chained.
- Seen by the owner after that: decals, the solid sea floor, and both buildings switching between whole and ruined are right. The hotel's doors were solid.
- Low-detail versions left out, as the owner asked; doors with hinges made. Checked in the files.
- Seen by the owner: the hotel's doors open, but slid. They were made from a sliding door; now from a swinging one (`test_doors.py`).
- Seen by the owner: the doors swing right, and without low-detail versions the frame rate is unchanged.
- The city moved to 0, 14000, -1 and got ground heights, to drain the mall and rid the streets of fish.
- Seen by the owner (a screenshot, and read live): the game uses our 69 tiles, and the water falls away under roofs, but a sunken square open to the sky was
  still flooded.
- Seen by the owner: with ground heights the flood only lost its waves. The list of water rectangles found (read live); ours made.
- Seen by the owner: the sunken square is dry, and it all works.
- Lights: 2,329 of 248 models, 3,954 standing in the city. Checked in the files, not yet seen. (A new game began at 21:00 to see them; since 21:50 at 7:30.)
- Seen by the owner: a car wrecks itself on a lamp post, which should break. The game has 79 breakable street lights to make ours from.
- Seen by the owner: no light at all, in or out: they were in the extension with names. Moved to the plain one.
- Seen by the owner: all lights work as intended. Lit windows, neon and glowing bulbs made. Not yet seen.
- Crash at loading (0x145248F91): no room for 294 models with hours. The mod's limit for models now has one for these too.
- Seen by the owner (two screenshots): lit rooms right, but all light yellow, and sheets of neon solid. Tints and the material for light on a wall added.
- Seen by the owner (a screenshot): neon, washes, windows and lamps all right. Night is done.
- The city moved to 0, 15200, -0.7. Roads (4,240 nodes, 77 km, 43 tiles) and a zone for traffic made and checked in the files. Not yet seen.
- Seen by the owner: no traffic. Read live: all 43 road tiles registered and the near ones loaded, but no zone: the layer was a file of shapes itself. Fixed.
- Seen by the owner: still no traffic. Read live: the zone works (schedule 0x4D), but the spawner's 441 squares were empty: our tiles had no spots. 10,303 made.
- Crash (0x1404AC40D) as soon as a car drove: road number 65535 has no counter. Our roads now have numbers of stock roads.
- Crash (0x144A763BA) in the spawner: 189 spots ended in a tile that was not loaded. All fields now compared with all stock roads
  (`research/compare_roads.py`), which also showed the rule for key nodes.
- Crash (0x1435EE396): cars more than 250 m away look up how busy their road is. Guarded in the loader mod.
- Seen by the owner (three screenshots): cars drive, but most of them under the ground, some on the beach, one into an alley's wall; the city looks empty.
  Causes, all in our data: z read as 1/128 m, so half the height; beach tracks and alleys taken for streets; no node at the mouth of a junction.
- To do: our roads still borrow numbers from Leonida's list, and are not in its graph. They should have entries of their own.
- Crash at loading (0x144DA6315, the game stops itself): `nodes4232` had no spots, and its empty block started past the file's end. An empty list
  now leaves the stock block as it is, with nothing pointing to it. `test_roads.py` checks it; it fails on the files that crashed.
- Seen by the owner: cars on the road, but leaning while far away (speeds written in the place of the camber); traffic lights dark; few cars; police cars
  only by chance, none respond. Read live: 74 vehicles, 52 moving; two queues stood at T-junctions, which had no flags and no record. Streets that lead
  nowhere are side ways now. Not yet seen.
- To do: traffic lights that work, police that respond, own entries in the list of roads and the graph.
- Traffic lights of the city made with the game's own extension; 109 junctions have them. Checked in the files, not yet seen.
- Next: police that respond, with the game's own dispatch lines (the owner: it is Vice City in Vice City).
- Seen by the owner (a screenshot): traffic lights glow in the right colours and places, but all three at once. Their class (0x07D164A8) was 1, a part of
  the city, which the game does not update; all of its own are 3. Changed, not yet seen. All of its own are also fragments, ours are not.
- The owner hears police chatter when wanted, so the engine knows; the stars are drawn by Story000's scripts, which ours replaces.
- Seen by the owner: one lamp at a time now, but always green, also for crossing streets. Cause: no junction named them. All 271 are named now, in the
  loader mod's `junctions.json`; the pack is unchanged. Not yet seen. The mod's log line: "junctions: 109 with traffic lights beside the game's 1546".
- Seen by the owner: traffic lights change and cars obey them, "this works well". One jam left, at the roundabout by the Apache. Read live: 8 cars nose to
  tail around the island, 25 of 29 cars nearby did not move in 40 s. No entry gave way. All 3 do now, and its 2 full junctions are live ones. Not yet seen.
- Police: the city had no police district, so its force was one without officers. It has one now, and the script shows the stars. Not yet seen.
  To do: stars that flash out of sight (state 2), what the script must do when the player is arrested or dies.
- Crash when wanted (0x143E8822B): our script declared native 0x03E881F0 without its result, so the game wrote it to 0. `test_natives.py`, part of
  `build.sh`, now compares every declaration with the catalog of natives; it fails on the script that crashed.
- Seen by the owner: no police and no stars. Read live: force right, 19 officers in cars made and a helicopter over the player, but the cars stood
  where they appeared, 70 to 300 m away: no way to the player, as the city was not in the graph. It is now. Not yet seen.
- Stars: the values were right (read live), but nothing switched the HUD's context for them on. It is now, with the audio of a chase. Not yet seen.
- A loop of road that was apart from all streets is a side way now.
- Seen by the owner: police respond, with the city in the graph. Music and HUD did not know of the chase.
- To do: when the police lose sight of the player (state 2, the other music), arrest and death, the player's heat (0x36797AA3).
- `Story000`'s whole start-up is ported: 255 functions and 46 classes in `game/services.scr`. The chase code that was in `vicecity.scr` is gone: Rockstar's
  own wanted manager (`shared` class 0x6487) runs now. Checked by running each function beside the original (`port/check.py`): 253 the same in 100 runs
  each, 816,926 actions; the 2 others read past a list whose length the check makes up.
- The story's three places: its steps (func_3eccf) are 0, its runner (`shared` func_9c2e89) is our class `StoryRunner` that says no mission runs, its table of
  missions (func_4347a) is empty. Vice City's missions go there. A new game starts as Jason at our start place (func_33530 had Leonida's).
- After a death or arrest: see 20:40 at the end. (The first `respawn.scr` moved the player itself; it is gone.)
- A function's frame has 4 more local slots than its first instruction says. Not counted, the last struct of a function is cut short.
- Restarting (New Game) closes the services by the engine's interface 0x51 first; not yet seen.
- First start with the ported services crashed (0x143DE531D, a null object in `gamemodes` func_2a2333): our `make_services` had 1,857 local slots, Rockstar's
  536. The engine does not check, so the frame overwrote the stack beside it. `scrcc` now shares places between variables (`slots.py`) and refuses more than 536.
- To find a script from a crash in the VM (sub_143DE2550): rsi is the operand's address; its low 16 bits are those of the instruction in the script's file + 2.
- Second start: crash 0x143DE22BA (read 0x14 in sub_143DE2250, method 0xC007FFFF: an object without the method that is called). Our `StoryRunner` had the
  wrong gate: it is the 5th argument of `shared` func_9c2e89 (`gamemodes` class 0xf1d), not the 8th.
- Third start: crash 0x401470 (memmove of -1 bytes, from the engine's "make a result of type N"). Instruction 47 pushes the number of a class in its own
  program; the port had copied those 122 numbers. They are `class_id(library[0x..])` now, and `port/check.py` compares the class, not the number.
- Fourth start: no crash, but no stars, map or menus. A live read showed 108 services registered, none by `a1` after line 13350 of `services.scr`. A delegate
  whose object is 0 is called without a first argument; the port had 0 where Story000 has an empty object (static 0xe50). So the first such call (f_2c199)
  took one value too many off the stack, and `a1` was overwritten from then on. `port/check.py` tells the two apart now.
- Live readers for this (scratch): the script's object, its services, the list of registered ones. Heap 0x12F800000, thread list 0x149DF7858.
- Fifth start: crash 0x143DE5CEA (method called on nothing) in f_51e3e, twice at the same place. Two faults in our file, found without the game:
  1. The own methods of a struct (Class_22) lacked bit 40 of their entry in the method table. The engine then hands over the box and not what is in it, so all
     that such a method writes lands 8 bytes off. `scrcc` sets it now; `port/check_classes.py` compares it.
  2. Header +0x11C, the size of the program's own statics, was 0. And +0xBC names the function that fills them now (`static init`), as in Story000.
  That these two caused this crash is likely, not proven: `port/whole.py` runs the start with the real library code and showed no fault in our logic.
- `port/whole.py`: 594 services registered, 342 started. 2 not: one waits for a listener of the engine's scheduler, one for a list that is made up there.
- Crash 0x143DE5CEA is NOT solved (18:07 and 18:13 runs the same). The test version of 18:13 stopped where f_51e3e is given another object than the
  Class_33 that make_services made. Not known why. Bit 40, +0x11C and +0xBC were real faults, but not this one.
  Read in the exe and ruled out: the collector's view of statics (sub_142099620: +0xF0 + +0x124, +0x118 / 8 bits; what follows the bitmap is not read) and of the
  script stack (sub_141C180C0, whole), the class to method lookup (sub_1453F3510), the frame, _START_NEW_SCRIPT_WITH_ARGS (keeps the same objects).
  `whole.py` did not run the real way services are started (own loop); a run through tick_services and func_107a19 gives f_51e3e the right object, all fields set.
  Changed: header +0x114, the program's identity, was 0 (now a hash of the name). A real difference; that it is the cause is a guess.
- **Crash 0x143DE5CEA: cause found in the core dumps of 18:08 and 18:13, and fixed.** The engine's second search for an interface (sub_1453D3CE0, sub_1453D4600) reads
  a class's list until class id -1 and ignores the count. `scrcc` wrote no -1. The search for scriptbase[0x2ef] on Class_33 read on into Class_38's list and found
  slot 4, so func_1b3fd started Class_33 as a service of several steps: f_51e3e got the token as its object. `scrcc` ends every list now; check_pair_ends.py tests it.
  Where to look at a script crash first: `SCRIPT TRACE` in saves/7952987A/temp/game-*.crash.log, and in a dump the thread's list of
  {script, code offset} at TLS + 0xB30, count at TLS + 0xF30.
- 18:43, first start in which the services lived: 4.5 minutes, no crash until New Game. Entered through a Rockstar save (SARC0015): start kind 3, so the saved place and
  progress, in Leonida; and it autosaved over that save. To do: only our own saves, in a place of their own; find what starts Rockstar's story content.
- New Game crashed at 0x141CC36E9, called by sub_143E09470 (links a script to its libraries): the game loses the list of libraries, the loader mod wrote back a fixed list of 5,
  but the script needs 7 since the services (s151c000, gamemodes, s2a7e000 were missing). The mod now remembers the game's own list of the first start and puts that back.
  The old script had ended by then (0 script threads), so closing the services works that far.
- 18:50, New Game: script starts again (7 of 7 libraries), then a black screen for good. For start kind 1 make_services blacks the screen out (native 0x03cd38f0, name
  0xa577f7ea; it stays until the same script calls 0x03cd6350 with that name). In Rockstar's game an event of the first mission ends it (gamemodes func_14a5f0). tick_loading does now.
- New Game works, seen by the owner (18:55 build): Ocean Drive, stars up to six, Tab menu, map and phone. Open: the wanted music starts with a chase, not with a shootout on
  one spot. The script only tells the audio the state (shared func_21ebee, 0x04BF9650: 1 chased, 2 searched, 4 caught), in Rockstar's unchanged code. Not known whether the
  stock game does the same; to compare in Leonida.
- **Navmesh** (`iv_navmesh.py`, `vi_navmesh.py`, `convert_navmesh.py`, `test_navmesh.py`; loader mod `navmesh.rs`). The whole city, not yet seen in game:
  - Source: `navmeshes.img`, 813 files, 97,792 polygons of the city, tiles of 100 m named `sectors2x2_X_Y`, corner = 50 n - 3000. A polygon: word 0 has the number of its
    corners in bits 21 to 24 and bit 2 for a pavement; word 1 the first index in bits 0 to 14; 6 shorts from +0x10, its box in 1/8 m.
  - Target: `navmesh[X][Y]` (`.znv`, version 79), 128 m, corner = 128 n - 32768, 512 by 512. Root: +0x60 size, +0x70 corners, +0x80 indices, +0x88 edges, +0x90 their
    number, +0x98 polygons, +0xA0 tree, +0xA8 and +0xB0 climbs and ladders (we have none), +0xB8 special places (none), +0xC0 corners, +0xC4 polygons, +0xC8 Y * 512 + X,
    +0xCC bytes of the lists, +0xE8 0x09090516.
  - A polygon: +0x04 first index << 4 | corners, +0x08 bit 0 small, +0x0C box in whole metres, +0x19 bit 4 pavement, 5 road, 3 and 7 strip on the border, 0 squares along
    the pavements (spawn places?), +0x1B bit 3 the way people walk, +0x1C its middle in 256ths of the box, +0x20 first climb << 6 | how many, +0x24 its page.
  - A corner has two bytes in its edge: metres to the nearest obstacle in 1/32 (0.96 correlation), and one not understood (we write 255).
  - Tiles do not name each other's polygons: strips of two corners lie on the border, and the game joins those that lie on one another.
  - Tree: squares down to 16 m, children in the order +x+y, +x-y, -x-y, -x+y; a leaf lists the polygons whose box reaches into it.
  - The game takes a tile's place from a table by name, filled from `navmeshes_manifest0` to `9`; the loader mod adds ours (`navmesh.json`) before it is used. Our pack is
    mounted by then: INIT_LEVEL_WITH_MAP_UNLOADED runs earlier in the same function (sub_14275F870).
  - Result: 109,279 polygons in 503 tiles, 15,075 on pavements, 6,754 on roads; 12,495 places to walk from tile to tile; 98% of all pavement hangs together.
  - Not made: SpatialNav (open space, version 100) and cover. Not known: whether people appear with this alone, or need places for ambient life too.
- 19:27, first start with the navmesh: the game found all 503 tiles, then crashed at 0x143A7951B, a pathfinding request (sub_143A78F40): a polygon named tile 0. Its word +0x00
  is the tile's number and must be in the file; the game writes it on load only for decks of boats (sub_14157C800). Also the tile's flags +0x10: 1 polygons, 2 climbs (the
  pathfinder tests it before it reads the list), 8 water; ours said 3 without a list. Both fixed, both tested. All fields were then held against 24 stock tiles without climbs.
- 19:31: people run away over the new navmesh (seen by the owner: before, they froze), so it works. Crash after two minutes of driving at 0x144DA6315, loading a tile: a
  node of its tree lay across the last multiple of 64 KiB in the file, and the game loads what is before and after that apart. 43 of our tiles had something there, none of
  123 of the game's. The writer now lets nothing cross any such multiple; tested. The rule is that of all resources, not only of models.
- Open: no new pedestrians appear.
- **Saves** (26 December 2026, 19:40): the player's exact place is saved (sub_142882100) and is right in Vice City. On loading, make_services took start kind 3, which goes on at one of
  Rockstar's places in Leonida. Now kind 3 becomes 2, the saved place (native 0x04461C00), if it lies in the city; else, as from a Rockstar save, Ocean Drive. Our own start no
  longer puts the player there and the clock at 21:00 after loading (`from_save`). Built, not yet seen.
- **People on the street**, what is known: `+0x1A` bits 4 to 6 of a polygon are GTA V's density of people, and GTA IV's file has the same for its pavements (3 on all 15,075), so ours
  have it now. But the search that reads it (sub_143A736F0) never runs: its switch 0x1491C1BE4 is only ever cleared, and nobody reads its list. 1 of 428 stock tiles has a density.
  `+0x1B` bit 3 is what the search for a safe place takes for a pavement (sub_143A87C20, flag 1), `+0x19` bit 2 inside, bit 1 cut off.
  The crash report of 19:31 counts 1 "wander" of 14 people, so the real source does run here and finds almost no places. Not known what it is.
- **Pavement nodes: where people come from** (`convert_pavements.py`, `test_pavements.py`). Not from the navmesh: from a second graph beside the road nodes,
  `levels/americas/pavement_nodes`, files `pavement_nodesN` with the same 4800 tiles of 512 m, found by name (sub_14116B5B0; store qword_14AB7F678). Without them nobody walks.
  - PSO files (stored plain, no size header) of four blocks: addresses {u16 tile, u16 number}; places of 64 bytes (own address +0, list of addresses of links +8, x y z +32, heading
    +48 with 302 for none), in the order of y; root (places +0, links +16); links of 24 bytes (from +0, to +4, half widths in 1/4 m +8 and +9, flags +12, level +20).
  - A link is once in the tile of the end it starts at, and both ends list it. Flags: 0x20 along a pavement, 0x4 over a road at a junction, 0x8 over a side street.
  - Level 0 to 15: how many people; `common/data/ai/densityscoringconfigs.meta` says what each means. Leonida's streets have 4 to 8. Ours: 7 beside roads, 4 elsewhere.
  - Ours: from the pavements of GTA IV's navmesh, a place in the middle of each edge between two pieces, and crossings at the junctions of its roads. 13,062 places in 35 tiles,
    14,847 links, 351 crossings; 92% in one network. GTA IV's own nodes for people are only 492, not used.
  - Spawner: sub_144EA6770, sub_144EA72A0 (tiles), sub_144EA8110 (a link). Installed 26 December 2026, 19:54, not yet seen.
- 19:55: crash 0x14551D3AC in the collector (divide by zero: a size for something that is no object), 19 seconds in. **Cause: `scrcc` moved the collector's map of all libraries'
  statics by the first library's offset.** The save fix brought the 21st own static, so `shared` lay 8 bytes further and the others where they were: one slot off in 5 libraries.
  The owner of a callback was moved and not updated. The map is placed for each library now; `check_static_refs.py` compares it with all of the game's scripts.
  Nothing to do with the pavement nodes, which were new in the same start.
- 20:03, seen by the owner: nobody on the pavements, and a loaded save starts on Ocean Drive again. Both causes found in the code:
  - **Nobody**: the pavement nodes say where people can walk, a zone says **who**. The spawner sub_1400BCDF0 works per square of 32 m (grid 0x1ADCBF33) and skips a
    square without a set of people: zone part 0x260DF5AD, a list of 104-byte entries (grid +8, set +12), whose set has a part 0xE96ECC4B. Leonida has 1,563 such zones,
    we had none. The sets are in `levels/americas/ai/desiredpedinfohumans*` (DESIRED_PED_INFO_FILE), always loaded. Ours (`walkers.zmt`): the zone over the streets of the
    game's South Beach (0x6DE3B1FA, set 0xE659E371), over the whole city. Zone 0x28DCCB9C is bigger, but its set 0x8E15D302 has no walkers.
  - **Save**: the game gives the saved place (0x04461C00) only until the player becomes Jason (sub_1457D65D0 applies and deletes it). `main` did that first, so the place was
    always 0, and the start fell back to Ocean Drive. `main` now asks first (`keep_saved_position`).
  - Not yet seen in the game.
- 20:28, seen by the owner: **people walk on the pavements**; a loaded save still goes to the mainland, after the flyover.
  - The start object (Class_38, `gamemodes` func_1f079c) puts the player down last, when the flyover ends, so after our `place_player`. For start kind 4 (resume at a mission's
    checkpoint, `gamemodes` func_1ff091) there is no place without a mission; it then falls back to -12.7, 11.0, 3.1 in Leonida. That our saves come as kind 4 is reasoned, not seen.
  - Now every loaded save becomes kind 2 (3 as before, and 4). If the game keeps no saved place (Jason was the player already, sub_1428822C0), `main` takes where he stands.
  - Built 20:32, not yet seen.
- 20:40, seen by the owner: after a death the player comes back in Leonida. **Places to come back to, the way the game has them:**
  - Data: zone part 0x0D8B3FD0 in `gameshapes` files, a list of spots of 224 bytes (0x6A820979): name, purposes as bits +4, condition +0x10, place +0x30 (ground height), heading +0x40
    (radians), partner's places +0x60, scene +0x80 (`RSP_STAND`..., in common/data/respawn.meta), camera +0xB0 (place, pitch/roll/yaw, field of view). 197 in Leonida, purposes 2, 3, 8, 13 mostly.
  - Choice: the respawn manager (`shared` func_6527b8, made by `s151c000` func_2b8d8e) asks a chain of providers for the nearest spot with their purpose. Each has a function (+0x2d0)
    that names an area; only spots in it count. The first provider asks for purpose 0, which no stock spot has. The others ask for 2.
  - The manager cuts the searched place to x -12000..3500, y -8000..10400: Leonida. The city lies north of that, so without an area it found Leonida's nearest spot.
  - Ours: `respawns.zmt` (`build_zones.py`), 7 spots with purpose 0 before the hospitals and police stations; `game/respawn.scr` is only the first provider's area function: in the
    city it names our zone and gives the uncut place, elsewhere it names a zone without such spots, so that Rockstar's providers go on. Not yet seen in the game.
- 21:00, seen by the owner: **a loaded save goes on where it was made.** The places to come back to after a death (installed 20:57) are not seen yet.
- Crash 0x1410DB427 when Load is opened after a manual save in the same pause: PengVIn's, not ours (`pengvin_menu/save_names.rs`, `on_text`: it applies a name to the text node of a row
  that the game has freed). Close the pause menu in between. Not fixed; waits for the owner's go-ahead.
- 21:14, seen by the owner: a death still leads to Leonida. The area function sat on the providers of `f_27e8a` (`s151c000` func_2b8d8e), which serve only the first spawn of a session
  (cause 0x8C56D5FD, `shared` func_233cee). Each death and arrest takes its setup from the first function of the object of `s151c000` func_2b90cc (func_2184eb): five providers, all purpose 2.
  Now `make_respawn_setup` in `game/respawn.scr` stands there: func_2184eb with func_227f46 for the chain, so ours comes first and Rockstar's five after it. Run offline beside
  Rockstar's own: the same five, ours before them, for both causes. Not yet seen in the game.
- 21:25, seen by the owner: **after a death the player comes back in Vice City.** But a loaded save led to Leonida again: the 21:19 build had taken the area function off the providers of
  `f_27e8a`. They are the ones for loading a save (`s151c000` func_3407fd: the nearest place to the saved position), so the save had worked by them, not by the start position alone.
  Now both have it: `with_vice_city_respawns` (loading) and `vice_city_respawns` (death, arrest). Run offline: ours is first in all three. Loading in this build not yet seen.
- 21:3x, seen by the owner: **the first load at the start of the game and a load from the menu both go on in Vice City** (build of 21:26). A death in this build is not reported yet; it worked in the one before.

## The opening: introduction and drive to the hotel (from `intro.sco`, read with `converter/iv_script.py`)

Not in this part: Lucia (stays off), parked cars and people who hang around (after the first mission).

1. `int_a` 20:00, clear, at 664.411 -744.707 21.0, 70.2 s; card Intro_1 fades in from 1.5 s and out from 6 s. Actors Sonny, two friends, two goons; glasses, chair, tables, tray.
2. `int_m` 6:00, at -1168.536 -15.298 9.679, 30.6 s, card Intro_2; goons, Ken, Tommy, plane, car, case. Five cars drive by at 5 to 5.5 m/s while it plays.
3. `int_d` 6:30, card Intro_3; the deal and the ambush: Tommy, Ken, two goons, three gunmen, dealer, helicopter, cases, muzzle flashes at given times.
4. The titles: the film `GTAtitles.bik` (97.8 s at 30 a second, stopped by the script after 79 s, may be skipped). **The original film itself goes in, unchanged** (the owner: exact, no
   replica). The four cutscenes are live scenes, with the original's animations, cameras, times and voices.
5. 19:45: Ken's car plays recording 2992 at 1.15 speed from 555.13 -304.68 5.41, Tommy as passenger; lines INTRO1 to INTRO4 (R1_AA, R1_BA, R1_BB, R1_BC); cameras (549.583 -263.821 5.423 to 549.573 -264.821 5.414; 2 s later 537.880 -275.433 6.108 to 538.771 -275.888 6.091), 45 degrees; card Intro_4 fades out. Ken gets out and walks off; the player stands at 568.261 -284.221 5.156, heading 210.
6. Control. HELP42, blip at 671.029 -747.042 4.934, radar blinks; BRID_CL; in a car the line R1_BD. Near the hotel HELP44; marker 1.3 m; a look at 696.6 -777.6 (HELP16, 4 s); blip and marker at 642.789 -755.855 5.974; on entering 656.296..660.846, -748.324..-740.824 a look at it (HELP19, 3 s).
7. At the marker (1.8 m): wanted level cleared, camera, Tommy walks to 637.021 -754.877, fade out 1 s; 19:00; `int_b` at 664.411 -744.707 22.0, 81.2 s, title INT_B.
8. Mission passed S_INT_B; 7:30; player at 660.337 -733.43 14.48; NEHELP1 for 5 s; control.

GTA VI plays its own scenes from `.zas` (scene) and `.zascd` (its animations); ours are to be the same, in the pack.
- 26 December, 22:10: the titles need no conversion: the game's own `Bink2Scarlett.dll` opens the untouched `GTAtitles.bik` (3840x2160) and decodes it in 3.7 ms a frame. Eight frames
  across the film agree with ffmpeg's decoder at 40 dB or better. The game's scripts have calls that make, play and draw a film full screen (`rykers-mod/sandbox/gametv.h`: make
  0x41A3B779106F0024, play 0xA5016779EEC949E3, progress 0xCACA84DF879BF2D4); a change set names films as BINK_FILE. Not yet in the pack.
- The four cutscenes are decoded (`converter/iv_*.py`, `export_scenes.py`): 62 of 62 checks of `test_iv_scenes.py` passed.
- 22:30: **the titles are in the pack and play in New Game** (`game/film.scr`, `build_pack.py` with FILMS): the untouched file as `movies/gtatitles.bk2`, listed as BINK_FILE; its name for
  scripts is the joaat of the path after `movies/` without the ending. Request 0x03c12810, state 0x03c08cd0 (2: ready), volume 0x03c128e0, play 0x03c0fcd0, draw each frame
  0x03c07a00(film, 0.5, 0.5, 1, 1, 0, 255 x 4), progress 0x03c08d90 (per cent), stop 0x03c173c0, release 0x03c10830: as `shared` func_2b66f. It ends at 80.8%, 79 s, or with accept
  or sprint. Seen by the owner: the picture plays; no sound, and the world's
  sound went on. The film's sound needs 0x03c127c0(film, 1) (front end; `shared` func_41508d does it for a full screen), else the game wants a screen in the world for it (sub_1409F00C0).
  In since 23:00, not yet heard. Open: to silence the world meanwhile; presets for 0x04bf0730 are objects of type 148 in `audio.rpf/224809cfb0444ed7.rpf/1f59393d72ae05bb`, 24 of them,
  not read further.
- 26 December, 22:15: **the title film is dropped** (the owner). It is out of the script and the pack; what was learnt about films stays above.
- 26 December: **the cast is GTA VI's own people and cars** (the owner), with the original's movements, cameras and voices; sets and props are the original's. Ken's Mercedes is `schafter3`
  (the owner asked for a Mercedes-like car; of the two Benefactor saloons it is the squarer one and 5.3 m long, the original 5.5 m), in the scenes and on the drive. Lined up by the
  doors, its origin is 1.796 m in front of the original's rear axle and 0.234 m above it.
- The scenes' converter: `vi_actor.py` fits people's movements (19 of 19, feet within 7 cm and heads within 12 cm of the original's), `scene_things.py` the sets and props. Not yet in the pack.
- Which vehicles are ported (the owner): Vice City's special ones stay the originals, such as Cortez' yacht, the tycoon's limousine and the airport's plane. Ordinary ones are GTA VI's own:
  Ken's Mercedes is `schafter3`, the helicopter of the ambush `maverick`.
- 26 December, late: **the four cutscenes are in the pack `vicecity_scenes` and New Game plays them** (`game/intro.scr`), not yet seen. Built by `converter/`: `scene_things.py`, `convert_models`,
  `convert_textures`, `build_scene_sound.sh`, `build_scene_text.sh`, `build_scene_pack.py`; `test_scene_pack.py` reads the pack back: all passed. A scene's methods (class 0xc27 of `native`):
  0 request, 2 **ready** (state 5 and up; not "still loading"), 1 loading, 26 start, 28 stop, 30 playing, 31 over, 56 bind to a role.
- Sound: `OpenVI/openvi/rpf9_sounds.py` reads and writes the sound tables (two stock ones back byte for byte). The waves are mounted by the archive's name (audio:/sfx/NAME/), the
  tables by `config/chunklist.txt`. No list of packs is needed.
- Left out so far: faces (GTA IV's have 24 bones, GTA VI's 90 tracks), the cards Intro_1 to 4, the cars that drive by in `int_m`, the muzzle flashes of `int_d`, and steps 5 to 7 (the drive).
  Our own guesses: the strength of the restaurant's light (11.2), and which kind of name the subtitles' list needs (both kinds are there).
- 26 December, 22:51: first run of the scenes: the pack mounted whole, and the game crashed at 0x144DD6E63 as it loaded `int_a`: a clip without intervals had no list for them, which the game
  reads unasked. All 1,452 stock clips looked at have one, 579 of them empty. Fixed in `rpf9_anim_write.py`; every field of our clips and scenes now has a form that stock ones have.
- 26 December, 23:05: **the four scenes play in the game** (seen by the owner). Wrong: things not in the hands or people not on the seats, white where dock plants are see-through, a white object
  before the camera at the airport. Done about it, not yet seen:
  - `scene_holds.py`: what is held goes with the stand-in's palm; who sits keeps the original's hip height; palms meet, not wrists; no IK (`ikFlags` 0); each person is made in the size as modelled
    (0xFF8220B9: 1 four times), as stock scenes show that people have sizes of their own.
  - `convert_models`: a solid material (bucket 0) whose texture is see-through in over 5% is cut out; 75 models of the city changed (`dockgrass`, bushes, fences).
  - The white object is probably Ken's car: the original's camera is at its bonnet too (it fills 40 to 64% of those shots) and it is white there too; nothing else of ours comes near the camera.
    Its paint preset was left out; now 0xCD4BD5B8, which a stock scene gives `schafter3`. `maverick` has 0x780CCCC7.
- The scene template is now `story000.rpf/664c591c880ee1ee.rpf/9c75dccc13336e2a.zas`; what it has of its own scene is reset, checked field by field against the scenes that ran.
- 26 December, 23:25 to midnight: **the people stay as they were first seen** (the owner): the changes of 23:05 to hips, hands, IK and size are taken back; `vi_actor.py` gives the first version's
  numbers exactly. The white object was the plane: none of our objects moved at all. Causes, by 360 definitions and 36 plain models that stock scenes move:
  - an object that a scene moves is of class 3, a thing (all 36), with the flags 0x1D20000; ours were 1, a part of the city, which stays where it is made (`moved_definition`);
  - its model has a skeleton (all 36), if only of one bone (`vi_skeleton.c`, `test_skeletons.py`); ours had none.
- The gunmen's guns are pieces of their bodies in GTA IV: cut out (`iv_pieces.c`, kind h) and moved with the right hand. The swivel chair's mesh is all on the base's bone, but the scenes turn and
  tilt the seat's: its upper pieces go with that (kinds l and u); by the arm rests, that is how the sitters fit in it. `scene_holds.py` moves only what is held, never people.
- 26 December, 23:40: crash at 0x144FB0715 on skipping from `int_a` to `int_m`: the game destroys a model's skeleton as a C++ array when the model is unloaded, and reads the number of bones from
  the 16 bytes in front of the bones (sub_144FB05E0). All 36 stock models have it there; ours had 0xFFFFFFFF. Fixed in `vi_skeleton.c`, checked by `test_skeletons.py`.
  A core dump of the game holds no game memory (it is shared memory, recorded with 0 bytes): the registers in the run log are what there is.
- Ken is played by `cs_abe_gonzales`, the lawyer of GTA VI's story (the owner); `cs_statewide_attorney` is a woman.
- 26 December, late: Sonny's room was there twice: the city has it (`vc_cut_int.wpl`, `mob_...`), and `int_a` and `int_b` animate a copy (`cs_sintlc`, `cs_sintlc2`) that is not in their cast.
  The copies are out: only what the cast names is shown.
- The airport scene (`int_m`) plays at 12:00, not 6:00: GTA VI is still dark then (the owner). The docks (`int_d`) play at 18:00, as in the Vice City of 2002 (the owner, from footage); NextGen has 6:30.
- 27 December: a new game dresses Jason as Tommy (`stdlib/clothes.scr`): Hawaiian Shirt (Teal Palms), Slinger Straight Jeans (Light Faded Indigo), Classic Low Tops (White & Almond), as the owner chose.
  Outfits belong to a character by name; his own clothes are 0x9D26590D. "Tommy" in Kerosene's list is a tattoo. Open: whether a save keeps the clothes, as they are not added to his inventory.
- 27 December: the owner has seen the four scenes with everything after 23:05 (things that move, guns, chair, plane, Abe, the times, one room) and says that all of it works.
- 27 December: first dressing failed: named outfits only count when the game makes a character, and `_REFRESH_PED_CHARACTER_OUTFIT` left his clothes and drew two lines over his face.
  Second try, body and clothes in one outfit and straight to 0x03E829C0: did nothing either. sub_1427782F0 puts on only what has bytes 124 and 125 set, and only the merge 0x03E841C0 sets 125 (sub_142773C10).
  Now `stdlib/clothes.scr` merges body (0x03E835F0, from the ped) and clothes and then puts them on, as finalecontinue func_00444. Not seen in the game yet.
  Abe's usual outfit is for a building site (helmet); his scenes use 0x7698AB05, that of his office scenes: seen, right.
  Rotors: the clip turned `rotor_main`, and the script ran the engine: neither showed. Stock scenes have an event 0xB95EFA8B with the action 0x90E02E97 (engine on) at 0.0 s, and the stock clip looked at has no rotor tracks.
  int_d now has the same. The template is the stock scene 152ffaab68832c49.zas, which has that event; the other three scenes are the same as before, field by field.
  Its first build crashed as int_d loaded (0x14067EDF6): the list of actions was in the block of the action's struct, where the game writes vtables over whatever is there. Lists of pointers belong in block type 7;
  the writer now refuses the other. The merged clothes: seen on Jason at the airport, right. The owner has seen it all work: rotors, clothes in all scenes and in play, and after saving and loading.
  The hotel scene and the first ride are at 20:00 (the owner: for the neon).

## The first mission, An Old Friend (27 December, seen and confirmed by the owner)

- `game/ride.scr`: Ken's car arrives at his office at 20:00, he gets out and runs off, the player has control; help, blip, marker before the hotel, look at its door, marker in the lobby, `int_b`, 7:30 in Tommy's room.
- The arrival is the scene `int_r` (`converter/scene_arrival.py`): car recording 2992 (`carrec.img`, an encrypted version 3 archive) at 1.15 speed, the script's three cameras, INTRO1 to INTRO4. The script makes the car
  (`schafter3` for the Admiral) and Ken with 0x04A80260 and 0x04BC8CF0, sits them in, and gives the car to the scene for 4.5 s. Ken's outfit: 0x03E8F5E0 finds it, the ped is made with it.
- `int_l` is only a sound, the storm warning R1_BD, played while the player sits in a car 14 to 24 s after he got control.
- Help boxes: the service that `make_services` keeps in ref_108 (`shared` 0x2a86, method 1: label, priority, ms, -1, 9, 0, empty box).
- Not as the original: no pink marker on the ground (GTA VI has none; a pink light instead), 0.25 s between the lines (the original waits for each to load), the title as a help box, no blinking radar (the blip blinks),
  no car radio station, the bed does not save yet. 0x04BC9550 is not DISABLE_ALL_CONTROL_ACTIONS, whatever lists say (sub_144BED200).
- First test: the arrival was left out, the help boxes were empty, the cameras looked anywhere, and an objective of the test markers was still on the map. Causes:
  0x04A8D750 and 0x04A83BF0 take 32-bit names; cars and people need 0x04461060, 0x044695E0, 0x04460770 with the 64-bit ones. A table's texts show by hash only once a script has asked for it
  (0x044CB470, joaat of the table's name). Angles are radians everywhere but in a field of view. The test markers are out; what a script leaves on the map outlives it, so `break_off_ride` clears up before a new game.
- Second test: cameras right; boxes still empty, arrival still left out. A request for a table (0x044CB470) that finds it not loaded lets go of it at once, so asking each frame may never load it;
  the help service asks properly, holds it and waits if its sixth argument names the table (`shared` func_3427dc). The arrival: run offline with a made-up game (`work/scenes/simulate_ride.py`, STORY_LISTING needed)
  the script plays all of it, so something in the game says no. Found: the car's role named no model; 282 of 287 vehicles that scripts bring in stock scenes name theirs. Now it does. Not proven to be the cause.
  If it fails again, a box shows a word of the game's own: Character (models), Car, Outfit, Driver (Ken), Vehicle (the scene).
- Third test: boxes empty, arrival left out, still. The boxes: a pack's `textdatabases_*` has three lists; the first is the tables that are always loaded and searched for a text without a table named
  (sub_14375B340, sub_1409B3270), the third is all tables, those of the first too. Ours was only in the third. Now in both; what the second test says of requests was beside the point.
  The arrival: cause still not known. `game/ride.scr` now goes on without what fails: Ken's usual clothes, no Ken, the car made without waiting for its model, and the script itself drives the car on the
  recorded way with the three cameras if the scene does not play (then without voices). `work/scenes/simulate_ride.py` runs all these cases offline.
- Fourth test, with the game's memory read (allowed by the owner): the causes of both. The car: byte 0x46 of what 0x04A80260 gets was 1, which means that the model's name is of 32 bits (sub_144AB91F0); 0 now.
  The boxes: our index of tables was loaded with all lists empty. vicerpf had changed only the first of each list's two sizes; they have to be the same (`converter/fix_text_lists.py`).
- Fifth test: the arrival plays. The boxes were still empty, and by the memory the index of tables was never handed over: the game finds it by a tag of its archive entry (column 0x90456C0FBC4D5746,
  value 0xD5C873E9070F64F7), which a file that is added does not get. Now ours takes the place of the stock index and is then renamed, and `build_scene_text.sh` stops if the tag or a name's hash is missing.
  Ken was invisible: the fifth argument of 0x04BC8CF0 means hidden (sub_144BED9C0). The storm warning is 11 dB louder, as the owner found it lost beside the engine.
- Sixth test: boxes still empty. By the memory our table is loaded with its texts, but the index still counts as empty, so the table is not in the list that is searched when no table is named (why is not known).
  The help service names none (`shared` func_34289f). `show_help` in `game/ride.scr` now builds the box itself and names the table in 0x037589B0, whose first argument it is. The service is no longer used.
- Texts: `converter/scene_texts.py` makes LINES.json for `build_scene_text.sh`.

## Next, in this order (the owner, 27 December), once An Old Friend is confirmed

1. Vice City on the main map and the minimap, in GTA VI's style.
2. Parked cars where the original Vice City has them.
- 27 December: the owner says that Ken is visible and that the rest of An Old Friend works. Open: whether the boxes that the script builds itself show their texts.
3. The missions the way Story000 has them (the owner): its graph, not our stages. In Story000 func_4347a makes the table (`s151c000` func_a8ded adds a node by its name, func_fded5 hangs what unlocks it on that),
   func_3eccf the story's steps, `shared` func_9c2e89 the runner. Ours are there but empty (`vice_city_missions`, 0, `StoryRunner`). An Old Friend becomes the first node, in place of the stages of `vicecity.scr`.
- 27 December: the mission's name shows as those of Story000 (the owner): the feed `hud/feeds/mission_name`, by `scriptbase` func_33f1e (native 0x044C1A30, kind 6) with the look 0x5C512FB8 and 4 s, as the player gets
  control. `s35b000` func_0b6e2 does it for Rockstar's. Vice City had it over the hotel scene. Not yet seen.
- 27 December: seen by the owner: the help boxes that the script builds show their texts.
- 27 December: seen by the owner: the mission's name shows as Story000's do. **An Old Friend is done**; next is the map.

## The map and the minimap (27 December, seen and confirmed by the owner)

- Settings: `data.rpf` `data/ui/loose/map/data/map_data` (PSIN, `vicerpf convert` makes XML of it). The map is 21504 x 24576 m from its north-west corner -14336, 13312, in 21 x 24 tiles of 1024 m; the origin is at
  column 14, row 13. Colours are in the same file. The edge comes from there. Our city is north of it: row 13 must become 18 and 24 rows 29 for an edge at 18432. Not yet tried.
- Tiles: models in `levels.rpf` `levels/americas/map/minimap`, named `minimap_n01e02_LAYER`: 3d01_water_std (all 504), 3d01_terrain_std, 3d01_routes_std, 3d01_buildings_std, 3d01_buildings_ind, 3d01_reflections.
  1,198 of 1,204 named. The 2,152 of `minimap_maps` are not known. sub_14168BD30 makes the names, sub_14168C1D0 the n01e02.
- `map_buildings` counts tiles by number (row x columns + column, by sub_14168BD30), so rows added in the north shift its numbers. To check: the lists of 137, 13 and 10 in `map_data`.
- `levels.rpf` e35bbde809a4d16a.rpf/d7daa4f068d0516b.zmt holds a 2048 x 2048 grid for -13000, -9000 to 7000, 11000 with -50 to 500: the heights, it seems. What uses it is not known.
- The owner, after the second test: Leonida stays on the map.
- Done: the grid keeps its size and moves north by 5 rows (row of the origin 18, north edge 18432). The loader mod's `minimap.rs` does it at 0x142A71BA1, between reading the settings and making the tiles, by `minimap.json`.
  It also makes the layer `buildings_ind` be drawn whole (kind 1, not 2), as `map_buildings` counts the tiles of the stock grid. So no building of ours can be picked out alone.
- `converter/convert_minimap.py` makes 142 tiles: 105 of sea, 15 with land, 9 with roads, 13 with buildings. Land and buildings are cut out of ground.raw; earth.raw (new, by convert_collision) says what is no roof.
  Roads come from the nodes, without side ways. `vi_map_tile.py` writes the files; test_map_tile.py makes stock tiles again: same fields, points and triangles. test_minimap.py checks ours.
- Colours: the second colour of a point is a number in the map's settings, the same as Leonida's for each kind.
- Open: whether tiles of an added archive are found (sub_142A5A7D0 seems to be for that); the map's view held to Vice City; names of streets and districts; landmarks; lanes; reflections; the three other states of the mountain
  tile n07w03 are by row 6 and column 11 of the grid, which is another tile now (the story sets them, so not in ours).
- First test of the map: crash 0x145312EFF as the first tiles loaded, so tiles of an added archive are found. The record at +0xB0 of a tile's model is 0x70 bytes and was written with 0x50, so the game took the next record for a list
  (+0x60 count, +0x68 list); the model's head is 0xE0, not 0xD0. +0x40 has a box for each piece of a mesh, now a real one. test_map_tile.py follows all pointers now and compares the size of every record. Not yet seen.
- Second test: tiles load, crash 0x142A6B820 on opening the pause map: it goes through the layer `buildings_ind` by building (list at +56, count at +64 of a tile of kind 2), and we had made it kind 1. And the view stopped at 10228.
  Now, in place of what is said above: the grid gets 5 rows more (29, 609 tiles) and all of Leonida stays; the kind stays; the tile numbers of `map_buildings` get 105 added as they are read (0x14168C087); the view's rectangle in
  `data/ui/loose/map/controllers/mapcontroller` (-12288, -8198 to 4096, 10228) reaches 18232, changed as it is read (0x145B21377). Not yet seen.
- To look at: `fog_data` covers -12288, -8192 to 4096, 10240 only.
- Third test: the pause map opens and shows the city, but the cursor is pulled back to 13182 north: 5050 inside of the rectangle's side at 18232. Where the 5050 comes from is not known (not in `mapcontroller`), nor whether it changes with the
  zoom. The side is at 23482 now, so that the cursor reaches 18432. Not yet seen. The dark area on the pause map is the fog of `fog_data`, which ends at 10240 north; left as it is.
- **What holds the pause map's cursor**: not the rectangle in `mapcontroller` (left as the game has it again; the 5050 above was chance). sub_1422C94E0 copies a box from 0x1491C1BA0 as the map opens, and sub_1422C76A0 clamps to it. The box is that of
  the navmesh `water_gps` (sub_140F91DE0), to 5118, 13182. The loader mod raises its north to 18432 at 0x1422C94E8. Not yet seen.
- Seen by the owner: the cursor reaches the city, and the map shows its streets and buildings. Open then: no GPS route to a waypoint, and streets with gaps.
- **GPS**: the route's slot is taken up at sub_142946270; sub_1429493C0 looks for the road next to the player and to the waypoint, and first moves both into a fixed box, to 4712 east and 10742 north. The loader mod takes the upper edges
  away (0x142949528). The road graph is the one that the police use. Not yet seen.
- Streets on the map: the land was over them at slopes. convert_minimap.py presses it down to 1 m under them. Not yet seen.
- 27 December: the owner confirms the map, the minimap, the GPS routes and the streets. **The map is done**; next are the parked cars, then the missions by Story000's graph.

## Parked cars (27 December)

- GTA IV's spots: field 4 of the header of a streamed `.wpl` counts them, after the placements, 56 bytes each: position, direction (x, y), 0, hash of the car, four colours (-1: any), flags, 0, 0. The city has 1,222, all with a car named.
- How GTA VI parks cars: a part `0xCED9A548` of a zone in the `gameshapes` files lists rows (0xB0ED90EE: middle, angle of the cars, kind, start, end, depth 5.5 m). The game fills a row with any cars of a set: which sets, by part 0xCDDAEE80, and how
  full, by part 0x1B317E14 (hours), both also in the overview `levels/americas/gameshape_extra/vehiclegen_americascommon_overview`. No row can name a car, so the script makes ours.
- `converter/parked_cars.py` writes the spots into `game/parked_spots.scr` (not published), with GTA VI's car for each from `converter/parked_cars.tsv`; `game/parking.scr` makes them within 130 m and deletes them beyond 145 m, 10 at a time, 60 at most. In the simulator all 56 at the busiest place stand; at 108 km/h 37 of 48 are there before the player is within 70 m. Confirmed in the game, with the locks.
- Cars with doors are locked with state 7, which the game sets on its own parked cars (sub_1409F0A80): it can be broken into, and the door then gets state 1.
- What a car is comes from its preset's spec (0x7204A391, an item whose 0x73B59518 is the hash of `VEHICLESPEC_<MODEL>_<BASE|POLICE|TAXI>_SPEC(_ITEM)`): `stanierg2` has 4 police and 3 taxi presets, `riot` 5 police ones. Colours of presets (0x5BDC13E3) are blue, green, red.
- The creation call needs no model request: it only asks whether the model is known. Its field +8 is a set of vehicles (weighted), not a preset.
- No match in GTA VI: the Stretch is an `emperor`, the Cheetah of the VCPD a plain `cheetah2`, the police's Pony a plain `youga2`, the Bus and the Fire Truck have the game's own look.
- For people who hang around, later: `levels/americas/scenario/scenarioregions` has 348,667 spots (0x12B53255: group, type, position with heading, hours).

## The mission graph (27 December)

- **Confirmed in the game** (27 December; read from its memory after finishing An Old Friend, and after loading the save): `game/graph.scr` runs Vice City's missions in Rockstar's runner; An Old Friend is the first node. `port/test_story.py` runs it on the libraries' real code
  (`port/alive.py`): new game, finishing, saving, loading, a save from the middle, one from before the graph, one of Rockstar's story. With a second node put in by hand it follows, also from a save made when there was one.
- `run_story` puts the runner together as `shared` func_9c2e89 does. Ours are the provider (interface 0x6eeb, from class 0x1c33), the definition (0x4992, from 0x39fb), the maker of steps (0x6ec2) and the state (from 0x3d85).
- Not everything goes through the definition: func_7b892a asks the engine's file what a node is before it starts it. It is called from the state's tick, in the same tick that a node ends. So the definition says that
  nothing follows any node, and `follow_finished_steps` starts what does.
- The runner saves the active nodes and forgets a done one; its list of finished ones is for nodes that end before all their inputs came. `keep_finished` puts ours in it, or a save from after the last mission would know nothing.
- The save has the graph's id (gate +0x10, +0x14). With another id, `provide_id` clears it and the runner begins anew; a loaded save without our id counts An Old Friend as done.
- A step (from `shared` 0x65ab) returns 0x3dfb when it is done at once, or 0x58ac and later calls that one's delegate at +0x10 with a 0x3dfb: {node, node, kind 0, output, 0}. `completed` is 0x362e5b2f.
- **How Rockstar's missions are made**, for the next step: a script of its own, with a class from `s35b000` 0x97. Each stage is a checkpoint with a place. `s35b000` func_18d77 fails it with a reason;
  `WorldEvents` func_02a9e shows Retry Checkpoint, Restart Mission, Quit Mission. Smallest example: `billionairevisitlawyer` (0x8b3000), 29 KB. `shared` func_87e415 is a minigame's screen, not this one.
- `shared` func_4b6dd1 starts a script (native 0x03DDF420). Tools: `research/graph/` (`cls.py`, `impl.py`, `owner.py`, `f.sh`).
- An objective on the map, as Rockstar's missions have it: BLIP_STYLE_OBJECTIVE, with BLIP_MODIFIER_OBJECTIVE (0xe80a86f4), and a route: native 0x045043D0 (0, blip), cleared by 0x044FCF20 (0). It is the player's own waypoint,
  so it is set once, after the blip has stopped blinking (`lead_to_blip`). Not yet seen.

## Cortez' yacht (27 December), looked up in the original, nothing built yet

- It is the boat `tuga` in vehicles.img (`tuga.wft`, `tuga.wtd`): 62.7 m long, 13.7 wide, the only one with Vice City's yacht textures (`yt_...`). `CORTEZ.sco` makes it at 54.0, -789.9, -3.0 with people on its deck, for the mission in
  which it sails (line 7919 of its text). `WORLD.sco` (line 1861) keeps it at the same place in the city outside that mission. It is not in the parked cars. `tuga2`, one of those (now `calder`), is another ship; `cl_yachtmdl` is a model ship in the club.
- The Party never makes it. Its scene on board, `law_1b`, has the set `cs_yachttings` (cutsprops.img), as `col_1`, `col_2` and `col_5a` have with `cs_yachttings2`. The party's marker is at 192.169, -827.01, 2.043.
- **A mission's script** (27 December; in the simulator `port/test_mission.py`, installed, not yet seen in the game): `stdlib/mission.scr` is our part of a mission, on Rockstar's class `s35b000` 0x97; `vc_the_party.scr` is the first with it,
  so far only its way to Rafael's. `game/launch.scr` starts it with the game's launcher (gamemodes func_154653, func_2bf2fb), without a budget: with one it turns away scripts of no category. `game/contact.scr` is the marker at Ken's office.
  It is not in the graph yet, so passing it is not kept.
  - The script's launch object holds the game's services; ours is empty. Passed is the result `shared` 0x3f85 with 4. A mission that is over waits until its launcher closes it (0x102c method 26, native 0x04461290: clean up and end).
  - Retry is the launcher's: it starts the script again with the stage's number, and the mission's flag 1 is set. Not tried yet.
  - `stdlib/common.scr` has what both scripts use. The text archive of the pack has its index under two names, neither with the tag by which the game would find it itself: `build_scene_text.sh`.

## Icons on the map

First try, 27 December 2026: the script asked for the icon and the loader mod gave it, but there was no picture. The map takes a picture only from a dictionary that is loaded already
(sub_141A2FED0), and does not look again. So `game/contact.scr` asks for `vc_blips` and shows the marker once it is there. Not yet seen.

- Vice City's 96 icons (`pc/textures/blips.wtd`) are in the map pack: `iv_pictures` takes them out, `build_blips.py` makes the texture dictionary `vc_blips` of them, `test_blips.py` compares
  what the pack has with the originals. Their names are the original's with `vc_` in front. The dictionary's layout is in `build_blips.py`.
- GTA VI has one table of icons and one lookup, 0x141CC3750 (hash to icon, 0 for none). The loader mod's `blips.rs` answers for ours, listed in `blips.json`: copies of `blip_mission_bg` with
  another dictionary (+0x08, 64-bit name) and texture (+0x40, joaat). +0x54 is the icon behind it.
- The game paints a blip's picture in the blip's colour. The eighth argument of 0x142A4A5E0 keeps a picture's own colours; the loader mod sets it for ours. 0x044BC410 is no colour, as was
  thought, but a position. Vice City's sprite 27, at Ken's, is `radar_roman`, the blue L; `radar_lawyer` is a tie.

## Missions on the map and in the Story tab

Installed 27 December 2026, not yet seen in the game.

- As Story000 does it: the graph starts a mission's node, the node's step switches the mission's entry on with 0x03CD6C10 (name, 1), and the game itself makes the marker and the rest.
  The entries are in `worldblips/discovery` (story000.rpf): groups, missions (name = label of the title, contact, titles, tags, place), contacts with their icon, and the logic that shows them.
  Rockstar's 192 story missions are in the group 0xBD255B9F; the look of one carries the tag "Story" (0x4A49FFAF).
- Ours is a second file of that name in the map pack: `build_offers.py`, one line for each mission; `test_offers.py`. Names are looked up in all such files.
  Groups are not merged: of two with one name the game keeps the first, and the missions of the other never get their group (sub_141EDF030). First try, 27 December: crash at 0x142EFEB95 for that.
  Ours have names of our own now; their field 0xB53667BE still says 0xBD255B9F, the story's. `test_offers.py` goes through both files as the game does and fails on the file that crashed.
- Second try, 27 December: loads, but nothing showed. Two causes. A state of the display logic (0xDF3E00D5, sub_142F05FD0) hides a mission that is not in the game's own list of missions, unless its
  field 0xE11EE890 is set; ours has it set. And an entry has flags (0x03CD8A00 sets one, 0x03CCE580 clears one): 7 and 10 hide it, and only with 8 has the map it under Story (`shared` func_4aa839).
  `make_story_entry` clears 7 to 11 and sets 8, as `s151c000` func_0f937 does.
- The Party is node 0x5EC70003, after An Old Friend. 0x5EC70002 was its first way alone; saves that have it get the whole one.
- A label without a table is searched in a list of tables that `vcint` was never in. The loader mod's `texts.rs` puts it there.

## The Party, whole (27 December 2026)

Played through by the owner on 27 December, and again in its whole form with `stdlib`: it works. In the simulator from start to end too (`port/test_mission.py`). `vc_the_party.scr` has seven stages, each a checkpoint: Ken's scene `law_1a` (18:40, the clock
goes back after it), to Rafael's, the suit (19:30) with the bike that stops there, to the yacht, `law_1b` on board (20:30), with Mercedes to the Pole Position (4:35), her goodbye.

- `stdlib/scenes.scr` plays cutscenes for the introduction and the missions, `stdlib/actors.scr` makes people and cars, `stdlib/talk.scr` says lines in play, `stdlib/companion.scr` is who comes along.
- Lines in play are scenes with a voice and a subtitle alone (`converter/scene_talk.py`). The bike's way is the scene `law_r`, from car recording 2993 (`scene_arrival.py`).
- The yacht (`tuga`) is a set of the scenes' pack, `vicecity_scenes_ship`, shown by the main script. A vehicle's geometry is in the whole of a .wft, not in its pieces. Its height, 2.0 m in Vice City's
  world, is by the feet and tables of `law_1b`. It does not sail.
- Stand-ins: Mercedes `cs_bianca_celestino`, Kent Paul himself, all others generic people by what their names say (`converter/cast.py`). The waiter who meets Tommy is a waitress (the owner). The suit: pastel blue blazer, white shirt, blue chinos,
  black loafers.
- `vcint` has 182 texts; its pattern is now a stock table with a larger map of labels. A mission's kind 2 makes s35b000 show its name as the script begins; ours is 0, and the name shows after Ken's scene.
- Money: `pay` in `stdlib/mission.scr`, as roguedeputystreetperformer func_09428 has it: award 0xE9458527 is a dollar, times factor 0x64C35A35, given by the player's awards (shared 0x6945 method 35).
- Weather of a cutscene: `Cutscene.weather`, by 0x03E920D0 and back by 0x03E83470. GTA IV's 0 is HIGHPRESSURE, 1 SUNNY. The change back takes some seconds; the original's is at once.
- An objective can have a picture (`Objective.icon`, SET_BLIP_SPRITE 0x044C29C0). Where the original blinks the radar the objective blinks (`blink_objective`), as scripts have no call that hides GTA VI's radar.
- The yacht is solid as it looks: kind `s` in city.tsv has a model carry its own triangles as collision, all of them metal. `test_ship.py` checks that who stands on it in `law_1b` has it underfoot;
  Diaz and his men in the stairwell are not quite on its steps, and his second man is 10 cm in the deck, as in the original.
- Not as the original: the bike's wheels do not turn while it is on its way.

### The end of a mission

As each of Vice City's scripts ends: TRIGGER_MISSION_COMPLETE_AUDIO(1), MISSION PASSED at 45% and the reward at 50% of the screen's height for 4 s, then the money. `stdlib/passed.scr` does it for any mission,
in the last stage that the library gives every mission (`MissionIsOver` in `stdlib/stages.scr`): the player is free meanwhile. A mission only says `mission_reward` and `finish_mission`;
`stdlib/README.md` has all that a mission is made of.

- The tune is MISSION_COMPLETE_01, bank MISSION_COMPLETE_1 of `gps.rpf`, waves HAPPYLEVELS6_LEFT and _RIGHT: 9.2 s of plain samples. It is the scene `t_passed`. It lasts longer than the words, so the main
  script closes a mission's script only 5.5 s after it is passed (`CLOSES_AFTER` in `game/launch.scr`); until then the same contact offers nothing new.
- GTA VI's scripts can draw no text in a font of ours, so the words are pictures, `vc_screen` in the map pack beside `vc_blips`, drawn with DRAW_SPRITE (0x03C07B10). `iv_words.py` draws them from the
  original's font as GTAIV.exe 1.0.7.0 does; the addresses are in it. They are made for 16:9 at 3840 by 2160. The reward is put together from a picture for each letter and one for its edge, so any
  amount can be shown.
- `test_words.py` compares what is in the pack. In the simulator: the words once each frame for 4 s, at the right heights, then the money, then passed; with $100 and with $12,050. Not yet seen or heard in the game.

### Crash as a mission starts (27 December, 12:58)

0x141CC36E9 from sub_143E09470, before any of the mission's own code: its library s35b000 was not loaded. The game reads each script's list of libraries from the pack's archive once and loses it when a game is
started or loaded again in the same session. The loader mod put back only the main script's. So a mission started after the session's first load worked, and after a second one crashed.
Now `build_pack.py` writes `scripts.json` with the libraries of every script of the pack, and the mod (`story.rs`) gives each one its list back. The file goes in the mod's folder with every build: a new mission
needs nothing more. In the mod's log: "2 of 2 scripts have their libraries".

### Everybody has one look (27 December)

The owner saw other people each time: a scene names a model and a look, and ours had only Ken's; without one the game picks any. A model's looks are in `packs.rpf/24d333737dd56bf5.zmt` (kitped_definitions): name (joaat),
weight, and whether it is ever picked at random. A look is a whole person: 1,061 of 1,072 models have as many characters in their kit as looks. Most are called `outfit_01` and so on. 1,402 of 1,431 looks in
2,740 scenes of Rockstar's are in the list of their model; those looked at of the rest are lead characters'.
`converter/cast.py` has who plays whom and in which look, `make_person_later` makes somebody with one in play, and `test_scene_pack.py` fails on anybody without one, or twice the same person in a scene.
`game_looks.json` (not published) is made of that file. The looks of generic people were picked by number, not seen; whether the owner likes them is open.
Kent Paul wears 0xCEF81632 (Cuban shirt, gold chain; the owner's choice) and Diaz is GTA VI's own `cs_ricardo_diaz`, one whole body with two materials (outfit_01 and 0xDF1EE101). `cs_bj` and `cs_phil_cassidy` exist as well.

### One command (27 December)

`build_all.sh` makes all three packs and the loader mod's files from the two games, with nothing else of ours. Where the scenes' stock files come from is in `converter/scene_templates.sh`.

### What an arrest or a death costs (27 December; in the simulator and installed, not yet seen in the game)

Vice City's prices, as the owner wants: arrest $100, 200, 400, 600, 900, 1,500 by the stars (one or none first), any death $100, never below $0. These are the first Vice City's; the NextGen scripts have none of their own, and its exe
was not looked at. From the wallet, and what that lacks from the bank. `game/fees.scr`: class `ViceCityFees` on gamemodes 0x13FB, made in `make_services`; it charges, then calls Rockstar's method with its fee switched off.

- Rockstar's own rule, now unused: all of the wallet, and 1.25% to 2.25% of the bank, $25 to $15,000 (gamemodes func_26a6a2 for an arrest, func_26ac96 for a death by the police, func_22dcf4 the share).
- Flags at 0x30 of the class: 0x80 makes an arrest free and 0x100 a death (`shared` func_4f7df3 sets both). Where Rockstar sets them, ours are free too.
- The event has the wanted level of that moment at 0x44, and the cause of death at 0x38.
- The money of `pay` goes into the wallet, in the same units: hangoutpartnerfreeroamintro @22ec gives the same award times 3 if there is less than 3 in the wallet.
- `port/test_fees.py` runs it with a purse that is counted, and Rockstar's rule as the control.

### Back Alley Brawl (27 December; played through by the owner in the game)

Ken's second mission, line 1320 to 2884 of LAWYER: `vc_back_alley_brawl.scr`, 13 stages, graph node 0x5EC70004, $200; `port/test_brawl.py` plays it through and fails it in three ways. The missions' simulator is `port/mission_world.py` now.
The owner chose Lance: `cs_jerry_turner` as he is, with suit, tie and glasses. His Infernus is `infernus2`; GTA IV's colour 112 is white, which no preset of it has: 0x04A7E390 adds a part to a car, here the paint shop's
VEHICLEMOD_CMN_MF_PREMIX_WHITE (0x04A86C40 gives a part's slot, 0x04A82780 what is in it, 0x04A8CF40 takes it off).
Scenes of the original's own data (`converter/scene_alley.py`): the chef on the phone and putting it away (`amb@payphone`; animations of play have numbers of few bits, which `iv_animation.py` reads now, and the bones of `componentpeds`),
and the car's recordings 2994 and 2995, played with the script's offset. A scene of a car takes the road from the recording: its height is right to about 5 cm.
Whether somebody is in a car: 0x04BF62C0 (or 0x04BF6260 for any car). 0x04BF5A80, IS_PED_IN_VEHICLE, was true in the game while getting in and false while sitting; its code asks for task 157 to run.
Not as the original: Lance slides over by GTA VI's own task, in the car's own seats; the phone is taken by looting the chef's body (0x03C0DE70: fully looted; no loot list of the game has a phone), as one on the ground, made with 0x04C12A70, did not appear in the game; a light is in the place of the markers; in the shop's texts the buttons are ours. HELP46 and 47 speak of GTA IV's slots for weapons.
Weapon 23 is VCNE's cleaver: GTA VI has one (WEAPONSPEC_MELEE_CLEAVER_01A). Open: Retry at each stage is written, but not simulated; Tommy wears what he has on, where the original's scenes always have him in the suit.

### Missions translated from GTA IV's scripts (27 December; in the simulator only, not installed)

`converter/translate_mission.py` makes a script of ours from a mission of a .sco: `iv_flow.py` finds its code, `iv_code.py` writes it as one function that a wait leaves and a number comes back to, `mission_tables.py` takes cast and scenes
from `missions/NAME.toml`, and `stdlib/iv` does what GTA IV's natives did. `converter/test_translate_mission.py` tests it on made-up scripts.
First one: Back Alley Brawl, compared with the one made by hand. `port/test_brawl.py` with VERSION=translated passes in all its parts, with two differences that it names: Lance has a Colt, and for 6 s after the attack begins nobody is
looked at, both as in the original. PART=retry plays each stage that Retry can begin with. `port/trace_mission.py` lists what two versions do, side by side. The camera angles worked out by hand and by the library are the same.
- GTA IV makes everybody at the start, far away. Here somebody is only a note until the player is within 150 m (`things.scr`), and goes away when the script puts him farther off.
- Orders are kept and given again when somebody stops; who is on the way for much too long is put at his goal; a passenger who is thrown out gets in again.
- Heights under 1.5 m do not count in distances, as the two games do not measure a sitting player the same.
- A loop of the original without WAIT takes a frame for each round.
- Not known in the game: whether 0x04BC94F0 takes the player's walking away (the library uses it where the original takes his control), and Retry.

### Ammu-Nation (27 December; in the simulator and installed, not yet seen in the game)

A shop of our own, by the owner's choice: `stdlib/shop.scr` for any shop, `game/ammunation.scr` the one at Ocean Beach, in Vice City's own room. Phil Cassidy stands behind the counter. Goods, prices and order are the first Vice City's there and
hang on the wall behind him: Colt .45 $100, Mac-10 $300, shotgun $500, Ruger $1,000, body armour $200. Stand-ins of GTA VI: military pistol, micro SMG, pump-action shotgun, sporting rifle, military vest (worn, by `clothes.scr`).
Paid in cash by `stdlib/money.scr`, which the fees use too; the amount goes through the game as FEE_WASTED_DYNAMIC, the only kind of fee whose amount a script says. `port/test_shop.py` plays it through.
Its help box changes without delay: a box with time -1 stays, and 0x044BD300(4, its number) takes it off at once (`change_help` in `common.scr`).

### Tommy's room (27 December; in the simulator and installed, not yet seen in the game)

`game/hotel_room.scr` with `stdlib/wardrobe.scr` and `stdlib/bed.scr`. The wardrobe (the one with two doors) offers the outfits that he has: classic Tommy, and the soiree outfit once The Party is in the
graph's list of finished missions, so nothing more goes in the save. The next one needs a set in `clothes.scr`, a text and a line in `make_hotel_room`. The bed: black, six hours, and the game's own autosave at once (`shared` func_66f0c9 on
the service that make_services gets from func_810209); it is the autosave's slot, not one of the player's choice. Open: after a save is loaded the main script takes him to wear the classic clothes, whatever he wears.
The hotel is on the map as Safe House whenever the player is free and in no mission, from the end of An Old Friend on, as `business_sale` of the original has it. 0x044C29C0 with 1 as its last argument also gives a blip the text whose label
is the icon's name; `MapIcon` in `common.scr` waits for the pictures, which a blip made earlier never gets.
Buttons (`stdlib/buttons.scr`): Enter takes, the menu's back button or that for cars leaves, A/D or the arrows change. Rockstar reads those of menus as group 2.

### All guns on the wheel (27 December; confirmed in the game by the owner)

`stdlib/gunwheel.scr`. The game has two wheel screens, made one after the other: the plain one (`gamemodes` func_203040, class 0x31d) and the trunk's (func_1b3469, 0x16bb). Both wait for the same button (0x047008ed) in a part of class `shared` 0x5fdb,
whose delegate at +0x30 says whether it may open: func_d9219 or func_0819c, the second only beside one's own car. We put our own there: the trunk's on foot, the plain one in cars. A gun that is swapped out is filed under 0xb0d77466 with the holder
inventory | 0x100, "in the trunk"; the list (0x17b2) has those only with +0x71 set, "his car is here", so we set that and call func_23a7f7, which makes it again. The chosen gun is drawn by us if the game does not.
The idea is VYNE's (git.gtahub.st/Anh/VYNE), which finds the screens in memory and opens the trunk's from outside; none of its code is used. Not taken over: its patch by which the last long gun can be put away with an empty slot.

### Which guns stay (27 December; confirmed in the game by the owner)

The weapon container of the player's inventory (0x03E89E30 with 1) has guns in three files: 0x7a78c04d for good (what Rockstar's shop uses, `shared` 0x86ca53), 0x1d2757a5 carried, 0xb0d77466 carried ones that were put away.
Both a gun from the street and one that GIVE_WEAPON_TO_PED gives come under carried (0x142EE4C60, 0x143705A20). So the shop files what it sold for good (`keep_gun`, 0x03E8AFA0 with a request of class `native` 0x9cc), and a death or an
arrest takes all other guns (`lose_street_guns`, from `fees.scr`), but not where a mission has switched the fees off. Knives, throwables and rounds stay. Guns bought before this count as from the street.

### How a GTA VI gun shop is made (27 December; read in its files, not used)

There are 24, all named `ammunation_BLOCK_sgNUMBER`; joaat of that is also the label of the name shown. Phil's Ammu-Nation is `ammunation_ss_72_sg11352` at -1792.8, -2462.6, 5.8.
Script: `worldshops` (0x3104000, on library s30bf000), shared by all kinds of shop. A shop is in these files (S = story000.rpf):
- **Room**: `levels/americas/gameshapes/americascommon` 8b661fde7ad273a2, kind 0xD52B2D2F as our own zones: a turned box (middle, turn, half sizes), the clerks by character name, the shop's name.
- **Event**: `levels/americas/worldevents/worldeventsstory000` 24d8a811d6e1dab7, kind 0xD74D16E6, 4,454 events: name, class `shop`, place. File type `WORLDEVENTS_FILE`.
- **Map icon**: `levels/americas/worldblips/discovery` 7770a5c1e0538492 and `levels.rpf/a45e03f9f92bed82.zmt`: everything/shops/kind, with place and clerks. File type `DISCOVERY_FILE`.
- `systems_gamemode_story000_data` 87b4d574e51be485: one name for each shop; `levels/americas/script_data` f686df80aea1bb66: two to four records each with place. Neither understood.
- **Stock**: `catalog_shop_sp` 09ff881e99295558: menus for each kind of shop, chosen by the script (s30bf000 @2091f: kind "Ammu-Nation" 0x11A918CA has 0x782D43DB). A list of 453 shops says only what each adds and leaves out;
  that of Phil's is 0x1B137A77: five more, three less. How a shop is tied to its list is not known.
- **Prices**: `catalog_price_sp` a2c9cfc80e5f57ee: costs in CURRENCY_CASH, with modifiers (0x10058D87 for guns). `catalog_sp` 9db3b26141d4e80c has the things themselves.
- Clerks are characters: `data/ai/persistentcharacters` 2ecbb68a25ad2b5a. `levels.rpf/eb2d6d2681ac8a78.rpf/6fb244a155f2aa25.zmt`: which clerks belong to an area. `stats_story000` e9512ea7a3eb8362 has lists of all shops.
- **The game's file types** for changesets: a table of 683 {name hash, number} in the unpacked exe at 0x62E30E0, hashed by joaat without lower case. `work/file_types.py` tries names on it.
Open: the counter's and the locker's places, whether the game takes a shop from a pack, and where the game decides that cash is "only for minor purchases": the owner wants everything paid in cash, as Vice City has no bank.

## Names of natives

- Every native has PengVIn's name (`crates/pengvin-runtime/src/native_catalog.rs`: name, hash, address); the arguments are in Kerosene's `sdk/vicehook/inc/natives.h`. Look there first, not in
  our own catalog. `port/name_natives.py native_catalog.rs script.scr...` renames what still has a name of ours; what is compiled stays the same.
- One exception, `OURS` in that file: 0x044c78b0 is TASK_FOLLOW_ENTITY for us. Theirs places a carried one on a mount; Rockstar's scripts walk up to somebody with it.
- 0x04bf5a80 is only for getting in, 0x04bf5b00 (IS_PED_EXITING_TRANSPORT) for getting out. Rockstar's scripts wait for the second one after TASK_LEAVE_ANY_VEHICLE.

## Rules for all missions, each from a fault that was seen in the game

| Rule | Where |
|---|---|
| Only enemies of the player have a gang's model: somebody of the model hates group 0 and nobody of it is in group 0. All others get `NO_GANG` | `describe_mission.py` enemies, `lookalikes.py` |
| Who hates a group attacks it by himself, gun drawn, from the range that the script gives, else 50 m | `iv/orders.scr`, `actors.scr` ready_for_fight |
| Who is in group 0 fights only the enemies and answers to nothing else | `actors.scr` fight_beside_player |
| Who has no group is nobody's enemy | `iv/orders.scr` iv_hates |
| Who is frozen and has a gun holds his place and shoots | `iv/people.scr` iv_FREEZE_CHAR_POSITION |
| Who gets out of a car gets no other order until IS_PED_EXITING_TRANSPORT is false | `riders.scr` WayOut |
| Natives by PengVIn's catalog, not by ours | `port/name_natives.py` |

## 28 December: 31 more calls of GTA IV's in `stdlib/iv`

- 20 more missions translate up to their scenes: S_BUD_1, 2, S_COK_3, S_HAT_1, S_JOB_4, 5, S_TEX_1, 2, S_CNT_1, S_BIKE_2, 3, S_CUB_3, 4, S_TAXI_1, S_KENT_1, S_PORN_1, S_BANK_1, S_ROCK_2, 3, S_ASS_1.
  They compile as test builds. Their scenes, voices and pictures are not made yet, and they are not in the story's graph. None was seen in the game.
- Orders are in `tasks.scr`, how somebody fights in `fighters.scr`, objects in `objects.scr`. A recorded drive's speed is baked into its scene; a speed that changes on the way stops the
  translator (S_COK_4 needs it).
- Not proven: the number of fire as a kind of damage (6, GTA V's); that every explosion looks like a grenade's. GTA IV's explosion 13 is played as 0.
- Objects are not seen: S_BUD_1's shop windows can be hit at their places, but nothing is there to look at.
- `cj_first_aid_pickup` heals fully. Its model is not among the converted things yet.

- 28 December, later: the 20 missions have their scenes (250), texts, map entries and places in the story, and are in the pack. Not seen in the game.
- The table of texts comes from c471367291c773f3 of the stock archive: room for 3,202 texts besides its own; the one before was full at 589.
- The graph has all of the original's story (`story_order.py`, `build_story.py`): 55 missions, 15 properties for sale and 4 jobs of businesses. **Nothing is linked past what is missing**: a
  node that is not converted runs like the others, nobody can finish it, and what follows it waits. So is a save from when it was linked past (`is_offered` in `game/graph.scr`).
- Properties: `stdlib/business.scr` is the sign, the purchase and what is shown then; `game/sales.scr` ties each to its node, so the save has what is bought and the graph what follows.
  `property_sales.py` reads places, prices, texts, cutscenes and shots from business_sale.sco. The first eight go on sale with Shakedown, the seven safe houses are from the start.
  Not made yet: their income, their garages, and the outfits that two of them speak of.
- **All 55 missions are translated** (28 December 2026). The last 25 needed 95 more calls: `engines.scr` (cars), `loads.scr` (objects that cars carry, garages), `checkpoints.scr`, `bodies.scr`
  (people), `controls.scr` (buttons, time, shots), `holsters.scr` (the player's weapons as scripts see them) in `stdlib/iv`. None of the 25 has been played. To be done by hand, mission by mission:
  objects that a car carries and their pick-up places are not seen; garage doors do not move; the clocks of bombs on the original's televisions, smoke and bursts of paper are missing; Martha's
  Mug Shot has a rifle for a camera (the original takes a photo as a shot at something unseen); a drive that changes its speed on the way has one speed; policemen near a place are only known by
  the stars; the revs of an engine are guessed from its speed; stand-ins for four vehicles (CAR_STAND_INS), of which only the ship is still to be ported.
- **Which vehicles are ported** (the owner's rule): one that matters to the story and has no match in GTA VI. All others are GTA VI's own. To be ported: the limousine
  (`vcstretch`, beige, 110, and `vclovecar`, dark red, 36), the 62 m ship (`tuga`), the RC helicopter (`tourmav`, 1.5 m, in Bombs Away and Demolition Man) and the RC plane (`rcbaron`). Until then
  stand-ins of the wrong size are there. GTA VI ships no RC craft: `vehicles_rc` is only a name in its index, so it is written anew too.
- **A new vehicle is written from nothing** (the owner: no donor of any kind, no Vehicle Forge, no vicerpf): `converter/build_vehicles.sh`. `new_car.py` writes the three models (bones, solid
  boxes and wheels, materials, meshes; the original's places and sizes from `original_car.py`), `new_car_records.py` the three files of records, with `record_file.py`, which writes any such file (tested on 996 of the
  game's: `test_record_file.py`). `check_vehicle.py` reads all of it back with OpenVI. What cars have alike comes from all the game's cars, by majority (`vehicle_model_laws.py`, `vehicle_record_laws.py`; what they write is never published).
  The limousine is installed so since 28 Dec, NOT YET SEEN in the game. Only its way of driving is one car's (`emperor`; the owner allows that and nothing else).
  A value that fewer than 20 of the game's cars have is not taken (`laws12_parts.py`; `one_car.py NAME` lists any). Shared things of GTA VI's: the engine's sound (8 cars), shaders, the glass' pictures.
  Who sits where is a rule of its own (`new_car_seats.py`: four seats, four doors, nobody close behind the front seats), added to a copy of the game's file of all such rules, `transport_metadata/#72f25cf18d1722c1`
  (147 rules, found by the car's field 0x2F19C989), which the pack mounts early as it does the index. The movements in it are GTA VI's for a front and a rear seat. Not yet seen in the game.
  Bones that the original has not are placed in metres from the front or the rear axle, by the end of their name: spread over the long wheelbase, the backs of the front seats came 1.7 m behind them.
  It has no crash simulation (no dents), no breaking panes, and no list of where its lamps glow.
- **The RC helicopter (`vcrcheli`) and plane (`vcrcplane`)** are made the same way since 28 Dec (`original_flyer.py`; `new_vehicles.py` says which vehicle is of which kind), NOT YET SEEN in the game. What the game's
  helicopters and planes have alike is found by the same two (`flyers`), their main rotor by `four_blades.py`. They fly as `maverick` and `mallard`. A turning rotor has a material of its own, `4dc0ac6a`, whose picture 0x346394EA is what is seen; the
  game shows the bones `rotor_main_slow_*` or `rotor_main_fast_*`, `prop_1_slow` or `prop_1_fast`. One seat, no door: `game/toys.scr` hides who sits in one, and the exit button puts him beside it, but in no mission.
  The first helicopter had no solid rotors and no bones of a tail rotor, as the original's model shows none; every one of the game's has `ROTOR_REAR` or `rotor_rear` as a solid part, and ours has the whole set now.
  Each blade has a hinge of its own (`rotor_main_fast_e`, `slow_e_01` and so on, on `ROTOR_MAIN_FLAP_E`), the hub is on `rotor_main_mast`: with all four blades on the south one's hinge the whole rotor tipped round.
  `four_blades.py` has the bones of the game's two four-bladed helicopters. A propeller is a solid part too (`prop_1`), with a mark of its own in the list of shapes; the first plane had none, and stood still.
  The rods for the blades' pitch are a full-size helicopter's, unseen: in the toy's size each blade rolled round itself, as the game moves the swash plate by metres.
  The game puts the middle of the weight where the *handling* says (`0x9044a6a6` of its part `b4e0f8b0`), wherever the model has it: the `maverick`'s is 0.5 m behind
  the toy's rotor and above it. So both have a handling of their own, written from nothing (`own_handling.py`): it names no other handling (parent 0), and brings all 20 (heli) or 18 (plane) parts itself.
  In each field stands what most of the game's 11 helicopter or 6 small plane handlings have, or the middle one (`vehicle_handling_laws.py`); mass, inertia, the middle of the weight and where rotors or propeller push are the toy's.
  It is a `HANDLING_FILE` in the pack, not `Persistent`, as the game's own is not. The game adds each such file to its list (title+0x1DFB0A0), the packs' before its own.
  Both loaded, and were far too strong: 1,200 and 700 kg with a full-size one's rotor, wings and engine in a toy of 1.5 m, so that they spun out (the owner). The numbers are real units: a blade's radius and width in metres, rotor speeds in radians
  a second (`0x38598d33`), and lift goes with speed^2 * radius^3 * width. Weight over that is 0.04 to 0.13 for the game's helicopters, 0.08 to 0.35 for its drones, 1.6 for its small planes. So now they are models of 5 and 3.5 kg, with
  everything where it is seen: rotor 0.83 m at 130, propeller 0.18 m at 400, wings, tail and legs in the same scale (`FIN_SCALE`). `rotor_scale.py` has the game's in a table.
  At 5 and 3.5 kg neither left the ground. The force of a blade is at title+0x523EA30: 0.6 * (speed * radius * 0.5)^2 * radius * width * lift, which is 0.092 a degree; the angle with no key held is what hovers in all the game's helicopters.
  By that they had lift enough for themselves, not for a person; that the hidden one's weight counts is guessed, not found in the code. So they keep their weight (the owner), and rotor, propeller and wings lift 85 kg; `TURNS_AS` makes them hard to turn to match.
  With that lift the helicopter took off (the owner), and turned round and round. The main rotor's twist is a number of the tail rotor's drive (`0x56eda2e2`, 20 in the game's helicopters) times the tail rotor's push (title+0x15ACB20), and a toy's short
  tail has an eighth of their resistance to turning. With 0 there, and a rotor under 2 m, the game gives no twist at all, as for its drones. NOT YET SEEN so.
  The full-size rods had taken the bones of the blades' outer halves with them, 4.1 m from the hub, and with them their solid parts (the owner ran into them): these are at the toy's size now, and the check looks for any such.
  Then it flew the mission, but swung too much for its size (the owner): it leans less far now (`TILTS`) and loses speed and turning by itself (`SLOWS`: `0x5a80b404` and `0xb32ce7ce` of the body, by their order those of GTA V's damping). NOT YET SEEN so.
  That changed nothing that he could feel. As a rotor tilts the game moves the point that it lifts at by 11.25 m times the tilt (title+0x3BB2C0), and turns the body by that, times `0x92b6553f` of `0x7476cfc1` and `0xd87665d6`: 25 times too much for a toy.
  With 0.04 of both and a fifth of the blades' change he could not pitch at all, and it still flipped over sideways at once (the owner): undone. So they do turn it forward and back; what rolls it is something else.
  Nothing in a handling limits how far a helicopter leans: from the keys to the rotor (title+0x2CD640, +0x2CB1A0) there are speeds and strengths alone (`0x6c708638`, `0x74e486b1`: degrees a second that the rotor tilts by). So game/toys.scr keeps the toy within 20 degrees.
  SET_ENTITY_ROTATION stops an entity dead (the owner saw it): its speed is read before (0x03c0a880) and given back (0x03c14f10).
  The game finds everything in such a file by two numbers in its section LRSC: the starting table (+24) and how many tables there are (+68). Both were first left as in the game's file (62 and 120): with the first wrong it read an
  empty list and the spawn crashed (title+0x54D0809), with the second wrong it looked for the list 58 rows further on and crashed as it started (title+0x4FCEED4). OpenVI's reader uses neither and saw nothing wrong;
  `own_handling.as_the_game_reads` uses them alone, and the pack's check compares it. Maps (field kind 0x75) are written by `record_file.py`. NOT YET SEEN in the game.
  A script that puts the player into a car at once (`iv_WARP_CHAR_INTO_CAR`, or `iv_TASK_ENTER_CAR_AS_DRIVER` while he is hidden) did nothing: he has no `made`, and nothing tried again when the car came. `iv_put_player_into_car` does it each frame until he sits. NOT YET SEEN.
  What they carry and blow up (`dynamite`, `barrel1`, `vc_rc_bomb`) is shown by scenes, as the briefcases are: `[objects]` in a mission's description, a scene `o_NAME`, `scene_of_object`, and `iv_tick_props` in stdlib/iv/pickups.scr, which moves the scene along
  with the car that carries it. Made with CREATE_OBJECT_NO_OFFSET instead, none appeared (the owner). They are not solid. NOT YET SEEN so.
  Demolition Man and Bombs Away have the helicopter; no mission has the plane.
- The limousine works in the game (the owner, 28 Dec), both of them; its wheels seem to float a little, which is good enough. The first build crashed as it loaded (title+0x4DA6315, a pointer of 0x40490FDB00000000): the head of a drawable's limits (+0x90) is 0x70 bytes, with lists at 0x20 (items of 0x90), 0x30, 0x40, 0x50 and a text at
  0x58; ours was 0x40, and the game took a door's angle for the text. In such a crash the register with the slot, less the page of r14 (the file's start), is the offset in our file: `at_crash.py OFFSET`.
- Its second crash was at the spawn (title+0x54D0809): the car's field 0xEC41BD9C is its handling, by a name in `data/vehiclehandling`, and so are 0xFB1F80FF of its look and of its choice of parts; ours had the car's own.
- Then it was seen, with its own body, at half its size, and its rear wheels turned it on the spot. A bone's own matrix has two numbers in the spare places of its second and third row, 1 + t and -t, t being the sum of its diagonal
  (all 691 bones of two of the game's cars); ours had 0, but that did not change the size either. What says how a mesh's corners move is at +0xC of its draw data: the count << 8, with 0x80 where each corner has one bone and no
  weights (all 371 meshes of four cars), and 0x80000000 for a car, as 0x40000000 in the first word of the data itself. Ours had none of the three; with them the limousine is as large as it should be. And 0x20000 in that first word says that the bone numbers have two bytes, not one (all 37 meshes looked at): without it every
  other corner went to bone 0, so a door tore as it opened and the wheels were in spikes. A car's mesh also has 4.0 at 0x7C of its data, the range of its second places (slot 33), whatever its length: that
  alone changed nothing. And whatever a bone hangs on is part of the way it faces: the rear wheels lay across, as their axle does in most cars, though ours hang on the car itself. `check_vehicle.py` looks at both.
- Its third crash came after some minutes (title+0x4DA5BEE): the u16 at +0x76 of a skeleton is the number of its bones with flag 18 (all ten cars looked at), for which the game keeps room; ours had 33, a guess.
- **A car has three files, not one.** The field 0x42A27F04 of its record in `vehicleinfo` lists the others by number: its surfaces (0xF14244FD, 256 materials that corners' colours choose), its volume for water and air
  (0x9DB7742E) and, for most, its measured speeds (0xB027D799, left out). Their records have the car's own name as their number. Our renamed cars still listed the donor's files, with the donor's name in them, and were
  shown as a crude sedan, the shape in the donor's far model; most likely for that, which the first look in the game has to show.
- Materials of the cars: `29648098` is solid with a picture of its own (its glow, `emissivemultiplier`, is 1 and has to be set to 0), `412da645` is for badges only (pass 3, laid over what is there), `fa9cc069` is glass and
  takes its look from the table of surfaces. The game's bodies have `4aa38282`, which has no picture of its own.
- **The crash cage**: the farthest model of the game's cars has a cage of cells, and each bone's place in it. From the first hit on the game puts seats, doors, hood and trunk where the cage has them. Ours has none.
- The first of these crashed at the spawn (title+0x528A1F7, as the model loads): a car's drawable has a table at +0xB0 with an entry for each mesh, and the game copies as many meshes to its stack as the table
  says; ours was still the donor's, for 32 of our 92. `new_car.py` writes it. Every car of the game has it, the city's models have none. Each level of detail needs meshes of its own, and each mesh its own number.
- A new car's three models are joined by two records (0x06B510A2 and 0x35113883). In a file of their own, listed in the index's list 0x7DF6A53C as the game's classes are, they did nothing.
  They go first into the car's own file, where both earlier limousines had them, which showed their models.
- An archive for PengVIn has its table unencrypted (first part's kind 0x7FFF, u16 at 0x2E 0); OpenVI's identity form is for a patched larp only. A model's row lists its textures as places in the archive's
  sorted list (part 4); without it a model is black.
- The pack `vicecity_vehicles` is mounted at `GROUP_EARLY_ON`, before the game's own, for its index to count; its textures later, at `INIT_LEVEL_WITH_MAP_UNLOADED`.
- What blows up in a cutscene is in its .cut file, each blast with its time and place: `stdlib/blasts.scr`. The building site (destr1, Demolition Man) and the factory (destr2, Trojan Voodoo)
  change to their ruins 0.4 s after the last blast (`ruin_in_scene`, the names in `mission_tables.py`), stay so once the mission is passed, and stand again after a try that was not
  (`tick_buildings` in `vicecity.scr`, by the graph). It asks the graph all the time, from 3 s after a mission on: asked once, as the mission ended, the site stood whole again (the owner). Their hundreds of flying parts are left out.
- Rub Out and Trojan Voodoo have a scene after the test for a failure, only for who has passed (`ending_of`). A text in the middle of the screen is a headline (`headlines`).
- A mission begins behind all tests whose other way leads out of it, and ends before the first of several tests for a failure (`describe_mission.py`).
- The original's hours by our sun (`stdlib/world.scr`): GTA IV's sun is up from about 6:00 to 20:00 (timecyc.dat), GTA VI's as its natives 0x03c0c8b0 and 0x03c0c910 say for the day. A time of
  the original's (scenes, missions, the morning after the hotel) becomes the one at which the sun stands as high here: `set_original_clock`. `iv_GET_TIME_OF_DAY` gives the original's time
  for ours, so that a mission can give it back. The ride to the hotel keeps the owner's 20:00. Not yet seen in the game.
- Time of day (`stdlib/timelapse.scr`): no native does a timelapse; Rockstar's scripts let the clock jump on a black screen. Ours moves it a little each frame with ADD_TO_CLOCK_TIME, seen from
  60 m over the player towards the middle of the city, 7 s, can be skipped. `mission_time.py` finds the missions that need it: those that set the clock and never give back the player's own
  time (Four Iron, Two Bit Hit, Rub Out, Publicity Tour). Within half an hour of the time there is none. The HUD stays on: scripts cannot hide it. Not yet seen in the game.
- Loading a save (`game/loading.scr`, spots in `homes.zmt`): he goes on at the bed or door where it was made (his, within 10 m), else at the safe house bought last, else in the hotel. The save's
  list of finished nodes is in the order in which they were finished, so it says which was last. The game's own spawn puts him there; our script moves nobody after a load. Two things were in
  the way: the provider's check against Leonida's map (+0x2e8) was still on for loads and refused every spot of ours, which a move afterwards hid; and the progress may be read later than the
  spawn asks, so the spawn (`s151c000` 0x1723, method 4) waits for it, 900 frames at most. Not yet seen in the game.
- Saving there: `game/homes.scr` and `stdlib/bed.scr`, from save.sco by `save_places.py`. A safe house saves as he walks to its door and has the tape on the map; a business, and the mansion
  after Rub Out, has a bed with a button. The original marks neither; ours have the light that all our markers have.
- A mission's name is what it says itself as it opens: what it prints (PRINT_BIG), or the name of its own texts (LOAD_ADDITIONAL_TEXT). Never its place in the script: Avery's second is
  TEX_3, Demolition Man, which is not converted yet; his third is TEX_2, Two Bit Hit.
- A mission begins where the script sets shared 10 to 1. V.I.P. begins at the wheel of a Kaufman cab (`begins_in`, stanierg2: the police's car is the same model).
- GTA IV's missions ask for passenger seat 3, one more than a car has (0 to 2): the man stood still (The Chase, the owner; he is to get into the buggy `bfinjection4`, the scooter `aphid` is the player's). A seat that the vehicle lacks becomes the one beside or behind the driver (`iv_rider`).
- Phnom Penh '86 left the player standing outside: it gives him 1 ms to get in, which means at once. The owner wants its helicopter as in Rockstar's billionairepenthouse: a `seasparrow`, the player in seat 2 at the
  gun on its side, set up as Jason is in "Attack the penthouse" (`stdlib/iv/gunners.scr`). GUN_TURRET_DEFAULT is the nose gun's weapon and the side gun's too (record 0xAA5DA0EA of `common_vehicle`: seat 2, 45 degrees each way);
  he has to hold it, or the gun only points forward: the mission gives him a rifle.
- The side gun's mount (`seasparrow_turret_mount_lf`) has the joints turret_1base and turret_1barrel and two grips, which its record names. In our mission it never turns, and bullets go up to 45 degrees off it (the owner). Limits of 180
  degrees did not help and are taken out again. The owner wants it done exactly as billionairepenthouse does. All its functions about the helicopter: `heli_functions.py` writes them, word for word (49, all read). Brian's helicopter is the seasparrow (named 0x55E5C0AF, seat 2), Mendez's the buzzard (0xF8DCFFD7, seat 3);
  Jason (0x7FCF05DF) flies, Lucia (0xDBDF920D) is at the gun. What ours lacks: the helicopter is loose, FREEZE_ENTITY_POSITION 0 before each flight, never attached; _PUSH_INPUT_CONTEXT(0xDEE12E06) in each frame of the flight (func_43694, func_46ded);
  on the helicopter 0x04A92B00 (1), 0x04A7E1C0 (0, 0) and (10, 0), 0x04A80870 (1), 0x04A930A0 (0), 0x04A95010 (1), script flag 64, engine on and 0x04A8FC00 (func_1db24, func_27625); _SET_PED_BEHAVIOUR_FLOAT_0 (0.33) on both people. Its order: seat 2; GUN_TURRET; until the player is
  free, each frame, 0x04A94E00 aims that seat's gun 2 m ahead and 0x03CCDB70 turns the camera to the helicopter's heading (func_1c5d3); 0x04A8FBA0 (0) as it flies; the pilot flies route 0x90040012 by task 209 (0x04A95DE0, func_40c21).
  Ours has all but the last: our scene moves the helicopter. A route is {points, u16 count}, 80 bytes a point, its place first; where the game's own routes lie in the archives is not found yet.
- The side gun turned by some 5 degrees only (the owner), though its record has 45. In the exe the mount is turned by a motor on a joint of the vehicle's physics (sub_1402D0B80, sub_1402D1A50), while the bullets go by the aim itself.
  So the helicopter must be loose: a scene moves an unseen carrier, and the helicopter flies after it by SET_ENTITY_VELOCITY (`stdlib/iv/carriers.scr`). Fastened to the carrier it did not turn. Not seen in the game yet.
  Phnom Penh '86 goes by the flight's exact way: seven boxes in their order, then Lance below 10.0 m; recording 3018 comes down to 9.77 for some 5 seconds and flies off again (`flight_gates.py`). So the script is told the carrier's place
  for all aboard (iv_flies_with_carrier). The player is told to leave once the gunner's settings are off, and is put beside the helicopter after 2 seconds; back in he is put at the gun at once.
- All of the mansion's men lay dead as they came (the owner): health 100 is one hit from death in GTA IV, and `iv_dress_health` made it none at all. With a tenth of the full one they still lay dead (the owner), so who has 100 keeps GTA VI's own health. If they are dead even so, it is not the health: look at a fall as they are made.
- Then he sat in the pilot's seat (the owner): the seasparrow's gun and its seat (0xF5E5E3F1, number 2; number 3 of a `buzzard`) are an optional part, 0xAE115261, which only its look 0xEF78C8C6 has. Without it the game refuses the seat silently
  (0x04BF8EA0), my way out sat him in front, and that seat slides over to the pilot's. A vehicle's seats are in the sitting rules (`new_car_seats.py`, by its field 0x2F19C989), its parts and looks in its own vehicleinfo. Not seen in the game yet.
- He still stood outside: the script starts the helicopter's drive and seats him 10 ms later, when our scene already has the helicopter, and `iv_are_all_aboard` did not wait for the player. Now it does, and an override seats him before the drive. Not seen in the game yet.
- After a cutscene the player stood at the marker, turned the wrong way (the owner): he is put back where he was as it began, and his heading had not been noted. Who still has to be put into a vehicle is left alone.
- Drivers obeyed the traffic lights in a chase (the owner): the style that a mission asks for was ignored. `iv_driving_style` gives GTA VI's for it, from Rockstar's scripts here: 0x00100014 drives the getaway in vanloadrobberymotherdaughter (32 m/s, once the partner is aboard), vehiclehitsquad, dirtracerfinale; 0x00104087 is ordinary driving.
- A passenger whose driver has an order to drive to a place fights from his seat (`iv_rides_along`); he used to be told to get out first. That combat attribute 3 keeps him aboard is GTA V's numbering, not checked here.
- The Chase crashed (title+0x51B9CA0) as the man on the roof was to aim: _TASK_FROM_PARAMS_STRUCT (0x044c8cf0) reads its order 16 bytes at a time, from an address that has to be a multiple of 16, and ours was so by chance only. Both that give it one, `iv_use_gun`
  (tasks.scr) and `iv_aim_at` (holsters.scr), have two orders 13 slots apart, and `iv_readable` takes the one that is right; the first fix had left out the second, and it crashed again. The request to fall (bodies.scr) has such values too, and does the same.
  Chosen by an `if` between two calls the compiler had put both in one place: look at the slots in the .sasm (op22).
- **30 December 2026** `build_all.sh` builds everything from the two games, given as VICE_CITY and GTA_VI. Before, the missions and the vehicles were put together by scripts outside of this repository. The vehicles' pack is
  the same to the byte as the one that was played. One-off tools that the notes name without a folder (`at_crash.py`, `heli_functions.py`, `flight_gates.py`, `rotor_scale.py`) are not part of the build, and not here.
