// The height of the ground, for each metre: the game takes the depth of its water, and so its waves, from it.
#pragma once
#include "vi_collision.h"

enum { GROUND_ACROSS = 12 * 512, GROUND_DOWN = 13 * 512 };        // metres: whole tiles of the game's grid

typedef struct {
	float west, north;                   // the corner of the first metre; the rows go south
	float *highest, *lowest, *under;     // surfaces in each metre; under: the highest that is not above the sea
	uint8_t *in_sea;
	uint32_t *material;                  // of the highest surface
} Ground;

int ground_start(Ground *ground, float west, float north);
void ground_add(Ground *ground, const ViTriangle *triangle);
// Marks where GTA IV has the sea, from its water.dat; move: where its 0, 0, 0 goes. Returns how many areas it read.
int ground_read_sea(Ground *ground, const char *water_dat, const float move[3]);
// Writes the heights as the game stores them, 16 bits each. Under a bridge that is the sea floor.
int ground_write(const Ground *ground, const char *path);
// Writes the lowest surface of each metre in the same form, for plan_water.py: a floor under a roof, or -300 m.
int ground_write_floors(const Ground *ground, const char *path);
// Writes a byte for each metre: whether its highest surface is earth or a street, and so no roof. For convert_minimap.py.
int ground_write_earth(const Ground *ground, const char *path);
void ground_free(Ground *ground);
