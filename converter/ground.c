#include "ground.h"
#include <float.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>

enum { CELLS = GROUND_ACROSS * GROUND_DOWN, CORNERS = 4, CORNER_FIELDS = 7, MOST_STEPS = 65535 };
static const float SEA = 0.3f, SEA_OF_GTA_IV = 1;                    // metres
static const float NO_GROUND = -300;                              // metres: what the game's own map has where there is none
static const float DRY = 2;                                       // metres: the least where GTA IV has no sea, for a sunken square stays dry
static const float LOWEST = -800, RANGE = 1600;                   // metres, of the stored numbers

int ground_start(Ground *g, float west, float north) {
	*g = (Ground){west, north, malloc(CELLS * sizeof(float)), malloc(CELLS * sizeof(float)), malloc(CELLS * sizeof(float)), calloc(CELLS, 1), calloc(CELLS, sizeof(uint32_t))};
	if (!g->highest || !g->lowest || !g->under || !g->in_sea || !g->material) return 0;
	for (int i = 0; i < CELLS; i++) g->highest[i] = g->under[i] = -FLT_MAX, g->lowest[i] = FLT_MAX;
	return 1;
}

static int clamp(float v, int most) { return v < 0 ? 0 : v > most ? most : (int)v; }

static void add_height(Ground *g, int cell, float z, uint32_t material) {
	if (z > g->highest[cell]) g->highest[cell] = z, g->material[cell] = material;
	if (z < g->lowest[cell]) g->lowest[cell] = z;
	if (z <= SEA && z > g->under[cell]) g->under[cell] = z;
}

void ground_add(Ground *g, const ViTriangle *t) {
	float x[3], y[3], z[3];
	for (int c = 0; c < 3; c++) x[c] = t->corner[c][0] - g->west, y[c] = g->north - t->corner[c][1], z[c] = t->corner[c][2];
	float area = (x[1] - x[0]) * (y[2] - y[0]) - (x[2] - x[0]) * (y[1] - y[0]);
	if (fabsf(area) < 1e-6f) return;                              // upright: it covers no ground
	int left = clamp(ceilf(fminf(x[0], fminf(x[1], x[2])) - .5f), GROUND_ACROSS), right = clamp(ceilf(fmaxf(x[0], fmaxf(x[1], x[2])) - .5f), GROUND_ACROSS);
	int top = clamp(ceilf(fminf(y[0], fminf(y[1], y[2])) - .5f), GROUND_DOWN), bottom = clamp(ceilf(fmaxf(y[0], fmaxf(y[1], y[2])) - .5f), GROUND_DOWN);
	for (int row = top; row < bottom; row++)
		for (int column = left; column < right; column++) {
			float px = column + .5f - x[0], py = row + .5f - y[0];
			float b = (px * (y[2] - y[0]) - py * (x[2] - x[0])) / area, c = (py * (x[1] - x[0]) - px * (y[1] - y[0])) / area;
			if (b < 0 || c < 0 || b + c > 1) continue;
			add_height(g, row * GROUND_ACROSS + column, z[0] + b * (z[1] - z[0]) + c * (z[2] - z[0]), t->material);
		}
}

static void mark_sea(Ground *g, const float low[2], const float high[2]) {
	int left = clamp(low[0] - g->west, GROUND_ACROSS), right = clamp(high[0] - g->west, GROUND_ACROSS);
	int top = clamp(g->north - high[1], GROUND_DOWN), bottom = clamp(g->north - low[1], GROUND_DOWN);
	for (int row = top; row < bottom; row++)
		for (int column = left; column < right; column++) g->in_sea[row * GROUND_ACROSS + column] = 1;
}

// A line has the four corners of a box, each x, y, z and four more numbers. Water at other heights is a pool or a lake.
int ground_read_sea(Ground *g, const char *path, const float move[3]) {
	char line[1024];
	int areas = 0;
	FILE *f = fopen(path, "r");
	while (f && fgets(line, sizeof line, f)) {
		float v[CORNERS * CORNER_FIELDS];
		char *at = line, *end = line;
		int count = 0;
		for (; count < CORNERS * CORNER_FIELDS; count++, at = end) {
			v[count] = strtof(at, &end);
			if (end == at) break;
		}
		if (count < CORNERS * CORNER_FIELDS || v[2] != SEA_OF_GTA_IV) continue;
		float low[2] = {FLT_MAX, FLT_MAX}, high[2] = {-FLT_MAX, -FLT_MAX};
		for (int c = 0; c < CORNERS; c++)
			for (int a = 0; a < 2; a++) low[a] = fminf(low[a], v[c * CORNER_FIELDS + a] + move[a]), high[a] = fmaxf(high[a], v[c * CORNER_FIELDS + a] + move[a]);
		mark_sea(g, low, high), areas++;
	}
	if (f) fclose(f);
	return areas;
}

static float height_of(const Ground *g, int cell) {
	if (g->highest[cell] == -FLT_MAX) return NO_GROUND;
	if (!g->in_sea[cell]) return fmaxf(g->highest[cell], DRY);
	return g->under[cell] == -FLT_MAX ? g->lowest[cell] : g->under[cell];
}

static float floor_of(const Ground *g, int cell) { return g->lowest[cell] == FLT_MAX ? NO_GROUND : g->lowest[cell]; }

static int write_heights(const Ground *g, const char *path, float (*height)(const Ground *, int)) {
	FILE *f = fopen(path, "wb");
	if (!f) return 0;
	int good = 1;
	for (int row = 0; good && row < GROUND_DOWN; row++) {
		uint16_t line[GROUND_ACROSS];
		for (int column = 0; column < GROUND_ACROSS; column++)
			line[column] = lroundf(fminf(1, fmaxf(0, (height(g, row * GROUND_ACROSS + column) - LOWEST) / RANGE)) * MOST_STEPS);
		good = fwrite(line, sizeof line, 1, f) == 1;
	}
	return !fclose(f) && good;
}

int ground_write(const Ground *g, const char *path) { return write_heights(g, path, height_of); }
int ground_write_floors(const Ground *g, const char *path) { return write_heights(g, path, floor_of); }

int ground_write_earth(const Ground *g, const char *path) {
	static const char *const EARTH[] = {"ROAD_TARMAC", "ROAD_TARMAC_MARKING", "ROAD_COBBLESTONE", "ROAD_DIRT_TRACK", "TERRAIN_SAND_LOOSE", "TERRAIN_GRASS_LUSH", "TERRAIN_GRASS_SHORT",
		"TERRAIN_ROCK_MOSS", "TERRAIN_ROCK_HARD", "TERRAIN_GRAVEL_SMALL", "TERRAIN_CLAY_HARD", "TERRAIN_MUD_SOFT", "RAILROAD_GRAVEL"};
	enum { KINDS = sizeof EARTH / sizeof *EARTH };
	uint32_t numbers[KINDS];
	FILE *f = fopen(path, "wb");
	if (!f) return 0;
	for (int k = 0; k < KINDS; k++) numbers[k] = vi_material_number(EARTH[k]);
	for (int cell = 0; cell < CELLS; cell++) {
		int is_earth = 0;
		for (int k = 0; k < KINDS; k++) is_earth |= g->highest[cell] != -FLT_MAX && g->material[cell] == numbers[k];
		putc(is_earth, f);
	}
	int good = !ferror(f);
	return !fclose(f) && good;
}

void ground_free(Ground *g) { free(g->material), free(g->highest), free(g->lowest), free(g->under), free(g->in_sea); }
