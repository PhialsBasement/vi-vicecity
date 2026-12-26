// GTA VI's materials for those of GTA IV.
#pragma once
#include <stdint.h>

enum { MOST_MATERIALS = 256 };

// Reads materials.dat: a collision file has the number of a material's line there; the first line of the file is its version.
// Returns how many it has.
int materials_read(uint32_t out[MOST_MATERIALS], const char *path);
