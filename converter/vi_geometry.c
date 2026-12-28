#include "vi_geometry.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>

// Positions are three numbers in 64 bits: two of 24 and one of 16. The header names the axis that has 16: here the mesh's shortest.
enum { HEADER_ORIGIN = 0x60, HEADER_NARROW = 0x6C, HEADER_STEP = 0x70, HEADER_RANGE = 0x7C, HEADER_END = 23 };
static const float STEPS_PER_METRE = 8192;                             // of a car's second places
static const uint32_t MOST[3] = {0xFFFFFF, 0xFFFFFF, 0xFFFF};
static const int AXES_BY_NARROW[3][3] = {{2, 1, 0}, {2, 0, 1}, {0, 1, 2}};
// Header words: a stream's offset << 7 with what it holds.
enum { HOLDS_POSITION = 0x42, HOLDS_COLOUR = 0x26, HOLDS_NORMAL = 0x21, HOLDS_FLOAT2 = 0x42, HOLDS_WEIGHTS = 0x26, HOLDS_BONES = 0x25, HOLDS_ONE_BONE = 0, WORD_WEIGHTS = 6, WORD_BONES = 8, WORD_TINT = 12 };
static const uint32_t CLUSTER_FLAG = 0x80000000u, CLUSTERS_OF_A_CAR = 0x40000000u | 0x20000u;      // the second: its bone numbers have two bytes. Without it every other corner is taken for the car's body's
static const float CELLS_PER_METRE = 16, CELL_ZERO = 2048;
static const float TAU = 6.283185307f;

typedef struct { uint32_t key, triangle; } Order;
typedef struct { uint32_t first_triangle, triangles, first_reference, references; } Cluster;

static float dot(const float a[3], const float b[3]) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }

static void basis(const float n[3], float b1[3], float b2[3]) {
	float s = n[2] >= 0 ? 1.0f : -1.0f, a = -1 / (s + n[2]), b = n[0] * n[1] * a;
	b1[0] = 1 + s * n[0] * n[0] * a, b1[1] = s * b, b1[2] = -s * n[0];
	b2[0] = b, b2[1] = s + n[1] * n[1] * a, b2[2] = -n[1];
}

static float sign_of(float v) { return v < 0 ? -1.0f : 1.0f; }

static void unfold(uint32_t u, uint32_t v, float n[3]) {
	float x = u / 1023.0f * 2 - 1, y = v / 1023.0f * 2 - 1;
	n[2] = 1 - fabsf(x) - fabsf(y), n[0] = x, n[1] = y;
	if (n[2] < 0) n[0] = (1 - fabsf(y)) * sign_of(x), n[1] = (1 - fabsf(x)) * sign_of(y);
	float length = sqrtf(dot(n, n));
	for (int a = 0; a < 3; a++) n[a] /= length;
}

// 10 + 10 bits of normal on an octahedron, 10 bits of the tangent's turn round it, a bit for the third direction's side.
static uint32_t pack_frame(const float normal[3], const float tangent[3], float side) {
	float sum = fabsf(normal[0]) + fabsf(normal[1]) + fabsf(normal[2]), n[3], b1[3], b2[3];
	if (!(sum > 0)) return pack_frame((const float[3]){0, 0, 1}, tangent, side);
	float x = normal[0] / sum, y = normal[1] / sum, folded_x = x, folded_y = y;
	if (normal[2] < 0) folded_x = (1 - fabsf(y)) * sign_of(x), folded_y = (1 - fabsf(x)) * sign_of(y);
	uint32_t u = lroundf((folded_x + 1) / 2 * 1023), v = lroundf((folded_y + 1) / 2 * 1023);
	unfold(u, v, n);
	basis(n, b1, b2);
	float turn = atan2f(dot(tangent, b2), dot(tangent, b1));
	return u | v << 10 | ((uint32_t)lroundf(-turn / TAU * 1024) & 1023) << 20 | (side > 0 ? 1u << 30 : 0) | 1u << 31;
}

static void add_tangent(const ViMesh *mesh, const uint32_t *corner, float (*along)[3], float (*across)[3]) {
	const ViVertex *p = &mesh->vertices[corner[0]], *q = &mesh->vertices[corner[1]], *r = &mesh->vertices[corner[2]];
	float u1 = q->uv[0] - p->uv[0], v1 = q->uv[1] - p->uv[1], u2 = r->uv[0] - p->uv[0], v2 = r->uv[1] - p->uv[1], area = u1 * v2 - u2 * v1;
	if (!(fabsf(area) > 1e-12f)) return;
	for (int a = 0; a < 3; a++) {
		float e1 = q->position[a] - p->position[a], e2 = r->position[a] - p->position[a];
		for (int k = 0; k < 3; k++) along[corner[k]][a] += (e1 * v2 - e2 * v1) / area, across[corner[k]][a] += (e2 * u1 - e1 * u2) / area;
	}
}

static void write_frames(const ViMesh *mesh, const uint32_t *order, uint32_t count, uint8_t *out) {
	float(*along)[3] = calloc(mesh->vertex_count, sizeof *along), (*across)[3] = calloc(mesh->vertex_count, sizeof *across);
	for (uint32_t i = 0; i < mesh->index_count; i += 3) add_tangent(mesh, mesh->indices + i, along, across);
	for (uint32_t i = 0; i < count; i++) {
		const float *n = mesh->vertices[order[i]].normal, *t = along[order[i]], *b = across[order[i]];
		float side = (n[1] * t[2] - n[2] * t[1]) * b[0] + (n[2] * t[0] - n[0] * t[2]) * b[1] + (n[0] * t[1] - n[1] * t[0]) * b[2];
		uint32_t frame = pack_frame(n, t, side);
		memcpy(out + 4 * i, &frame, 4);
	}
	free(along), free(across);
}

static uint32_t spread(uint32_t v) {
	uint32_t out = 0;
	for (int bit = 0; bit < 10; bit++) out |= (v >> bit & 1) << (3 * bit);
	return out;
}

static int by_key(const void *a, const void *b) {
	const Order *p = a, *q = b;
	return p->key != q->key ? (p->key < q->key ? -1 : 1) : p->triangle < q->triangle ? -1 : p->triangle > q->triangle;
}

// Triangles along a curve that fills space, so that those of a cluster are near each other.
static Order *ordered(const ViMesh *mesh, const float low[3], const float high[3]) {
	uint32_t count = mesh->index_count / 3;
	Order *order = malloc((count + 1) * sizeof *order);
	for (uint32_t t = 0; t < count; t++) {
		order[t] = (Order){0, t};
		for (int a = 0; a < 3; a++) {
			float middle = 0, span = high[a] - low[a];
			for (int k = 0; k < 3; k++) middle += mesh->vertices[mesh->indices[3 * t + k]].position[a] / 3;
			float part = span > 0 ? (middle - low[a]) / span * 1023 : 0;
			order[t].key |= spread(part < 0 ? 0 : part > 1023 ? 1023 : (uint32_t)part) << a;
		}
	}
	qsort(order, count, sizeof *order, by_key);
	return order;
}

static uint16_t half_up(float value) {
	uint16_t half = 0;
	for (int bit = 14; bit >= 0; bit--) {                              // the largest one below, by its bits, which are in order
		uint16_t tried = half | 1 << bit;
		int exponent = tried >> 10;
		float as_float = exponent ? ldexpf(1 + (tried & 1023) / 1024.0f, exponent - 15) : ldexpf((tried & 1023) / 1024.0f, -14);
		if (exponent < 31 && as_float <= value) half = tried;
	}
	return half + 1;
}

// The sphere round a cluster: a half-float radius, and its middle as a cell of 1/16 m a side.
static void write_sphere(const ViMesh *mesh, const uint32_t *order, const uint16_t *references, uint32_t count, uint8_t *out) {
	float low[3], high[3], middle[3], most = 0;
	uint64_t cells[3];
	for (uint32_t i = 0; i < count; i++) {
		const float *p = mesh->vertices[order[references[i]]].position;
		for (int a = 0; a < 3; a++) {
			if (!i || p[a] < low[a]) low[a] = p[a];
			if (!i || p[a] > high[a]) high[a] = p[a];
		}
	}
	for (int a = 0; a < 3; a++) {
		float cell = floorf((low[a] + high[a]) / 2 * CELLS_PER_METRE) + CELL_ZERO;
		cells[a] = cell < 0 ? 0 : cell > 4095 ? 4095 : (uint64_t)cell;
		middle[a] = (cells[a] - CELL_ZERO + 0.5f) / CELLS_PER_METRE;
	}
	for (uint32_t i = 0; i < count; i++) {
		const float *p = mesh->vertices[order[references[i]]].position;
		float d[3] = {p[0] - middle[0], p[1] - middle[1], p[2] - middle[2]};
		if (dot(d, d) > most) most = dot(d, d);
	}
	uint16_t radius = half_up(sqrtf(most) * 1.001f + 0.001f);
	uint64_t place = cells[0] | cells[1] << 12 | cells[2] << 32;
	memcpy(out + 2, &radius, 2), memcpy(out + 8, &place, 8);
}

static const char *write_clusters(ViGeometry *out, const ViMesh *mesh, uint32_t *order, uint32_t *vertex_count) {
	uint32_t count = mesh->index_count / 3, clusters = 0, references = 0, used = 0;
	Order *triangles = ordered(mesh, out->low, out->high);
	uint32_t *new_number = malloc(4 * (size_t)mesh->vertex_count), *local = malloc(4 * (size_t)mesh->vertex_count), *packed = malloc(4 * ((size_t)count + 1));
	uint16_t *list = malloc(2 * (3 * (size_t)count + 1));
	Cluster *cluster = calloc(count + 1, sizeof *cluster);
	memset(new_number, 0xFF, 4 * (size_t)mesh->vertex_count), memset(local, 0xFF, 4 * (size_t)mesh->vertex_count);
	for (uint32_t t = 0; t < count; t++) {
		const uint32_t *corner = mesh->indices + 3 * triangles[t].triangle;
		Cluster *c = clusters ? &cluster[clusters - 1] : NULL;
		int fresh = 0;
		for (int k = 0; k < 3; k++) fresh += !c || local[corner[k]] == UINT32_MAX || local[corner[k]] >> 8 != clusters - 1;
		if (!c || c->triangles == VI_CLUSTER || c->references + fresh > VI_CLUSTER) {
			c = &cluster[clusters++];
			c->first_triangle = t, c->first_reference = references;
		}
		packed[t] = 0;
		for (int k = 0; k < 3; k++) {
			uint32_t v = corner[k];
			if (new_number[v] == UINT32_MAX) order[used] = v, new_number[v] = used++;
			if (local[v] == UINT32_MAX || local[v] >> 8 != clusters - 1) local[v] = (clusters - 1) << 8 | c->references++, list[references++] = new_number[v];
			packed[t] |= (local[v] & 0xFF) << (7 * k);
		}
		packed[t] |= (clusters - 1) << 21;
		c->triangles++;
	}
	*vertex_count = used;
	const char *problem = clusters > VI_MOST_CLUSTERS ? "too many clusters" : used > VI_MOST_VERTICES ? "too many vertices" : NULL;
	if (!problem) {
		size_t size = 12 + 16 * (size_t)clusters + 4 * (size_t)count + 2 * (size_t)references;
		out->clusters_size = (size + 2 * (references & 1) + 15) & ~(size_t)15;
		out->clusters = calloc(1, out->clusters_size);
		uint32_t head[3] = {CLUSTER_FLAG | (mesh->of_vehicle ? CLUSTERS_OF_A_CAR : 0) | clusters, count, references};
		memcpy(out->clusters, head, 12);
		for (uint32_t i = 0; i < clusters; i++) {
			uint8_t *at = out->clusters + 12 + 16 * i;
			uint16_t counts = (cluster[i].triangles - 1) << 7 | (cluster[i].references - 1), first_reference = cluster[i].first_reference, first_triangle = cluster[i].first_triangle;
			memcpy(at, &counts, 2), memcpy(at + 4, &first_reference, 2), memcpy(at + 6, &first_triangle, 2);
			write_sphere(mesh, order, list + cluster[i].first_reference, cluster[i].references, at);
		}
		memcpy(out->clusters + 12 + 16 * clusters, packed, 4 * (size_t)count);
		memcpy(out->clusters + 12 + 16 * clusters + 4 * (size_t)count, list, 2 * (size_t)references);
		out->cluster_count = clusters, out->triangle_count = count, out->reference_count = references;
	}
	free(triangles), free(new_number), free(local), free(packed), free(list), free(cluster);
	return problem;
}

static uint64_t pack_position(const float p[3], const int axes[3], const float origin[3], const float step[3]) {
	uint64_t f[3];
	for (int k = 0; k < 3; k++) {
		float part = roundf((p[axes[k]] - origin[k]) / step[k]);
		f[k] = part < 0 ? 0 : part > MOST[k] ? MOST[k] : (uint64_t)part;
	}
	return f[0] << 8 | (f[1] & 0xFF) | (f[1] >> 8) << 32 | f[2] << 48;
}

// The game keeps with every corner of a car which bone it moves with and where it is in the car, in steps of an eighth of a millimetre from 4 m off.
static void write_car(const ViMesh *mesh, const uint32_t *order, uint32_t count, uint8_t *data, size_t at) {
	const float range = 32768 / STEPS_PER_METRE;                       // metres: without it the game takes the places for 0, and draws the car at half its size
	memcpy(data + HEADER_RANGE, &range, 4);
	const struct { int word; uint32_t holds; size_t size; } STREAMS[] = {{17, HOLDS_POSITION, 8}, {4, 0x28, 4}, {12, HOLDS_COLOUR, 4}, {13, HOLDS_COLOUR, 4}, {11, 0x27, 4}, {WORD_BONES, HOLDS_ONE_BONE, 2}};
	size_t starts[6];
	for (int k = 0; k < 6; k++) {
		uint32_t word = at << 7 | STREAMS[k].holds;
		memcpy(data + 4 * STREAMS[k].word, &word, 4), starts[k] = at, at += STREAMS[k].size * count;
	}
	for (uint32_t i = 0; i < count; i++) {
		const float *p = mesh->vertices[order[i]].position;
		uint16_t own[4] = {0x8000 | mesh->bone};
		for (int a = 0; a < 3; a++) own[1 + a] = fmaxf(0, fminf(65535, roundf(p[a] * STEPS_PER_METRE) + 32768));
		memcpy(data + starts[0] + 8 * i, own, 8), memset(data + starts[2] + 4 * i, 0xFF, 4), memset(data + starts[3] + 4 * i, 0xFF, 4);
		memcpy(data + starts[4] + 4 * i, data + VI_VERTEX_HEADER + 8 * (size_t)count + 4 * i, 4), memcpy(data + starts[5] + 2 * i, &mesh->bone, 2);
	}
}

static void write_vertices(ViGeometry *out, const ViMesh *mesh, const uint32_t *order, uint32_t count) {
	size_t positions = VI_VERTEX_HEADER, frames = positions + 8 * (size_t)count, colours = frames + 4 * (size_t)count, coordinates = colours + 4 * (size_t)count;
	size_t weights = coordinates + 8 * (size_t)count, bones = weights + 4 * (size_t)count;
	out->vertex_count = count, out->has_bones = mesh->bone != 0 && !mesh->of_vehicle, out->of_vehicle = mesh->of_vehicle;
	size_t tints = weights + (out->has_bones ? VI_BONE_STRIDE : 0) * (size_t)count;
	out->has_tint = mesh->has_tint;
	size_t numbers = tints + (out->has_tint ? VI_TINT_STRIDE : 0) * (size_t)count;
	out->vertices_size = numbers + (out->of_vehicle ? (VI_VEHICLE_STRIDE * (size_t)count + 3) / 4 * 4 : 0);
	uint8_t *data = out->vertices = calloc(1, out->vertices_size);
	uint32_t words[4] = {positions << 7 | HOLDS_POSITION, colours << 7 | HOLDS_COLOUR, frames << 7 | HOLDS_NORMAL, coordinates << 7 | HOLDS_FLOAT2};
	uint32_t end = 4 << 7, narrow = 0;
	float origin[3], step[3];
	for (int a = 1; a < 3; a++)
		if (out->high[a] - out->low[a] < out->high[narrow] - out->low[narrow]) narrow = a;
	const int *axes = AXES_BY_NARROW[narrow];
	for (int k = 0; k < 3; k++) {
		int a = axes[k];
		float span = out->high[a] - out->low[a];
		origin[k] = out->low[a], step[k] = span > 0 ? span / MOST[k] : 1e-9f;
	}
	memcpy(data, words, sizeof words), memcpy(data + 4 * HEADER_END, &end, 4);
	memcpy(data + HEADER_ORIGIN, origin, 12), memcpy(data + HEADER_NARROW, &narrow, 4), memcpy(data + HEADER_STEP, step, 12);
	for (uint32_t i = 0; i < count; i++) {
		const ViVertex *v = &mesh->vertices[order[i]];
		uint64_t packed = pack_position(v->position, axes, origin, step);
		memcpy(data + positions + 8 * i, &packed, 8), memcpy(data + colours + 4 * i, v->colour, 4), memcpy(data + coordinates + 8 * i, v->uv, 8);
	}
	write_frames(mesh, order, count, data + frames);
	if (out->has_tint) {
		uint32_t tints_word = tints << 7 | HOLDS_COLOUR;
		memcpy(data + 4 * WORD_TINT, &tints_word, 4);
		for (uint32_t i = 0; i < count; i++) memcpy(data + tints + 4 * i, mesh->vertices[order[i]].tint, 4);
	}
	if (out->of_vehicle) {
		write_car(mesh, order, count, data, numbers);
	}
	if (!out->has_bones) return;
	uint32_t weights_word = weights << 7 | HOLDS_WEIGHTS, bones_word = bones << 7 | HOLDS_BONES;
	memcpy(data + 4 * WORD_WEIGHTS, &weights_word, 4), memcpy(data + 4 * WORD_BONES, &bones_word, 4);
	for (uint32_t i = 0; i < count; i++) data[weights + 4 * i] = 0xFF, data[bones + 4 * i] = mesh->bone;
}

const char *vi_geometry_write(ViGeometry *out, const ViMesh *mesh) {
	memset(out, 0, sizeof *out);
	if (!mesh->index_count || mesh->index_count % 3) return "no triangles";
	for (uint32_t i = 0; i < mesh->index_count; i++) {
		if (mesh->indices[i] >= mesh->vertex_count) return "an index past the vertices";
		const float *p = mesh->vertices[mesh->indices[i]].position;
		for (int a = 0; a < 3; a++) {
			if (!isfinite(p[a])) return "a position that is no number";
			if (!i || p[a] < out->low[a]) out->low[a] = p[a];
			if (!i || p[a] > out->high[a]) out->high[a] = p[a];
		}
	}
	uint32_t count, *order = malloc(4 * (size_t)mesh->vertex_count);
	const char *problem = write_clusters(out, mesh, order, &count);
	if (!problem) write_vertices(out, mesh, order, count);
	free(order);
	return problem;
}

void vi_geometry_free(ViGeometry *geometry) { free(geometry->vertices), free(geometry->clusters); }
