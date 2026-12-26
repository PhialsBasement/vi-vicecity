// Ties every placement of the city to its definition and files, and says what is missing.
// usage: iv_city UNPACKED GAME_FOLDER OUT.tsv        UNPACKED: from unpack.sh
#include "iv_collision.h"
#include "iv_file.h"
#include "iv_model.h"
#include "iv_placement.h"
#include <dirent.h>
#include <glob.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>

enum { MOST_FILES = 20000, PATH = 1024, GRID = 1 << 23, SAMPLES = 64 };
static const float CELL = 0.25f;                   // metres: corners this near count as the same place
static const float TURNED = 0.05f;                 // of a rotation's z: less than this tells nothing

typedef struct { char *names[MOST_FILES]; int count; } Names;
typedef struct { uint8_t *cells; } Corners;
typedef struct { long placed, undefined, no_model, no_textures, interiors, parts, stand_ins, bad_stand_ins; } Counts;
// A file of placements, and which of them only stand in for a detailed one from afar.
typedef struct { const char *name; IvPlacements placements; uint8_t *stands_in; } Area;
typedef struct { Area *items; size_t count; } Areas;

static int by_name(const void *a, const void *b) { return strcasecmp(*(char *const *)a, *(char *const *)b); }

static void add_names(Names *names, const char *folder, const char *suffix) {
	DIR *directory = opendir(folder);
	for (struct dirent *e; directory && (e = readdir(directory)) && names->count < MOST_FILES;) {
		char *dot = strrchr(e->d_name, '.');
		if (dot && !strcasecmp(dot, suffix)) names->names[names->count++] = strndup(e->d_name, dot - e->d_name);
	}
	if (directory) closedir(directory);
	qsort(names->names, names->count, sizeof *names->names, by_name);
}

static int has(const Names *names, const char *name) {
	return bsearch(&name, names->names, names->count, sizeof *names->names, by_name) != NULL;
}

static uint32_t cell_of(const float p[3]) {
	uint32_t x = lroundf(p[0] / CELL), y = lroundf(p[1] / CELL), z = lroundf(p[2] / CELL);
	return (x * 73856093u ^ y * 19349663u ^ z * 83492791u) & (GRID - 1);
}

// Marks where the map's own collision has corners.
static void mark_corners(Corners *corners, const char *path) {
	size_t size;
	const char *problem;
	IvCollision collision;
	uint8_t *file = iv_file_read(path, &size);
	if (file && iv_collision_read(&collision, file, size, &problem)) {
		for (uint32_t s = 0; s < collision.count; s++)
			for (uint32_t c = 0; c < collision.solids[s].corner_count; c++) corners->cells[cell_of(collision.solids[s].corners[c])] = 1;
		iv_collision_free(&collision);
	}
	free(file);
}

static void turned(const float q[4], const float v[3], float sign, float out[3]) {
	float x = sign * q[0], y = sign * q[1], z = sign * q[2], w = q[3];
	float t[3] = {2 * (y * v[2] - z * v[1]), 2 * (z * v[0] - x * v[2]), 2 * (x * v[1] - y * v[0])};
	out[0] = v[0] + w * t[0] + y * t[2] - z * t[1];
	out[1] = v[1] + w * t[1] + z * t[0] - x * t[2];
	out[2] = v[2] + w * t[2] + x * t[1] - y * t[0];
}

// How many of a placed model's vertices are on corners of the collision, with its rotation as it is and the other way round.
static void compare_rotations(const Corners *corners, const IvPlacement *p, const char *path, long hits[2], long *tried) {
	size_t size;
	const char *problem;
	uint8_t *file = iv_file_read(path, &size);
	IvModel *model = file ? iv_model_read(file, size, &problem) : NULL;
	free(file);
	if (!model) return;
	for (uint32_t m = 0; m < model->mesh_count; m++) {
		const IvMesh *mesh = &model->meshes[m];
		uint32_t step = mesh->vertex_count / SAMPLES + 1;
		for (uint32_t v = 0; v < mesh->vertex_count; v += step, ++*tried)
			for (int way = 0; way < 2; way++) {
				float at[3];
				turned(p->rotation, mesh->vertices[v].position, way ? -1 : 1, at);
				for (int a = 0; a < 3; a++) at[a] += p->position[a];
				hits[way] += corners->cells[cell_of(at)];
			}
	}
	iv_model_free(model);
}

static void read_definitions(IvDefinitions *definitions, const char *game) {
	char pattern[PATH];
	glob_t found = {0};
	snprintf(pattern, sizeof pattern, "%s/pc/data/maps/vc_*/*.[iI][dD][eE]", game);
	glob(pattern, 0, NULL, &found);
	for (size_t i = 0; i < found.gl_pathc; i++) {
		size_t size;
		char *text = (char *)iv_file_read(found.gl_pathv[i], &size);
		if (!text) continue;
		text[size] = 0;
		iv_definitions_read(definitions, text);
		free(text);
	}
	globfree(&found);
}

static void write_item(FILE *out, const char *file, uint32_t index, const IvDefinition *d, const float p[3], const float q[4], float far_distance, uint32_t flags) {
	fprintf(out, "%s\t%u\t%s\t%s\t%c\t%.4f\t%.4f\t%.4f\t%.6f\t%.6f\t%.6f\t%.6f\t%g\t%g\t%u\t%u\n", file, index, d->model, d->textures, d->kind, p[0], p[1], p[2],
		q[0], q[1], q[2], q[3], d->draw_distance, far_distance, d->hours, flags);
}

// The things in a placed interior, each as a placement of its own, in a file named after the interior.
static void write_interior(FILE *out, IvDefinitions *definitions, const IvPlacement *placed, const char *name, const Names *models, Counts *c) {
	char file[IV_WORD + 4];
	snprintf(file, sizeof file, "%s.mlo", name);
	uint32_t interior = placed->model;
	for (uint32_t i = 0, index = 0; i < definitions->part_count; i++) {
		const IvPart *part = &definitions->parts[i];
		if (part->interior != interior) continue;
		const IvDefinition *d = iv_definition_find(definitions, iv_hash(part->model));
		if (!d || !has(models, part->model)) { printf("no %s for %s in %s\n", d ? "model" : "definition", part->model, name); c->no_model++; continue; }
		// The interior's own rotation is stored the other way round, and so must the part's be: (interior * part) turned back.
		const float *a = part->rotation, *b = placed->rotation;
		float stored[4] = {-a[0] * b[3] + b[0] * a[3] - (a[1] * b[2] - a[2] * b[1]), -a[1] * b[3] + b[1] * a[3] - (a[2] * b[0] - a[0] * b[2]),
			-a[2] * b[3] + b[2] * a[3] - (a[0] * b[1] - a[1] * b[0]), a[3] * b[3] + a[0] * b[0] + a[1] * b[1] + a[2] * b[2]};
		float at[3];
		turned(placed->rotation, part->position, -1, at);
		for (int k = 0; k < 3; k++) at[k] += placed->position[k];
		write_item(out, file, index++, d, at, stored, d->draw_distance, placed->flags), c->parts++;
	}
}

// The main file of the area that a file belongs to: vc_x.wpl for vc_x_stream0.wpl. Its placements are the stand-ins of both.
static const Area *main_area(const Areas *areas, const char *name) {
	const char *stream = strstr(name, "_stream");
	size_t length = stream ? (size_t)(stream - name) : strcspn(name, ".");
	for (size_t i = 0; i < areas->count; i++)
		if (!strncasecmp(areas->items[i].name, name, length) && !strcasecmp(areas->items[i].name + length, ".wpl")) return &areas->items[i];
	return NULL;
}

// The stand-in of a placement, or NULL.
static const IvPlacement *stand_in(const Areas *areas, const Area *area, const IvPlacement *p, uint8_t **mark) {
	const Area *home = p->low_detail >= 0 ? main_area(areas, area->name) : NULL;
	if (!home || p->low_detail >= (int32_t)home->placements.count) return NULL;
	*mark = &home->stands_in[p->low_detail];
	return &home->placements.items[p->low_detail];
}

static Areas read_areas(const glob_t *files) {
	Areas areas = {calloc(files->gl_pathc, sizeof(Area)), 0};
	for (size_t i = 0; i < files->gl_pathc; i++) {
		size_t size;
		Area *area = &areas.items[areas.count];
		uint8_t *file = iv_file_read(files->gl_pathv[i], &size);
		if (file && iv_placements_read(&area->placements, file, size)) {
			area->name = strrchr(files->gl_pathv[i], '/') + 1, area->stands_in = calloc(area->placements.count + 1, 1), areas.count++;
		} else {
			printf("unread %s\n", files->gl_pathv[i]);
		}
		free(file);
	}
	return areas;
}

static void mark_stand_ins(Areas *areas, Counts *c) {
	for (size_t i = 0; i < areas->count; i++)
		for (uint32_t k = 0; k < areas->items[i].placements.count; k++) {
			const IvPlacement *p = &areas->items[i].placements.items[k];
			uint8_t *mark;
			if (stand_in(areas, &areas->items[i], p, &mark)) *mark = 1, c->stand_ins++;
			else c->bad_stand_ins += p->low_detail >= 0;
		}
}

int main(int argc, char **argv) {
	if (argc != 4) return fprintf(stderr, "usage: iv_city UNPACKED GAME_FOLDER OUT.tsv\n"), 2;
	static Names models, textures;
	IvDefinitions definitions = {0};
	Corners corners = {calloc(GRID, 1)};
	Counts c = {0};
	char path[PATH];
	long hits[2] = {0}, tried = 0;
	FILE *out = fopen(argv[3], "w");
	if (!out) return perror(argv[3]), 1;
	snprintf(path, sizeof path, "%s/wdr", argv[1]), add_names(&models, path, ".wdr");
	snprintf(path, sizeof path, "%s/wft", argv[1]), add_names(&models, path, ".wft");
	snprintf(path, sizeof path, "%s/wtd", argv[1]), add_names(&textures, path, ".wtd");
	read_definitions(&definitions, argv[2]);
	glob_t files = {0};
	snprintf(path, sizeof path, "%s/wbn/*.wbn", argv[1]), glob(path, 0, NULL, &files);
	for (size_t i = 0; i < files.gl_pathc; i++) mark_corners(&corners, files.gl_pathv[i]);
	globfree(&files), files = (glob_t){0};
	snprintf(path, sizeof path, "%s/pc/data/maps/vc_*/*.[wW][pP][lL]", argv[2]), glob(path, 0, NULL, &files);
	snprintf(path, sizeof path, "%s/wpl/*.wpl", argv[1]), glob(path, GLOB_APPEND, NULL, &files);
	fprintf(out, "file\tindex\tmodel\ttextures\tkind\tx\ty\tz\tqx\tqy\tqz\tqw\tdraw_distance\tfar_distance\thours\tflags\n");
	Areas areas = read_areas(&files);
	mark_stand_ins(&areas, &c);
	for (size_t i = 0; i < areas.count; i++) {
		const char *base = areas.items[i].name;
		for (uint32_t k = 0; k < areas.items[i].placements.count; k++) {
			if (areas.items[i].stands_in[k]) continue;
			const IvPlacement *p = &areas.items[i].placements.items[k];
			const IvDefinition *d = iv_definition_find(&definitions, p->model);
			c.placed++;
			if (!d) { printf("undefined %08x in %s\n", p->model, base); c.undefined++; continue; }
			c.interiors += d->kind == 'm';
			int found = has(&models, d->model);
			if (d->kind != 'm' && !found) { printf("no model %s in %s\n", d->model, base); c.no_model++; }
			if (d->kind != 'm' && !has(&textures, d->textures)) { printf("no textures %s for %s\n", d->textures, d->model); c.no_textures++; }
			snprintf(path, sizeof path, "%s/wdr/%s.wdr", argv[1], d->model);
			if (found && fabsf(p->rotation[2]) > TURNED && fabsf(p->rotation[3]) > TURNED) compare_rotations(&corners, p, path, hits, &tried);
			if (d->kind == 'm') write_interior(out, &definitions, p, d->model, &models, &c);
			uint8_t *mark;
			const IvPlacement *far = stand_in(&areas, &areas.items[i], p, &mark);
			const IvDefinition *far_definition = far ? iv_definition_find(&definitions, far->model) : NULL;
			write_item(out, base, k, d, p->position, p->rotation, far_definition ? far_definition->draw_distance : d->draw_distance, p->flags);
		}
	}
	fclose(out);
	printf("%u definitions\n%ld placements: undefined %ld, without a model %ld, without a texture file %ld, interiors %ld with %ld things\n", definitions.count, c.placed, c.undefined, c.no_model, c.no_textures, c.interiors, c.parts);
	printf("%ld low-detail stand-ins left out, %ld links to one that is not there\n", c.stand_ins, c.bad_stand_ins);
	printf("turned models, vertices on the collision's corners: rotation as stored %ld, the other way round %ld, of %ld\n", hits[0], hits[1], tried);
	return 0;
}
