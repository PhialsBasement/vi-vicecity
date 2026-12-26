// Reads every model given and says what is in them. usage: iv_census FILE.wdr...
// With IV_LIST set, also the materials and textures of each.
#include "iv_model.h"
#include <math.h>
#include "iv_file.h"
#include <stdio.h>
#include <stdlib.h>

static const float ROUNDING = 0.05f;              // metres that a vertex may be outside of the model's own box
typedef struct { long models, unread, meshes, triangles, vertices, outside, no_normals, no_uvs, no_texture, backwards, facing; } Census;

static void count_mesh(const IvModel *model, const IvMesh *mesh, Census *c) {
	c->meshes++, c->vertices += mesh->vertex_count, c->triangles += mesh->index_count / 3;
	c->no_normals += !mesh->has_normals, c->no_uvs += !mesh->has_uvs, c->no_texture += !model->shaders[mesh->shader].diffuse[0];
	int outside = 0;
	for (uint32_t v = 0; v < mesh->vertex_count; v++)
		for (int a = 0; a < 3; a++)
			outside |= mesh->vertices[v].position[a] < model->low[a] - ROUNDING || mesh->vertices[v].position[a] > model->high[a] + ROUNDING;
	c->outside += outside;
	for (uint32_t t = 0; mesh->has_normals && t < mesh->index_count; t += 3) {
		const IvVertex *p = &mesh->vertices[mesh->indices[t]], *q = &mesh->vertices[mesh->indices[t + 1]], *r = &mesh->vertices[mesh->indices[t + 2]];
		float u[3], w[3], dot = 0;
		for (int a = 0; a < 3; a++) u[a] = q->position[a] - p->position[a], w[a] = r->position[a] - p->position[a];
		for (int a = 0; a < 3; a++) dot += (u[(a + 1) % 3] * w[(a + 2) % 3] - u[(a + 2) % 3] * w[(a + 1) % 3]) * (p->normal[a] + q->normal[a] + r->normal[a]);
		if (dot > 0) c->facing++; else if (dot < 0) c->backwards++;
	}
}

int main(int argc, char **argv) {
	Census c = {0};
	for (int i = 1; i < argc; i++) {
		size_t size;
		uint8_t *file = iv_file_read(argv[i], &size);
		if (!file) { perror(argv[i]); continue; }
		const char *problem;
		IvModel *model = iv_model_read(file, size, &problem);
		free(file);
		if (!model) { printf("unread %s: %s\n", argv[i], problem); c.unread++; continue; }
		c.models++;
		for (uint32_t m = 0; m < model->mesh_count; m++) count_mesh(model, &model->meshes[m], &c);
		for (uint32_t k = 0; getenv("IV_LIST") && k < model->shader_count; k++)
			printf("material %s %u\ntexture %s\ntexture %s\ntexture %s\n", model->shaders[k].file, model->shaders[k].bucket, model->shaders[k].diffuse, model->shaders[k].bump, model->shaders[k].specular);
		iv_model_free(model);
	}
	printf("%ld models read, %ld not\n%ld meshes, %ld triangles, %ld vertices\n", c.models, c.unread, c.meshes, c.triangles, c.vertices);
	printf("meshes with vertices outside the model's box %ld, without normals %ld, without texture coordinates %ld, without a diffuse texture %ld\n", c.outside, c.no_normals, c.no_uvs, c.no_texture);
	printf("triangles facing as their normals %ld, the other way %ld\n", c.facing, c.backwards);
	return c.unread != 0;
}
