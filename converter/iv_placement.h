// What the map of GTA IV is made of: definitions of models (.ide, text) and placements (.wpl version 3, binary).
#pragma once
#include <stddef.h>
#include <stdint.h>

enum { IV_WORD = 64 };

typedef struct {
	char model[IV_WORD], textures[IV_WORD];      // lower case; the name of its .wdr or .wft, and of its .wtd
	float draw_distance;
	uint32_t hash, flags, hours;                 // hours: a bit for each hour that it shows in, 0 for always
	char kind;                                   // o objs, t tobj, a anim, n tanm, m mlo; d for one of objs that is a door with a hinge
} IvDefinition;

typedef struct {
	float position[3], rotation[4];              // the rotation as the file has it: x, y, z, w
	uint32_t model;                              // hash of its name
	uint32_t flags;
	int32_t low_detail;                          // the placement that shows from farther away, in the area's main file; -1 for none
} IvPlacement;

// A thing in an interior, as its definition lists them.
typedef struct {
	uint32_t interior;                           // hash of its name
	char model[IV_WORD];
	float position[3], rotation[4];              // in the interior; the rotation is the right way round, not as in IvPlacement
} IvPart;

typedef struct { IvDefinition *items; uint32_t count; IvPart *parts; uint32_t part_count; } IvDefinitions;
typedef struct { IvPlacement *items; uint32_t count; } IvPlacements;

// The game's hash of a lower-case name.
uint32_t iv_hash(const char *name);
// Adds the definitions in a text to those already there.
void iv_definitions_read(IvDefinitions *out, const char *text);
// The definition of a model, the first one when there are several; NULL when there is none. Sorts them when first asked.
const IvDefinition *iv_definition_find(IvDefinitions *definitions, uint32_t hash);
int iv_placements_read(IvPlacements *out, const uint8_t *file, size_t size);
