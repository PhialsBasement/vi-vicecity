#include "iv_collision.h"
#include "iv_resource.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>

enum { COLLISION_VERSION = 32, GEOMETRY = 4, TREE_GEOMETRY = 10, COMPOSITE = 12 };
enum { MOST_PARTS = 4096, MOST_CORNERS = 1 << 16, MOST_POLYGONS = 1 << 20, MOST_MATERIALS = 256 };
// A part's fields.
enum { TYPE = 0x04, HIGH = 0x10, LOW = 0x20, POLYGONS = 0x8C, STEP = 0x90, ORIGIN = 0xA0, CORNERS = 0xB0, CORNER_COUNT = 0xC8, POLYGON_COUNT = 0xCC,
	MATERIALS = 0xD0, MATERIAL_COUNT = 0xD8, PART = 0xE0 };
enum { CHILDREN = 0x80, CHILD_COUNT = 0x90, COMPOSITE_SIZE = 0xA0 };
enum { POLYGON = 32, POLYGON_CORNERS = 16, CORNER = 6 };

static uint32_t u32(const uint8_t *at) { uint32_t v; memcpy(&v, at, 4); return v; }
static uint16_t u16(const uint8_t *at) { uint16_t v; memcpy(&v, at, 2); return v; }

static const char *read_corners(const IvResource *r, const uint8_t *part, IvSolid *solid) {
	float step[3], origin[3];
	int16_t packed[3];
	memcpy(step, part + STEP, 12), memcpy(origin, part + ORIGIN, 12);
	solid->corner_count = u32(part + CORNER_COUNT);
	if (!solid->corner_count || solid->corner_count > MOST_CORNERS) return "corner count";
	const uint8_t *from = iv_at(r, u32(part + CORNERS), (size_t)CORNER * solid->corner_count);
	if (!from) return "corners";
	solid->corners = malloc(solid->corner_count * sizeof *solid->corners);
	for (uint32_t c = 0; c < solid->corner_count; c++) {
		memcpy(packed, from + CORNER * c, CORNER);
		for (int axis = 0; axis < 3; axis++) {
			solid->corners[c][axis] = packed[axis] * step[axis] + origin[axis];
			if (!isfinite(solid->corners[c][axis])) return "corner";
		}
	}
	return NULL;
}

static const char *read_faces(const IvResource *r, const uint8_t *part, IvSolid *solid) {
	uint32_t polygons = u32(part + POLYGON_COUNT), materials = part[MATERIAL_COUNT];
	const uint8_t *from = polygons <= MOST_POLYGONS ? iv_at(r, u32(part + POLYGONS), (size_t)POLYGON * polygons) : NULL;
	const uint8_t *list = iv_at(r, u32(part + MATERIALS), 4 * materials);
	if (!from) return "polygons";
	solid->faces = malloc((2 * (size_t)polygons + 1) * sizeof *solid->faces);
	for (uint32_t p = 0; p < polygons; p++, from += POLYGON) {
		uint32_t material = from[12], corner[4];
		for (int k = 0; k < 4; k++) corner[k] = u16(from + POLYGON_CORNERS + 2 * k);
		for (int k = 0; k < 4; k++)
			if (corner[k] >= solid->corner_count) return "polygon's corner";
		int triangles = corner[3] ? 2 : 1;                                 // the fourth corner is 0 in a triangle
		for (int t = 0; t < triangles; t++) {
			IvFace *face = &solid->faces[solid->face_count++];
			face->corner[0] = corner[0], face->corner[1] = corner[t + 1], face->corner[2] = corner[t + 2];
			face->material = list && material < materials ? u32(list + 4 * material) : 0;
			memcpy(face->normal, from, 12);
		}
	}
	return NULL;
}

static const char *read_part(const IvResource *r, uint32_t pointer, uint32_t model, IvCollision *out) {
	const uint8_t *part = iv_at(r, pointer, COMPOSITE_SIZE);
	if (!part) return "part";
	if (part[TYPE] == COMPOSITE) {
		uint32_t count = u16(part + CHILD_COUNT);
		const uint8_t *children = iv_at(r, u32(part + CHILDREN), 4 * count);
		if (count > MOST_PARTS || !children) return "children";
		const char *problem = NULL;
		for (uint32_t i = 0; !problem && i < count; i++) {
			uint32_t child = u32(children + 4 * i);
			const uint8_t *type = iv_at(r, child, COMPOSITE_SIZE);
			if (type && type[TYPE] == COMPOSITE) return "a composite in a composite";
			if (child) problem = read_part(r, child, model, out);
		}
		return problem;
	}
	if (part[TYPE] != GEOMETRY && part[TYPE] != TREE_GEOMETRY) { out->skipped++; return NULL; }
	if (!iv_at(r, pointer, PART)) return "part";
	out->solids = realloc(out->solids, (out->count + 1) * sizeof *out->solids);
	IvSolid *solid = memset(&out->solids[out->count++], 0, sizeof *solid);
	solid->model = model;
	memcpy(solid->low, part + LOW, 12), memcpy(solid->high, part + HIGH, 12);
	const char *problem = read_corners(r, part, solid);
	return problem ? problem : read_faces(r, part, solid);
}

static const char *read_all(const IvResource *r, IvCollision *out) {
	const uint8_t *root = r->version == COLLISION_VERSION ? iv_at(r, 0x50000000, 0x20) : NULL;
	if (!root) return "not collision";
	if (u32(root + 0x0C) != 1) return read_part(r, u32(root + 8), 0, out);  // a dictionary has its number of users there
	uint32_t count = u16(root + 0x1C);
	const uint8_t *names = iv_at(r, u32(root + 0x10), 4 * count), *parts = iv_at(r, u32(root + 0x18), 4 * count);
	if (count && (!names || !parts)) return "dictionary";
	const char *problem = NULL;
	for (uint32_t i = 0; !problem && i < count; i++) problem = read_part(r, u32(parts + 4 * i), u32(names + 4 * i), out);
	return problem;
}

int iv_collision_read(IvCollision *out, const uint8_t *file, size_t size, const char **problem) {
	IvResource resource;
	memset(out, 0, sizeof *out);
	*problem = "not a resource";
	if (!iv_resource_open(&resource, file, size)) return 0;
	*problem = read_all(&resource, out);
	iv_resource_close(&resource);
	if (!*problem) return 1;
	iv_collision_free(out);
	return 0;
}

void iv_collision_free(IvCollision *collision) {
	for (uint32_t i = 0; i < collision->count; i++) {
		free(collision->solids[i].corners);
		free(collision->solids[i].faces);
	}
	free(collision->solids);
	memset(collision, 0, sizeof *collision);
}
