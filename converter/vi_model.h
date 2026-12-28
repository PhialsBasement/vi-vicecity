// Writes models of GTA VI (resource version 2, .zdr) from plain meshes. Nothing is taken from a file of the game.
#pragma once
#include <stddef.h>
#include <stdint.h>
#include "vi_block.h"

typedef struct { float position[3], normal[3], uv[2]; uint8_t colour[4]; 	uint8_t tint[4];                     // red, green, blue, 255: of the light that it gives
} ViVertex;

// How a material is drawn; the game's numbers.
typedef enum { VI_SOLID = 0, VI_SEE_THROUGH = 1, VI_DECAL = 2, VI_CUT_OUT = 3 } ViPass;

typedef struct {
	uint64_t diffuse, bump, specular;    // hashes of textures in a texture store, 0 for none
	ViPass pass;
	float glow;                          // how strongly it gives light, 0 for not; GTA VI's own have 1 to 10,000
} ViMaterial;

typedef struct {
	const ViVertex *vertices;
	const uint32_t *indices;             // three a triangle
	uint32_t vertex_count, index_count;
	uint32_t material;
	uint16_t bone;                       // the bone that all of it hangs on; 0 for a model without bones
	uint8_t has_tint;                    // whether its vertices' tints are used: of what gives light
	uint8_t of_vehicle;                  // whether it is a car's: then even bone 0 is written, as the one number that the game's cars have
} ViMesh;

typedef struct { uint8_t *data; size_t size, system_size; } ViFile;

// The system part of a finished model, to add to; vi_model_close puts it back.
ViBlock vi_model_open(const ViFile *model);
void vi_model_close(ViFile *model, ViBlock *system);
// Returns NULL, or what is wrong with the meshes. The file is to be freed.
const char *vi_model_write(ViFile *out, const char *name, const ViMesh *meshes, uint32_t mesh_count, const ViMaterial *materials, uint32_t material_count);
