// Packs the meshes of a car as GTA VI takes them. usage: convert_vehicle BODY OUT
// BODY, from new_car.py: "VIVB", u32 meshes; a mesh is u32 bone, vertices, indices, then its vertices as ViVertex and its indices, u32 each.
// OUT: for each mesh u32 vertices, clusters, triangles, references, size of the vertices' bytes, size of the clusters', 3 floats low, 3 high, then the bytes of both.
#include "iv_file.h"
#include "vi_geometry.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct { const uint8_t *data; size_t size, at; int is_short; } Reader;

static const void *take(Reader *r, size_t size) {
	if (r->is_short || size > r->size - r->at) { r->is_short = 1; return NULL; }
	const void *at = r->data + r->at;
	r->at += size;
	return at;
}

static uint32_t take_u32(Reader *r) {
	uint32_t value = 0;
	const void *at = take(r, 4);
	if (at) memcpy(&value, at, 4);
	return value;
}

static int pack(const ViMesh *mesh, FILE *out) {
	ViGeometry g;
	const char *problem = vi_geometry_write(&g, mesh);
	if (problem) return fprintf(stderr, "%s\n", problem), 0;
	uint32_t head[6] = {g.vertex_count, g.cluster_count, g.triangle_count, g.reference_count, g.vertices_size, g.clusters_size};
	fwrite(head, 4, 6, out), fwrite(g.low, 4, 3, out), fwrite(g.high, 4, 3, out), fwrite(g.vertices, 1, g.vertices_size, out), fwrite(g.clusters, 1, g.clusters_size, out);
	vi_geometry_free(&g);
	return 1;
}

int main(int argc, char **argv) {
	if (argc != 3) return fprintf(stderr, "usage: convert_vehicle BODY OUT\n"), 2;
	size_t size;
	uint8_t *body = iv_file_read(argv[1], &size);
	if (!body || size < 8 || memcmp(body, "VIVB", 4)) return fprintf(stderr, "cannot read %s\n", argv[1]), 1;
	FILE *out = fopen(argv[2], "wb");
	if (!out) return perror(argv[2]), 1;
	Reader r = {body, size, 4, 0};
	uint32_t count = take_u32(&r);
	for (uint32_t i = 0; i < count; i++) {
		ViMesh mesh = {.of_vehicle = 1};
		mesh.bone = take_u32(&r), mesh.vertex_count = take_u32(&r), mesh.index_count = take_u32(&r);
		mesh.vertices = take(&r, sizeof(ViVertex) * (size_t)mesh.vertex_count), mesh.indices = take(&r, 4 * (size_t)mesh.index_count);
		if (r.is_short) return fprintf(stderr, "%s is too short\n", argv[1]), 1;
		if (!pack(&mesh, out)) return 1;
	}
	free(body);
	return fclose(out) != 0;
}
