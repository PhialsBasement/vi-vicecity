// The two buffers of one geometry: its vertices, and its triangles in clusters.
// The layout and the packing of normals follow miami-car-importer (MIT, Copyright (c) 2026 Job Franco).
#pragma once
#include "vi_model.h"

enum { VI_MOST_VERTICES = 65535, VI_MOST_CLUSTERS = 2047, VI_CLUSTER = 128 };
enum { VI_VERTEX_HEADER = 0x80, VI_STRIDE = 24, VI_BONE_STRIDE = 8, VI_TINT_STRIDE = 4, VI_VEHICLE_STRIDE = 26 };
// what each corner of a car has besides: its place in the car 8, its second coordinates 4, two colours 4 each, a second frame 4, its bone 2
// position 8, normal 4, colour 4, texture coordinates 8; with bones, weights 4 and their numbers 4; with a tint, 4

typedef struct {
	uint8_t *vertices, *clusters;
	size_t vertices_size, clusters_size;
	uint32_t vertex_count, cluster_count, triangle_count, reference_count;
	int has_bones, has_tint, of_vehicle;
	float low[3], high[3];
} ViGeometry;

const char *vi_geometry_write(ViGeometry *out, const ViMesh *mesh);
void vi_geometry_free(ViGeometry *geometry);
