// Models of GTA IV (.wdr, resource version 110, and .wft, version 112, whole), read into plain meshes.
#pragma once
#include <stddef.h>
#include <stdint.h>

enum { IV_DETAIL_LEVELS = 4 };

typedef struct {
	float position[3], normal[3], uv[2];
	uint8_t colour[4];
	uint8_t bone;                    // that moves it most, in a model with weights
	float livery_uv[2];              // the second one: of a vehicle's livery
} IvVertex;

typedef struct {
	IvVertex *vertices;
	uint16_t *indices;               // three a triangle
	uint32_t vertex_count, index_count;
	uint16_t shader;                 // into IvModel.shaders
	uint8_t detail_level;            // 0 is the nearest
	uint8_t bone;                    // that a .wdr's mesh moves with: its vertices are relative to it
	uint8_t has_normals, has_uvs, has_colours;
} IvMesh;

typedef struct {
	uint32_t name;                   // hash of its file
	char file[64];                   // such as gta_default
	uint8_t bucket;                  // when it is drawn: 0 solid, 1 see-through, 2 decal, 3 cut out, by its use in the city
	char diffuse[64], bump[64], specular[64];    // texture names, empty when it has none
} IvShader;

typedef struct {
	IvMesh *meshes;
	IvShader *shaders;
	uint32_t mesh_count, shader_count;
	float low[3], high[3];
	float detail_distance[IV_DETAIL_LEVELS];
	uint32_t first_of_whole;         // of a vehicle: from this mesh on they are the body's, before it those of its pieces
	uint8_t is_vehicle;
} IvModel;

// Reads a whole .wdr or .wft file. Returns NULL and sets *problem when it is not one that this can read.
IvModel *iv_model_read(const uint8_t *file, size_t size, const char **problem);
// A .wft of a vehicle: its body, and its pieces with a look of their own.
IvModel *iv_vehicle_read(const uint8_t *file, size_t size, const char **problem);
void iv_model_free(IvModel *model);
