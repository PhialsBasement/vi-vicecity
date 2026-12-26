#include "vi_drawable.h"
#include "vi_material.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>

// Sizes of the structures, and their fields. Read in the game's files; see NOTES.md.
enum { DRAWABLE = 0xE0, D_PAGES = 0x08, D_SHADERS = 0x10, D_CENTRE = 0x20, D_RADIUS = 0x2C, D_LOW = 0x30, D_HIGH = 0x40, D_NEAREST = 0x50,
	D_DISTANCES = 0x70, D_PASSES = 0x80, D_NAME = 0xA8, D_KIND = 0xB8, LEVELS = 4 };
enum { MOST_PIECES = 4, PAGE_MAP = 0x10 + 8 * MOST_PIECES };    // at load the game notes the address of every piece of the file here
enum { SHADER_GROUP = 0x40, G_LIST = 0x10 };
enum { MODEL = 0x40, M_GEOMETRIES = 0x08, M_ONE = 0x14, M_BOXES = 0x18, M_SHADER_OF = 0x20, M_KIND = 0x30, M_LEVELS = 0x34, BOX = 0x20 };
enum { GEOMETRY = 0x50, E_VERTICES = 0x08, E_CLUSTERS = 0x40 };
enum { BUFFER = 0x50, B_LENGTH = 0x08, B_UNIT = 0x0C, B_USE = 0x10, B_DATA = 0x18, B_VIEW = 0x28, B_LAYOUT = 0x40, VIEW = 0x20 };
enum { CLUSTERS = 0x20, LAYOUT = 0x140, L_SIZES = 0xD0, L_FORMATS = 0x104, L_COUNT = 0x138, L_SLOTS = 52 };
enum { SLOT_POSITION = 0, SLOT_NORMAL = 4, SLOT_WEIGHTS = 16, SLOT_BONES = 20, SLOT_COLOUR = 24, SLOT_TINT = 25, SLOT_UV = 28 };
static const uint32_t VERTEX_UNIT = 0x00090004, VERTEX_USE = 0x1601, CLUSTER_UNIT = 0x00080004, CLUSTER_USE = 0x1380;
static const uint64_t VIEW_WORDS = 0xFFFFFFFFFFFF0214;
static const uint32_t MODEL_KIND = 0x2400, DRAWABLE_KIND = 0x103;
static const float FARTHEST = 9998;                      // metres that a level of detail shows to: always

static void put_list(ViBlock *s, size_t at, size_t list, uint16_t count) {
	vi_point(s, at, list), vi_put16(s, at + 8, count), vi_put16(s, at + 10, count);
}

static size_t add_view(ViBlock *s) {
	size_t view = vi_block_add(s, VIEW);
	vi_put64(s, view + 0x10, VIEW_WORDS);
	return view;
}

static size_t add_buffer(ViBlock *s, ViBlock *graphics, const uint8_t *data, size_t size, uint32_t unit, uint32_t use) {
	size_t buffer = vi_block_add(s, BUFFER), at = vi_block_add(graphics, size);
	vi_put(graphics, at, data, size);
	vi_put32(s, buffer + B_LENGTH, size / 4), vi_put32(s, buffer + B_UNIT, unit), vi_put32(s, buffer + B_USE, use);
	vi_put64(s, buffer + B_DATA, VI_GRAPHICS + at);
	vi_point(s, buffer + B_VIEW, add_view(s));
	return buffer;
}

static size_t add_layout(ViBlock *s, const ViGeometry *g) {
	const struct { uint8_t slot, size, format; int there; } STREAMS[] = {{SLOT_POSITION, 8, 0x10, 1}, {SLOT_NORMAL, 4, 0x29, 1}, {SLOT_COLOUR, 4, 0x1C, 1}, {SLOT_UV, 8, 0x10, 1},
		{SLOT_WEIGHTS, 4, 0x1C, g->has_bones}, {SLOT_BONES, 4, 0x1E, g->has_bones}, {SLOT_TINT, 4, 0x1C, g->has_tint}};
	size_t layout = vi_block_add(s, LAYOUT), count = sizeof STREAMS / sizeof *STREAMS;
	uint32_t offset = VI_VERTEX_HEADER, stride = VI_STRIDE + (g->has_bones ? VI_BONE_STRIDE : 0) + (g->has_tint ? VI_TINT_STRIDE : 0);
	for (int slot = 0; slot < L_SLOTS; slot++) vi_put32(s, layout + 4 * slot, VI_VERTEX_HEADER);
	for (size_t i = 0; i < count; i++) {
		if (!STREAMS[i].there) continue;
		vi_put32(s, layout + 4 * STREAMS[i].slot, offset);
		s->data[layout + L_SIZES + STREAMS[i].slot] = STREAMS[i].size, s->data[layout + L_FORMATS + STREAMS[i].slot] = STREAMS[i].format;
		offset += STREAMS[i].size * g->vertex_count;
	}
	vi_put32(s, layout + L_COUNT, g->vertex_count << 10 | stride / 4 << 4 | 1);
	return layout;
}

static size_t add_geometry(ViBlock *s, ViBlock *graphics, const ViGeometry *g) {
	size_t geometry = vi_block_add(s, GEOMETRY);
	size_t vertices = add_buffer(s, graphics, g->vertices, g->vertices_size, VERTEX_UNIT, VERTEX_USE);
	vi_point(s, vertices + B_LAYOUT, add_layout(s, g));
	size_t clusters = vi_block_add(s, CLUSTERS);
	vi_point(s, clusters, add_buffer(s, graphics, g->clusters, g->clusters_size, CLUSTER_UNIT, CLUSTER_USE));
	vi_put16(s, clusters + 0x08, g->cluster_count), vi_put16(s, clusters + 0x0A, g->triangle_count), vi_put32(s, clusters + 0x0C, g->reference_count << 8);
	vi_point(s, geometry + E_VERTICES, vertices), vi_point(s, geometry + E_CLUSTERS, clusters);
	return geometry;
}

static void put_corner(ViBlock *s, size_t at, const float p[3], float last) {
	vi_put(s, at, p, 12), vi_put_float(s, at + 12, last);
}

static void grow(float low[3], float high[3], const ViGeometry *g, int first) {
	for (int a = 0; a < 3; a++) {
		if (first || g->low[a] < low[a]) low[a] = g->low[a];
		if (first || g->high[a] > high[a]) high[a] = g->high[a];
	}
}

static size_t add_model(ViBlock *s, ViBlock *graphics, const ViGeometry *g, const ViMesh *meshes, uint32_t count, const float low[3], const float high[3]) {
	size_t model = vi_block_add(s, MODEL), list = vi_block_add(s, 8 * (size_t)count), shader_of = vi_block_add(s, 2 * (size_t)count);
	uint32_t boxes = count + (count > 1);                            // with several, first one round them all
	size_t box = vi_block_add(s, BOX * (size_t)boxes);
	if (count > 1) put_corner(s, box, low, low[0]), put_corner(s, box + 16, high, high[0]);
	for (uint32_t i = 0; i < count; i++) {
		size_t at = box + BOX * (size_t)(i + (count > 1));
		put_corner(s, at, g[i].low, g[i].low[0]), put_corner(s, at + 16, g[i].high, g[i].high[0]);
		vi_put16(s, shader_of + 2 * i, meshes[i].material);
		vi_point(s, list + 8 * i, add_geometry(s, graphics, &g[i]));
	}
	put_list(s, model + M_GEOMETRIES, list, count);
	vi_put32(s, model + M_ONE, 0x10000), vi_point(s, model + M_BOXES, box), vi_point(s, model + M_SHADER_OF, shader_of);
	vi_put32(s, model + M_KIND, MODEL_KIND);
	s->data[model + M_LEVELS] = 0xFF, s->data[model + M_LEVELS + 1] = 2 * count, vi_put16(s, model + M_LEVELS + 2, count);
	return model;
}

// The game loads the whole pages of a part apart from the rest, and nothing may lie across: then the rest is made a whole page too.
static void close_pages(ViBlock *graphics) {
	size_t edge = graphics->size / VI_PAGE * VI_PAGE;
	if (!edge || graphics->across < edge || graphics->size == edge) return;
	size_t end = graphics->size;
	vi_block_add(graphics, (end + VI_PAGE - 1) / VI_PAGE * VI_PAGE - end);
}

// How many pieces the game loads a part in: its whole pages, and the rest.
static uint8_t pieces(size_t size) { return (size >= VI_PAGE) + (size % VI_PAGE != 0); }

void vi_drawable_fill(ViBlock *s, ViBlock *graphics, size_t drawable, const ViGeometry *g, const ViMesh *meshes, uint32_t mesh_count, const ViMaterial *materials, uint32_t material_count) {
	float low[3], high[3], centre[3], radius = 0;
	uint32_t passes = 0;
	for (uint32_t i = 0; i < mesh_count; i++) grow(low, high, &g[i], !i);
	for (int a = 0; a < 3; a++) centre[a] = (low[a] + high[a]) / 2, radius += (high[a] - low[a]) * (high[a] - low[a]) / 4;
	size_t group = vi_block_add(s, SHADER_GROUP), shaders = vi_block_add(s, 8 * (size_t)material_count), nearest = vi_block_add(s, 0x10), models = vi_block_add(s, 8);
	vi_point(s, drawable + D_SHADERS, group), put_list(s, group + G_LIST, shaders, material_count);
	put_corner(s, drawable + D_CENTRE, centre, sqrtf(radius)), put_corner(s, drawable + D_LOW, low, 0), put_corner(s, drawable + D_HIGH, high, 0);
	for (uint32_t i = 0; i < material_count; i++) {
		size_t material = vi_material_add(s, &materials[i]);
		vi_point(s, shaders + 8 * i, material), passes |= 1u << materials[i].pass;
	}
	for (int level = 0; level < LEVELS; level++) {
		vi_put64(s, drawable + D_NEAREST + 8 * level, 0), vi_put32(s, drawable + D_PASSES + 4 * level, 0);
		vi_put_float(s, drawable + D_DISTANCES + 4 * level, FARTHEST);
	}
	vi_put32(s, drawable + D_PASSES, 0xFF00 | passes);
	size_t model = add_model(s, graphics, g, meshes, mesh_count, low, high);
	vi_point(s, drawable + D_NEAREST, nearest), put_list(s, nearest, models, 1), vi_point(s, models, model);
}

void vi_page_map_add(ViBlock *s, ViBlock *graphics, size_t at) {
	size_t page_map = vi_block_add(s, PAGE_MAP);
	vi_point(s, at, page_map);
	close_pages(graphics);
	s->data[page_map + 8] = pieces(s->size), s->data[page_map + 9] = pieces(graphics->size);
}

static void add_drawable(ViBlock *s, ViBlock *graphics, const char *name, const ViGeometry *g, const ViMesh *meshes, uint32_t mesh_count, const ViMaterial *materials, uint32_t material_count) {
	size_t drawable = vi_block_add(s, DRAWABLE), text = vi_block_add(s, strlen(name) + 5);
	vi_put32(s, drawable + D_KIND, DRAWABLE_KIND);
	vi_put(s, text, name, strlen(name)), vi_put(s, text + strlen(name), ".#dr", 5), vi_point(s, drawable + D_NAME, text);
	vi_drawable_fill(s, graphics, drawable, g, meshes, mesh_count, materials, material_count);
	vi_page_map_add(s, graphics, drawable + D_PAGES);
}

const char *vi_model_write(ViFile *out, const char *name, const ViMesh *meshes, uint32_t mesh_count, const ViMaterial *materials, uint32_t material_count) {
	memset(out, 0, sizeof *out);
	if (!mesh_count || mesh_count > 127 || !material_count) return "no meshes, or more than 127";
	ViGeometry *geometries = calloc(mesh_count, sizeof *geometries);
	const char *problem = NULL;
	for (uint32_t i = 0; !problem && i < mesh_count; i++) problem = meshes[i].material >= material_count ? "no such material" : vi_geometry_write(&geometries[i], &meshes[i]);
	if (!problem) {
		ViBlock system = {0}, graphics = {0};
		add_drawable(&system, &graphics, name, geometries, meshes, mesh_count, materials, material_count);
		out->system_size = system.size, out->size = system.size + graphics.size;
		out->data = realloc(system.data, out->size);
		memcpy(out->data + system.size, graphics.data, graphics.size);
		free(graphics.data);
	}
	for (uint32_t i = 0; i < mesh_count; i++) vi_geometry_free(&geometries[i]);
	free(geometries);
	return problem;
}
