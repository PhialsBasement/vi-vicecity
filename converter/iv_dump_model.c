// Writes the nearest level of a whole .wft or .wdr as plain arrays, for vehicle_glb.py. usage: iv_dump_model FILE OUT
// OUT: "IVMD", u32 shaders, u32 meshes; a shader is four names of 64 bytes (its file, diffuse, bump, specular) and u32 bucket; a mesh is u32 shader, bone, vertices, indices, then its
// vertices (3 floats place, 3 normal, 2 uv, u8 colour[4], u32 bone, 2 uv of the livery) and its indices, u32 each.
#include "iv_file.h"
#include "iv_model.h"

#include <stdio.h>
#include <stdlib.h>

static void put(FILE *out, const void *data, size_t size) {
	if (size && fwrite(data, 1, size, out) != size) perror("write"), exit(1);
}

static void put_u32(FILE *out, uint32_t value) { put(out, &value, 4); }

static void write_shader(FILE *out, const IvShader *shader) {
	put(out, shader->file, 64), put(out, shader->diffuse, 64), put(out, shader->bump, 64), put(out, shader->specular, 64);
	put_u32(out, shader->bucket);
}

static void write_mesh(FILE *out, const IvMesh *mesh) {
	put_u32(out, mesh->shader), put_u32(out, mesh->bone), put_u32(out, mesh->vertex_count), put_u32(out, mesh->index_count);
	for (uint32_t v = 0; v < mesh->vertex_count; v++) {
		const IvVertex *vertex = &mesh->vertices[v];
		put(out, vertex->position, 12), put(out, vertex->normal, 12), put(out, vertex->uv, 8), put(out, vertex->colour, 4);
		put_u32(out, vertex->bone), put(out, vertex->livery_uv, 8);
	}
	for (uint32_t i = 0; i < mesh->index_count; i++) put_u32(out, mesh->indices[i]);
}

int main(int argc, char **argv) {
	if (argc != 3) return fprintf(stderr, "usage: iv_dump_model FILE OUT\n"), 2;
	size_t size;
	const char *problem = "cannot be read";
	uint8_t *file = iv_file_read(argv[1], &size);
	IvModel *model = file ? iv_vehicle_read(file, size, &problem) : NULL;
	if (!model) return fprintf(stderr, "%s: %s\n", argv[1], problem), 1;
	FILE *out = fopen(argv[2], "wb");
	if (!out) return perror(argv[2]), 1;
	uint32_t nearest = 0;
	for (uint32_t m = 0; m < model->mesh_count; m++) nearest += model->meshes[m].detail_level == 0;
	put(out, "IVMD", 4), put_u32(out, model->shader_count), put_u32(out, nearest);
	for (uint32_t s = 0; s < model->shader_count; s++) write_shader(out, &model->shaders[s]);
	for (uint32_t m = 0; m < model->mesh_count; m++)
		if (model->meshes[m].detail_level == 0) write_mesh(out, &model->meshes[m]);
	printf("%u shaders, %u meshes, %.2f %.2f %.2f to %.2f %.2f %.2f\n", model->shader_count, nearest, model->low[0], model->low[1], model->low[2], model->high[0], model->high[1], model->high[2]);
	iv_model_free(model), free(file);
	return fclose(out) != 0;
}
