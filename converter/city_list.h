// The city, as iv_city wrote it.
#pragma once
#include "iv_placement.h"

typedef struct {
	char file[IV_WORD], model[IV_WORD], textures[IV_WORD];
	uint32_t index;                              // in that file
	char kind;
	float position[3], rotation[4], draw_distance, far_distance;      // far: of the low-detail stand-in it had, which the list leaves out
	uint32_t hours, flags;
} CityItem;

typedef struct { CityItem *items; uint32_t count; } City;

// Returns 0 when the file cannot be read or a line of it is not one of iv_city's.
int city_read(City *out, const char *path);
