#include "iv_floating.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>

static const float SMALLEST = 0.45f, BORDER = 0.022f;          // metres: a smaller thing is made as long as that; how wide the border is

typedef struct { float place[3], sum[3]; IvVertex *vertex; } Corner;

static int by_place(const void *a, const void *b) { return memcmp(((const Corner *)a)->place, ((const Corner *)b)->place, sizeof(float[3])); }

static void keep_nearest(IvModel *model) {
	uint32_t kept = 0;
	int nearest = IV_DETAIL_LEVELS;
	for (uint32_t m = 0; m < model->mesh_count; m++) if (model->meshes[m].detail_level < nearest) nearest = model->meshes[m].detail_level;
	for (uint32_t m = 0; m < model->mesh_count; m++) {
		IvMesh mesh = model->meshes[m];
		if (mesh.detail_level == nearest) model->meshes[kept++] = mesh;
		else free(mesh.vertices), free(mesh.indices);
	}
	model->mesh_count = kept;
}

static void find_box(IvModel *model) {
	int any = 0;
	for (uint32_t m = 0; m < model->mesh_count; m++)
		for (uint32_t v = 0; v < model->meshes[m].vertex_count; v++, any = 1)
			for (int a = 0; a < 3; a++) {
				float p = model->meshes[m].vertices[v].position[a];
				if (!any || p < model->low[a]) model->low[a] = p;
				if (!any || p > model->high[a]) model->high[a] = p;
			}
}

static void centre(IvModel *model) {
	float middle[3], longest = 0;
	find_box(model);
	for (int a = 0; a < 3; a++) middle[a] = (model->low[a] + model->high[a]) / 2, longest = fmaxf(longest, model->high[a] - model->low[a]);
	float scale = longest > 0 && longest < SMALLEST ? SMALLEST / longest : 1;
	for (uint32_t m = 0; m < model->mesh_count; m++)
		for (uint32_t v = 0; v < model->meshes[m].vertex_count; v++)
			for (int a = 0; a < 3; a++) model->meshes[m].vertices[v].position[a] = (model->meshes[m].vertices[v].position[a] - middle[a]) * scale;
}

// Moves each corner out, all vertices of one corner the same way, so that the border has no gaps.
static void move_out(IvMesh *shells, uint32_t count) {
	size_t total = 0, n = 0;
	for (uint32_t m = 0; m < count; m++) total += shells[m].vertex_count;
	Corner *corners = calloc(total + 1, sizeof *corners);
	for (uint32_t m = 0; m < count; m++)
		for (uint32_t v = 0; v < shells[m].vertex_count; v++, n++) memcpy(corners[n].place, shells[m].vertices[v].position, 12), corners[n].vertex = &shells[m].vertices[v];
	qsort(corners, total, sizeof *corners, by_place);
	for (size_t first = 0, end; first < total; first = end) {
		float way[3] = {0};
		for (end = first; end < total && !by_place(&corners[end], &corners[first]); end++)
			for (int a = 0; a < 3; a++) way[a] += corners[end].vertex->normal[a];
		float length = sqrtf(way[0] * way[0] + way[1] * way[1] + way[2] * way[2]);
		for (size_t c = first; length > 0 && c < end; c++)
			for (int a = 0; a < 3; a++) corners[c].vertex->position[a] += way[a] / length * BORDER;
	}
	free(corners);
}

// The model once more, larger and inside out: of what lies behind the thing only its rim is seen.
static IvMesh shell_of(const IvMesh *mesh, uint16_t shader) {
	IvMesh shell = *mesh;
	shell.shader = shader, shell.has_colours = 0;
	shell.vertices = memcpy(malloc(sizeof *shell.vertices * mesh->vertex_count), mesh->vertices, sizeof *shell.vertices * mesh->vertex_count);
	shell.indices = malloc(sizeof *shell.indices * mesh->index_count);
	for (uint32_t i = 0; i + 2 < mesh->index_count; i += 3) shell.indices[i] = mesh->indices[i], shell.indices[i + 1] = mesh->indices[i + 2], shell.indices[i + 2] = mesh->indices[i + 1];
	return shell;
}

void iv_make_floating(IvModel *model) {
	keep_nearest(model), centre(model);
	uint32_t count = model->mesh_count;
	IvShader border = {.file = "gta_emissive", .diffuse = IV_BORDER_TEXTURE};
	model->shaders = realloc(model->shaders, (model->shader_count + 1) * sizeof *model->shaders);
	model->shaders[model->shader_count] = border;
	model->meshes = realloc(model->meshes, 2 * count * sizeof *model->meshes);
	for (uint32_t m = 0; m < count; m++) model->meshes[count + m] = shell_of(&model->meshes[m], model->shader_count);
	move_out(model->meshes + count, count);
	model->shader_count++, model->mesh_count = 2 * count;
	find_box(model);
}
