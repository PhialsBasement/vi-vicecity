// Collision of GTA IV (resource version 32): .wbn, a piece of the map in world coordinates; .wbd, by model.
#pragma once
#include <stddef.h>
#include <stdint.h>

typedef struct {
	uint32_t corner[3];              // into IvSolid.corners
	uint32_t material;               // as the file has it; its low byte is a line of materials.dat
	float normal[3];                 // as the file has it
} IvFace;

typedef struct {
	uint32_t model;                  // hash of the model's name, 0 for a piece of the map
	float (*corners)[3];
	IvFace *faces;
	uint32_t corner_count, face_count;
	float low[3], high[3];
} IvSolid;

typedef struct {
	IvSolid *solids;
	uint32_t count, skipped;         // skipped: parts that are no mesh
} IvCollision;

int iv_collision_read(IvCollision *out, const uint8_t *file, size_t size, const char **problem);
void iv_collision_free(IvCollision *collision);
