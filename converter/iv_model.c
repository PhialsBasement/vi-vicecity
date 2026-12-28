#include "iv_model.h"
#include "iv_resource.h"
#include "iv_text.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>

enum { MODEL_VERSION = 110, FRAGMENT_VERSION = 112, MOST_MODELS = 256, MOST_GEOMETRIES = 1024, MOST_SHADERS = 512, MOST_PARAMETERS = 64 };
// A drawable's fields.
enum { SHADER_GROUP = 0x08, LOW = 0x20, HIGH = 0x30, MODEL_LISTS = 0x40, DISTANCES = 0x50, DRAWABLE_SIZE = 0x80 };
// A fragment, a model that comes apart: its drawable has the shaders and the skeleton, and each piece a drawable with a shape.
enum { F_DRAWABLE = 0xB4, F_PIECES = 0xD4, F_PIECE_COUNT = 0x1F3, FRAGMENT_SIZE = 0x1F4, PIECE_BONE = 0x0E, PIECE_DRAWABLE = 0x90, PIECE_SIZE = 0x98 };
enum { BONE_LIST = 0x38, BONE_COUNT = 0x3E };        // of a geometry
enum { BONE = 0x17 };            // of a submodel
enum { SKELETON = 0x0C, SKELETON_PARENTS = 0x04, SKELETON_MATRICES = 0x10, SKELETON_BONES = 0x14, SKELETON_SIZE = 0x18, MATRIX = 64 };
// Each parameter's name, as the game hashes it.
static const uint32_t DIFFUSE = 0x2B5170FD, BUMP = 0x46B7C64F, SPECULAR = 0x608799C6;
// Vertex elements by bit, and the four-bit types they have.
enum { POSITION, WEIGHTS, BLEND_INDICES, NORMAL, COLOUR, SPECULAR_COLOUR, UV0, ELEMENTS = 16 };
enum { HALF2 = 1, FLOAT1 = 4, FLOAT2 = 5, FLOAT3 = 6, FLOAT4 = 7, BYTES4 = 8, COLOUR4 = 9, DEC3 = 10 };
static const uint8_t TYPE_SIZE[16] = {2, 4, 6, 8, 4, 8, 12, 16, 4, 4, 4, 0, 0, 0, 0, 0};

static uint32_t u32(const uint8_t *at) { uint32_t v; memcpy(&v, at, 4); return v; }
static uint16_t u16(const uint8_t *at) { uint16_t v; memcpy(&v, at, 2); return v; }

static void read_texture_name(const IvResource *r, uint32_t texture, char out[64]) {
	const uint8_t *header = iv_at(r, texture, 0x18);
	iv_texture_name(r, header ? u32(header + 0x14) : 0, out);
}

static int read_shader(const IvResource *r, uint32_t pointer, IvShader *shader) {
	const uint8_t *s = iv_at(r, pointer, 0x5C);
	if (!s) return 0;
	uint32_t count = u32(s + 0x1C);
	shader->name = u32(s + 0x28);
	shader->bucket = s[0x09];
	iv_texture_name(r, u32(s + 0x44), shader->file);
	if (count > MOST_PARAMETERS) return 0;
	const uint8_t *values = iv_at(r, u32(s + 0x14), 4 * count), *types = iv_at(r, u32(s + 0x24), count), *names = iv_at(r, u32(s + 0x34), 4 * count);
	if (count && (!values || !types || !names)) return 0;
	for (uint32_t i = 0; i < count; i++) {
		if (types[i] != 0) continue;                                       // 0 is a texture
		uint32_t name = u32(names + 4 * i);
		char *out = name == DIFFUSE ? shader->diffuse : name == BUMP ? shader->bump : name == SPECULAR ? shader->specular : NULL;
		if (out) read_texture_name(r, u32(values + 4 * i), out);
	}
	return 1;
}

static int read_shaders(const IvResource *r, uint32_t group_pointer, IvModel *model) {
	const uint8_t *group = iv_at(r, group_pointer, 0x10);
	if (!group) return 0;
	uint32_t count = u16(group + 0x0C);
	const uint8_t *list = iv_at(r, u32(group + 0x08), 4 * count);
	if (count > MOST_SHADERS || (count && !list)) return 0;
	model->shaders = calloc(count + 1, sizeof *model->shaders);
	model->shader_count = count;
	for (uint32_t i = 0; i < count; i++)
		if (!read_shader(r, u32(list + 4 * i), &model->shaders[i])) return 0;
	return 1;
}

static void read_normal(const uint8_t *at, int type, float out[3]) {
	if (type == FLOAT3 || type == FLOAT4) { memcpy(out, at, 12); return; }
	uint32_t packed = u32(at);
	for (int axis = 0; axis < 3; axis++) out[axis] = ((int32_t)(packed << (22 - 10 * axis)) >> 22) / 511.0f;
}

static uint8_t heaviest(const uint8_t *weights, const uint8_t *bones) {
	int most = 0;
	for (int i = 1; i < 4; i++) if (weights[i] > weights[most]) most = i;
	return bones[most];
}

static int read_vertices(const IvResource *r, const uint8_t *buffer, IvMesh *mesh) {
	const uint8_t *declaration = iv_at(r, u32(buffer + 0x10), 16);
	uint32_t stride = u32(buffer + 0x0C);
	if (!declaration || !stride || stride > 256) return 0;
	const uint8_t *data = iv_at(r, u32(buffer + 0x18), (size_t)stride * mesh->vertex_count);
	if (!data) data = iv_at(r, u32(buffer + 0x08), (size_t)stride * mesh->vertex_count);
	uint32_t used = u32(declaration);
	uint64_t types;
	memcpy(&types, declaration + 8, 8);
	int offset[ELEMENTS], type[ELEMENTS];
	uint32_t at = 0;
	for (int e = 0; e < ELEMENTS; e++) {
		offset[e] = -1, type[e] = types >> (4 * e) & 15;
		if (!(used >> e & 1)) continue;
		if (!TYPE_SIZE[type[e]]) return 0;
		offset[e] = at, at += TYPE_SIZE[type[e]];
	}
	if (!data || at != stride || offset[POSITION] || type[POSITION] != FLOAT3) return 0;
	mesh->has_normals = offset[NORMAL] >= 0 && (type[NORMAL] == FLOAT3 || type[NORMAL] == FLOAT4 || type[NORMAL] == DEC3);
	mesh->has_uvs = offset[UV0] >= 0 && type[UV0] == FLOAT2;
	mesh->has_colours = offset[COLOUR] >= 0;
	mesh->vertices = calloc(mesh->vertex_count, sizeof *mesh->vertices);
	for (uint32_t v = 0; v < mesh->vertex_count; v++) {
		const uint8_t *from = data + (size_t)v * stride;
		IvVertex *to = &mesh->vertices[v];
		memcpy(to->position, from, 12);
		if (mesh->has_normals) read_normal(from + offset[NORMAL], type[NORMAL], to->normal);
		if (mesh->has_uvs) memcpy(to->uv, from + offset[UV0], 8);
		if (offset[UV0 + 1] >= 0 && type[UV0 + 1] == FLOAT2) memcpy(to->livery_uv, from + offset[UV0 + 1], 8);
		if (mesh->has_colours) memcpy(to->colour, from + offset[COLOUR], 4);
		if (offset[WEIGHTS] >= 0 && offset[BLEND_INDICES] >= 0) to->bone = heaviest(from + offset[WEIGHTS], from + offset[BLEND_INDICES]);
		for (int axis = 0; axis < 3; axis++)
			if (!isfinite(to->position[axis])) return 0;
	}
	return 1;
}

// A mesh with weights numbers its bones by a list of its own.
static void name_bones(const IvResource *r, uint32_t geometry, IvMesh *mesh) {
	const uint8_t *g = iv_at(r, geometry, BONE_COUNT + 2);
	uint32_t count = g ? u16(g + BONE_COUNT) : 0;
	const uint8_t *list = count ? iv_at(r, u32(g + BONE_LIST), 2 * count) : NULL;
	for (uint32_t v = 0; list && v < mesh->vertex_count; v++) mesh->vertices[v].bone = mesh->vertices[v].bone < count ? u16(list + 2 * mesh->vertices[v].bone) : 0;
}

static int read_geometry(const IvResource *r, uint32_t pointer, IvMesh *mesh) {
	const uint8_t *g = iv_at(r, pointer, 0x40);
	const uint8_t *vertices = g ? iv_at(r, u32(g + 0x0C), 0x20) : NULL, *indices = g ? iv_at(r, u32(g + 0x1C), 0x0C) : NULL;
	if (!vertices || !indices) return 0;
	mesh->vertex_count = u16(g + 0x34);
	mesh->index_count = u32(g + 0x2C);
	if (!mesh->vertex_count || mesh->index_count % 3 || u16(vertices + 4) != mesh->vertex_count) return 0;
	const uint8_t *data = iv_at(r, u32(indices + 8), 2 * (size_t)mesh->index_count);
	if (!data || !read_vertices(r, vertices, mesh)) return 0;
	name_bones(r, pointer, mesh);
	mesh->indices = malloc(2 * (size_t)mesh->index_count + 1);
	memcpy(mesh->indices, data, 2 * (size_t)mesh->index_count);
	for (uint32_t i = 0; i < mesh->index_count; i++)
		if (mesh->indices[i] >= mesh->vertex_count) return 0;
	return 1;
}

static int read_submodel(const IvResource *r, uint32_t pointer, int level, IvModel *model) {
	const uint8_t *m = iv_at(r, pointer, 0x1C);
	if (!m) return 0;
	uint32_t count = u16(m + 0x08);
	const uint8_t *list = iv_at(r, u32(m + 0x04), 4 * count), *shaders = iv_at(r, u32(m + 0x10), 2 * count);
	if (count > MOST_GEOMETRIES || !list || !shaders) return 0;
	model->meshes = realloc(model->meshes, (model->mesh_count + count) * sizeof *model->meshes);
	memset(model->meshes + model->mesh_count, 0, count * sizeof *model->meshes);
	for (uint32_t i = 0; i < count; i++) {
		IvMesh *mesh = &model->meshes[model->mesh_count++];
		mesh->detail_level = level;
		mesh->bone = m[BONE];
		mesh->shader = u16(shaders + 2 * i);
		if (mesh->shader >= model->shader_count || !read_geometry(r, u32(list + 4 * i), mesh)) return 0;
	}
	return 1;
}

static int read_level(const IvResource *r, uint32_t pointer, int level, IvModel *model) {
	const uint8_t *collection = iv_at(r, pointer, 8);
	uint32_t count = collection ? u16(collection + 4) : 0;
	const uint8_t *list = collection ? iv_at(r, u32(collection), 4 * count) : NULL;
	if (!list || count > MOST_MODELS) return 0;
	for (uint32_t i = 0; i < count; i++)
		if (!read_submodel(r, u32(list + 4 * i), level, model)) return 0;
	return 1;
}

static int read_levels(const IvResource *r, const uint8_t *drawable, IvModel *model) {
	for (int level = 0; level < IV_DETAIL_LEVELS; level++) {
		uint32_t list = u32(drawable + MODEL_LISTS + 4 * level);
		if (list && !read_level(r, list, level, model)) return 0;
	}
	return 1;
}

static void place(IvMesh *mesh, const float m[16]) {
	for (uint32_t v = 0; v < mesh->vertex_count; v++) {
		float p[3], n[3];
		memcpy(p, mesh->vertices[v].position, 12), memcpy(n, mesh->vertices[v].normal, 12);
		for (int a = 0; a < 3; a++) {
			mesh->vertices[v].position[a] = p[0] * m[a] + p[1] * m[4 + a] + p[2] * m[8 + a] + m[12 + a];
			mesh->vertices[v].normal[a] = n[0] * m[a] + n[1] * m[4 + a] + n[2] * m[8 + a];
		}
	}
}

typedef struct { const uint8_t *matrices, *parents; uint32_t bones; } Skeleton;

// A bone's matrix is relative to its parent, which comes before it; the first bone is the root.
static void place_on_bone(IvMesh *mesh, const Skeleton *skeleton, uint32_t bone) {
	for (;;) {
		float matrix[16];
		memcpy(matrix, skeleton->matrices + MATRIX * bone, MATRIX);
		place(mesh, matrix);
		uint32_t parent = u32(skeleton->parents + 4 * bone);
		if (parent >= bone) return;
		bone = parent;
	}
}

static const char *read_piece(const IvResource *r, uint32_t pointer, const Skeleton *skeleton, IvModel *model) {
	const uint8_t *piece = iv_at(r, pointer, PIECE_SIZE);
	if (!piece) return "piece";
	const uint8_t *drawable = iv_at(r, u32(piece + PIECE_DRAWABLE), DRAWABLE_SIZE);
	if (!drawable) return NULL;                                        // one that is only solid
	uint32_t first = model->mesh_count, bone = u16(piece + PIECE_BONE);
	if (!read_levels(r, drawable, model)) return "a piece's geometry";
	if (!skeleton->matrices || !skeleton->parents || bone >= skeleton->bones) return NULL;
	for (uint32_t m = first; m < model->mesh_count; m++) place_on_bone(&model->meshes[m], skeleton, bone);
	return NULL;
}

static void measure(IvModel *model) {
	int first = 1;
	for (uint32_t m = 0; m < model->mesh_count; m++)
		for (uint32_t v = 0; v < model->meshes[m].vertex_count; v++, first = 0)
			for (int a = 0; a < 3; a++) {
				float at = model->meshes[m].vertices[v].position[a];
				if (first || at < model->low[a]) model->low[a] = at;
				if (first || at > model->high[a]) model->high[a] = at;
			}
}

static const char *read_fragment(const IvResource *r, IvModel *model) {
	const uint8_t *f = iv_at(r, 0x50000000, FRAGMENT_SIZE), *d = f ? iv_at(r, u32(f + F_DRAWABLE), DRAWABLE_SIZE) : NULL;
	if (!d) return "no drawable";
	uint32_t count = f[F_PIECE_COUNT];
	const uint8_t *pieces = iv_at(r, u32(f + F_PIECES), 4 * count), *bones = iv_at(r, u32(d + SKELETON), SKELETON_SIZE);
	Skeleton skeleton = {.bones = bones ? u16(bones + SKELETON_BONES) : 0};
	if (bones) skeleton.matrices = iv_at(r, u32(bones + SKELETON_MATRICES), MATRIX * skeleton.bones), skeleton.parents = iv_at(r, u32(bones + SKELETON_PARENTS), 4 * skeleton.bones);
	if (!pieces) return "pieces";
	if (!read_shaders(r, u32(d + SHADER_GROUP), model)) return "shaders";
	const char *problem = NULL;
	for (uint32_t i = 0; !problem && i < count; i++) problem = read_piece(r, u32(pieces + 4 * i), &skeleton, model);
	if (problem || model->is_vehicle) return problem;
	if (!model->mesh_count && !read_levels(r, d, model)) return "geometry";
	measure(model);
	return model->mesh_count ? NULL : "empty";
}

// A vehicle's body is in the whole, and each piece has only what comes off with more than one look, such as a wheel.
static const char *read_vehicle(const IvResource *r, IvModel *model) {
	const uint8_t *f = iv_at(r, 0x50000000, FRAGMENT_SIZE), *d = f ? iv_at(r, u32(f + F_DRAWABLE), DRAWABLE_SIZE) : NULL;
	const char *problem = d ? read_fragment(r, model) : "no drawable";
	if (problem) return problem;
	uint32_t in_pieces = model->mesh_count;
	if (!read_levels(r, d, model)) return "geometry";
	model->first_of_whole = in_pieces;
	measure(model);
	return NULL;
}

static const char *read_drawable(const IvResource *r, IvModel *model) {
	if (r->version == FRAGMENT_VERSION) return model->is_vehicle ? read_vehicle(r, model) : read_fragment(r, model);
	if (r->version != MODEL_VERSION) return "not a model";
	const uint8_t *d = iv_at(r, 0x50000000, DRAWABLE_SIZE);
	if (!d) return "no drawable";
	memcpy(model->low, d + LOW, 12);
	memcpy(model->high, d + HIGH, 12);
	memcpy(model->detail_distance, d + DISTANCES, 16);
	if (!read_shaders(r, u32(d + SHADER_GROUP), model)) return "shaders";
	if (!read_levels(r, d, model)) return "geometry";
	return model->mesh_count ? NULL : "empty";
}

static IvModel *read_model(const uint8_t *file, size_t size, int is_vehicle, const char **problem) {
	IvResource resource;
	*problem = "not a resource";
	if (!iv_resource_open(&resource, file, size)) return NULL;
	IvModel *model = calloc(1, sizeof *model);
	model->is_vehicle = is_vehicle;
	*problem = read_drawable(&resource, model);
	iv_resource_close(&resource);
	if (!*problem) return model;
	iv_model_free(model);
	return NULL;
}

IvModel *iv_model_read(const uint8_t *file, size_t size, const char **problem) { return read_model(file, size, 0, problem); }
IvModel *iv_vehicle_read(const uint8_t *file, size_t size, const char **problem) { return read_model(file, size, 1, problem); }

void iv_model_free(IvModel *model) {
	for (uint32_t i = 0; i < model->mesh_count; i++) {
		free(model->meshes[i].vertices);
		free(model->meshes[i].indices);
	}
	free(model->meshes);
	free(model->shaders);
	free(model);
}
