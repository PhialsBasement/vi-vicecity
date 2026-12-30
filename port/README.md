# From Story000 to our source

`port.py` reads the parts of Rockstar's main script that are not the story (255 functions, 46 classes) and writes them as `game/services.scr`,
source of our own language that `scrcc` builds. It has been run; change `game/services.scr` by hand from here on, or change `port.py` and run it again.

| File | What it does |
|---|---|
| `lift.py` | one function: instructions to statements |
| `render.py` | statements to text: fewer variables, declarations, classes, natives |
| `port.py` | which functions, their names, and the four places where Vice City's story takes Rockstar's place (`VICE_CITY`) |
| `machine.py`, `check.py` | run each original function and ours side by side with the same made-up answers from the rest of the game, and compare all they do |
| `alive.py`, `test_story.py` | run our script on the libraries' real code, objects and all: the story's graph through new games, saves and loads |
| `test_fees.py` | what a death and an arrest cost, by the wanted level, with Rockstar's own rule as the control |
| `test_shop.py` | Ammu-Nation: look, buy, too poor, leave |
| `test_business.py` | the print works: not on sale yet, too poor, on a mission, bought, shown |
| `test_daylight.py` | the original's times of the day by GTA VI's sun, and back |
| `test_timelapse.py` | the hours running by before a mission: the clock, midnight, skipping, when there is none |
| `test_loading.py` | where a loaded save goes on, and that the spawn waits until that is known |
| `test_homes.py` | saving at the door of a safe house and at the bed of a business, and the tape on the map |
| `test_room.py`, `pretend.py` | the wardrobe and the bed; the made-up player for both tests |
| `test_gunwheel.py` | the weapon wheel with all guns, on the game's own two screens |
| `mission_world.py`, `test_brawl.py` | a mission and the main script together; Back Alley Brawl played through |
| `test_owned_guns.py` | bought guns stay, those from the street go with a death or an arrest |
| `check_classes.py` | compares our class records with the originals: size, references, interfaces, flags, methods |

`make_services.sh WORK` does it all; `build_all.sh` calls it. By hand, with OPENVI, RPF9_VM_CFG and RPF9_SCRIPT_ARCHIVE set:

```
scrasm_dis VM.cfg 0x2bdd000.bin story.sasm; export STORY_LISTING=story.sasm
python3 check.py vicecity.bin vicecity.sasm stdlib/common.scr,stdlib/scenes.scr,stdlib/actors.scr,game/start.scr,game/respawn.scr,stdlib/money.scr,stdlib/owned_guns.scr,game/fees.scr,vicecity.scr,stdlib/clothes.scr,stdlib/buttons.scr,stdlib/shop.scr,stdlib/wardrobe.scr,stdlib/bed.scr,stdlib/gunwheel.scr,game/ammunation.scr,game/intro.scr,game/ride.scr,game/parking.scr,game/parked_spots.scr,game/story.scr,game/graph.scr,game/hotel_room.scr,game/launch.scr,game/contact.scr,game/services.scr
```

`names.tsv` has the names of the numbers that Story000 uses, and `native_names.tsv` what our scripts call its natives where OpenVI has another name.

Expected of `check.py` on our script: 4 functions differ. `f_33530` (start place) and `make_services` (starts as Jason, no story) are changed on
purpose; `f_2bc03` and `f_336cd` read past the end of a list whose length the check makes up. `STEPS=60000 ACTIONS=20000` runs the longest ones to the end.
