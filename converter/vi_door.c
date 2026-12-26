#include "vi_door.h"
#include "vi_drawable.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>

enum { F_PAGES = 0x08, F_DRAWABLE = 0x18, F_MASS_CENTRE = 0x60, F_CENTRE = 0x80 };
enum { D_NEAREST = 0x50, M_GEOMETRIES = 0x08, M_BONES = 0x14, M_KIND = 0x30, E_SKIN = 0x2C, SKIN = 0x0C };
// A shape: one that holds others, and the box that is the leaf. The box's own axes are across the leaf, along it, and up.
enum { S_KIND = 0x10, S_RADIUS = 0x14, S_HIGH = 0x20, S_MARGIN = 0x2C, S_LOW = 0x30, S_CENTRE = 0x40, S_MASS_CENTRE = 0x50, S_INERTIA = 0x60, S_VOLUME = 0x6C, S_CHILDREN = 0x70,
	S_MATRICES = 0x78, S_MATRICES_AGAIN = 0x80, S_COUNT = 0x98, SHAPE = 0xB0, COMPOSITE = 6, BOX = 3, MATRIX = 64, LEAF = 2, PARTS = 3 };
static const float THINNEST = 0.02f, MARGIN_SHARE = 0.25f, MARGIN_MOST = 0.04f, OVER = 0.01f;       // metres, but for the share

static uint64_t get64(const ViBlock *b, size_t at) { uint64_t v; memcpy(&v, b->data + at, 8); return v; }
static size_t follow(const ViBlock *b, size_t at) { return get64(b, at) - VI_SYSTEM; }
static int points(const ViBlock *b, size_t at) { uint64_t v = get64(b, at); return v >= VI_SYSTEM && v < VI_SYSTEM + b->size; }

// The one model of a drawable's nearest level: the level has a list of them.
static size_t nearest_model(const ViBlock *s, size_t drawable) { return follow(s, follow(s, follow(s, drawable + D_NEAREST))); }

static size_t find_composite(const ViBlock *s) {
	for (size_t at = 0; at + SHAPE <= s->size; at += 16) {
		uint16_t count;
		memcpy(&count, s->data + at + S_COUNT, 2);
		if (s->data[at + S_KIND] == COMPOSITE && count == PARTS && points(s, at + S_CHILDREN) && points(s, at + S_MATRICES) && get64(s, at + S_MATRICES) == get64(s, at + S_MATRICES_AGAIN)) return at;
	}
	return 0;
}

static float length(float x, float y, float z) { return sqrtf(x * x + y * y + z * z); }
static void put3(ViBlock *s, size_t at, float x, float y, float z) { vi_put(s, at, (float[3]){x, y, z}, 12); }

// The resistance to turning of a box with these half sizes, for each unit of its mass.
static void put_inertia(ViBlock *s, size_t shape, const float half[3]) {
	float x = half[0] * half[0] / 3, y = half[1] * half[1] / 3, z = half[2] * half[2] / 3;
	put3(s, shape + S_INERTIA, y + z, x + z, x + y), vi_put_float(s, shape + S_VOLUME, 8 * half[0] * half[1] * half[2]);
}

static const char *fit_collision(ViBlock *s, const float low[3], const float high[3]) {
	size_t composite = find_composite(s), leaf = composite ? follow(s, follow(s, composite + S_CHILDREN) + 8 * LEAF) : 0;
	if (!leaf || s->data[leaf + S_KIND] != BOX) return "not the door it should be made from";
	float middle[3], half[3];
	for (int a = 0; a < 3; a++) middle[a] = (low[a] + high[a]) / 2, half[a] = (high[a] - low[a]) / 2;
	half[1] = fmaxf(half[1], THINNEST / 2);
	const float own[3] = {half[1], half[0], half[2]};
	put3(s, leaf + S_HIGH, own[0], own[1], own[2]), put3(s, leaf + S_LOW, -own[0], -own[1], -own[2]);
	vi_put_float(s, leaf + S_RADIUS, length(half[0], half[1], half[2])), vi_put_float(s, leaf + S_MARGIN, fminf(MARGIN_SHARE * half[1], MARGIN_MOST));
	put_inertia(s, leaf, own);
	put3(s, follow(s, composite + S_MATRICES) + MATRIX * LEAF + 48, middle[0], middle[1], middle[2]);
	put3(s, composite + S_HIGH, high[0], middle[1] + half[1], high[2]), put3(s, composite + S_LOW, fminf(low[0], -OVER), fminf(middle[1] - half[1], -OVER), fminf(low[2], -OVER));
	vi_put_float(s, composite + S_RADIUS, length(half[0], half[1], half[2]) + OVER);
	put3(s, composite + S_CENTRE, middle[0], middle[1], middle[2]), put3(s, composite + S_MASS_CENTRE, middle[0], middle[1], middle[2]);
	put_inertia(s, composite, half);
	put3(s, F_MASS_CENTRE, middle[0], middle[1], middle[2]);
	put3(s, F_CENTRE, middle[0], middle[1], middle[2]), vi_put_float(s, F_CENTRE + 12, length(half[0], half[1], half[2]));
	return NULL;
}

static ViBlock copy_of(const uint8_t *data, size_t size) {
	ViBlock block = {malloc(size), size, size, 0};
	memcpy(block.data, data, size);
	return block;
}

const char *vi_door_write(ViFile *out, const ViFile *donor, const ViMesh *meshes, uint32_t mesh_count, const ViMaterial *materials, uint32_t material_count) {
	memset(out, 0, sizeof *out);
	if (!mesh_count || !material_count) return "no meshes";
	ViGeometry *geometries = calloc(mesh_count, sizeof *geometries);
	const char *problem = NULL;
	float low[3], high[3];
	for (uint32_t i = 0; !problem && i < mesh_count; i++) {
		problem = vi_geometry_write(&geometries[i], &meshes[i]);
		for (int a = 0; a < 3; a++) {
			if (!i || geometries[i].low[a] < low[a]) low[a] = geometries[i].low[a];
			if (!i || geometries[i].high[a] > high[a]) high[a] = geometries[i].high[a];
		}
	}
	ViBlock system = copy_of(donor->data, donor->system_size), graphics = copy_of(donor->data + donor->system_size, donor->size - donor->system_size);
	if (!problem) problem = fit_collision(&system, low, high);
	if (!problem) {
		size_t drawable = follow(&system, F_DRAWABLE), old = nearest_model(&system, drawable), old_geometry = follow(&system, follow(&system, old + M_GEOMETRIES));
		uint8_t bones[4], kind[4], skin[SKIN];
		memcpy(bones, system.data + old + M_BONES, 4), memcpy(kind, system.data + old + M_KIND, 4), memcpy(skin, system.data + old_geometry + E_SKIN, SKIN);
		vi_drawable_fill(&system, &graphics, drawable, geometries, meshes, mesh_count, materials, material_count);
		size_t model = nearest_model(&system, drawable);
		vi_put(&system, model + M_BONES, bones, 4), vi_put(&system, model + M_KIND, kind, 4);
		for (uint32_t i = 0; i < mesh_count; i++) vi_put(&system, follow(&system, follow(&system, model + M_GEOMETRIES) + 8 * i) + E_SKIN, skin, SKIN);
		vi_page_map_add(&system, &graphics, F_PAGES);
	}
	if (!problem) {
		*out = (ViFile){malloc(system.size + graphics.size), system.size + graphics.size, system.size};
		memcpy(out->data, system.data, system.size), memcpy(out->data + system.size, graphics.data, graphics.size);
	}
	for (uint32_t i = 0; i < mesh_count; i++) vi_geometry_free(&geometries[i]);
	free(geometries), free(system.data), free(graphics.data);
	return problem;
}
