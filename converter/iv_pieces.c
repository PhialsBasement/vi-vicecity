#include "iv_pieces.h"
#include <stdlib.h>
#include <string.h>

static const float HUNG = 0.95f;             // the part of a piece's corners that a bone moves most, for the piece to hang on it
enum { FEWEST_CORNERS = 3 };

typedef struct { float place[3]; uint32_t vertex; } Corner;

static int by_place(const void *a, const void *b) { return memcmp(((const Corner *)a)->place, ((const Corner *)b)->place, sizeof(float[3])); }

static uint32_t piece_of(uint32_t *parent, uint32_t vertex) {
	while (parent[vertex] != vertex) vertex = parent[vertex] = parent[parent[vertex]];
	return vertex;
}

static void join(uint32_t *parent, uint32_t a, uint32_t b) { parent[piece_of(parent, a)] = piece_of(parent, b); }

// For each vertex, one that stands for its piece. Vertices in one place are one corner, though their textures differ.
static uint32_t *find_pieces(const IvMesh *mesh) {
	uint32_t *parent = malloc(sizeof *parent * mesh->vertex_count);
	Corner *corners = malloc(sizeof *corners * mesh->vertex_count);
	for (uint32_t v = 0; v < mesh->vertex_count; v++) parent[v] = v, memcpy(corners[v].place, mesh->vertices[v].position, sizeof corners[v].place), corners[v].vertex = v;
	qsort(corners, mesh->vertex_count, sizeof *corners, by_place);
	for (uint32_t c = 1; c < mesh->vertex_count; c++)
		if (!by_place(&corners[c], &corners[c - 1])) join(parent, corners[c].vertex, corners[c - 1].vertex);
	for (uint32_t i = 0; i + 2 < mesh->index_count; i += 3) join(parent, mesh->indices[i], mesh->indices[i + 1]), join(parent, mesh->indices[i], mesh->indices[i + 2]);
	free(corners);
	return parent;
}

static int is_wanted(const IvMesh *mesh, uint32_t *parent, uint32_t piece, IvPieces kind, uint32_t bone) {
	uint32_t corners = 0, hung = 0;
	float top = -1e9f;
	for (uint32_t v = 0; v < mesh->vertex_count; v++) {
		if (piece_of(parent, v) != piece) continue;
		corners++, hung += mesh->vertices[v].bone == bone;
		if (mesh->vertices[v].position[2] > top) top = mesh->vertices[v].position[2];
	}
	if (corners < FEWEST_CORNERS) return 0;
	return kind == IV_HUNG ? hung >= HUNG * corners : (top > 0) == (kind == IV_UPPER);
}

static void keep_triangles(IvMesh *mesh, IvPieces kind, uint32_t bone) {
	uint32_t *parent = find_pieces(mesh), kept = 0;
	int8_t *wanted = memset(malloc(mesh->vertex_count), -1, mesh->vertex_count);
	for (uint32_t i = 0; i + 2 < mesh->index_count; i += 3) {
		uint32_t piece = piece_of(parent, mesh->indices[i]);
		if (wanted[piece] < 0) wanted[piece] = is_wanted(mesh, parent, piece, kind, bone);
		if (wanted[piece]) memmove(&mesh->indices[kept], &mesh->indices[i], sizeof(uint16_t[3])), kept += 3;
	}
	mesh->index_count = kept;
	free(parent), free(wanted);
}

int iv_keep_pieces(IvModel *model, IvPieces kind, uint32_t bone) {
	int any = 0;
	for (uint32_t m = 0; m < model->mesh_count; m++) {
		IvMesh *mesh = &model->meshes[m];
		if (kind != IV_HUNG && mesh->bone != bone) mesh->index_count = 0;
		keep_triangles(mesh, kind, bone);
		for (uint32_t i = 0; i < mesh->index_count; i++, any = 1)
			for (int a = 0; a < 3; a++) {
				float p = mesh->vertices[mesh->indices[i]].position[a];
				if (!any || p < model->low[a]) model->low[a] = p;
				if (!any || p > model->high[a]) model->high[a] = p;
			}
	}
	return any;
}
