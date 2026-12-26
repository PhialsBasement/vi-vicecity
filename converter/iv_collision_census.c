// Reads all collision given and says what is in it. usage: iv_collision_census FILE.wbn|FILE.wbd...
#include "iv_collision.h"
#include "iv_file.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>

static const float ROUNDING = 0.1f;                // metres that a corner may be outside of the part's own box
static const float SMALLEST = 1e-4f;               // twice the area, square metres, of a face whose direction means something
static const float SAME_WAY = 0.99f;               // cosine

typedef struct { long files, unread, solids, by_model, skipped, corners, faces, outside, agree, opposite, differ, tiny; } Census;

static void count_face(const IvSolid *solid, const IvFace *face, Census *c) {
	const float *p = solid->corners[face->corner[0]], *q = solid->corners[face->corner[1]], *r = solid->corners[face->corner[2]];
	float n[3], length = 0, cosine = 0;
	for (int a = 0; a < 3; a++) {
		int b = (a + 1) % 3, d = (a + 2) % 3;
		n[a] = (q[b] - p[b]) * (r[d] - p[d]) - (q[d] - p[d]) * (r[b] - p[b]);
		length += n[a] * n[a], cosine += n[a] * face->normal[a];
	}
	length = sqrtf(length);
	if (length < SMALLEST) { c->tiny++; return; }
	cosine /= length;
	if (cosine > SAME_WAY) c->agree++; else if (cosine < -SAME_WAY) c->opposite++; else c->differ++;
}

static void count_solid(const IvSolid *solid, Census *c) {
	c->solids++, c->by_model += solid->model != 0, c->corners += solid->corner_count, c->faces += solid->face_count;
	int outside = 0;
	for (uint32_t i = 0; i < solid->corner_count; i++)
		for (int a = 0; a < 3; a++) outside |= solid->corners[i][a] < solid->low[a] - ROUNDING || solid->corners[i][a] > solid->high[a] + ROUNDING;
	c->outside += outside;
	for (uint32_t i = 0; i < solid->face_count; i++) count_face(solid, &solid->faces[i], c);
}

int main(int argc, char **argv) {
	Census c = {0};
	for (int i = 1; i < argc; i++) {
		size_t size;
		uint8_t *file = iv_file_read(argv[i], &size);
		IvCollision collision;
		const char *problem = "no such file";
		int read = file && iv_collision_read(&collision, file, size, &problem);
		free(file);
		if (!read) { printf("unread %s: %s\n", argv[i], problem); c.unread++; continue; }
		c.files++, c.skipped += collision.skipped;
		for (uint32_t s = 0; s < collision.count; s++) count_solid(&collision.solids[s], &c);
		iv_collision_free(&collision);
	}
	printf("%ld files read, %ld not\n%ld solids, %ld of them for a model; %ld parts skipped\n%ld corners, %ld faces\n", c.files, c.unread, c.solids, c.by_model, c.skipped, c.corners, c.faces);
	printf("solids with corners outside their box %ld\nfaces as their normals say %ld, opposite %ld, otherwise %ld, too small to tell %ld\n", c.outside, c.agree, c.opposite, c.differ, c.tiny);
	return c.unread != 0;
}
