// Turns every model that the city places into one of GTA VI.
// A door with a hinge is put in place of the leaf of UNPACKED/template/door.zft, whose first part has the bytes in door.size.
// A line of CITY.tsv with the kind p is only a part of a model, the one on the bone that its index names; it becomes NAME_BONE. The kinds l, u and h
// (iv_pieces.h) are only pieces of what is on that bone; they become NAME_BONE and the letter.
// usage: convert_models UNPACKED CITY.tsv STATES.tsv MATERIALS.dat OUT      writes OUT/models/NAME.zdr, OUT/models.tsv and OUT/textures.tsv
#include "city_list.h"
#include "iv_file.h"
#include "iv_floating.h"
#include "iv_model.h"
#include "iv_pieces.h"
#include "iv_texture.h"
#include "iv_collision.h"
#include "materials.h"
#include "states.h"
#include "vi_collision.h"
#include "vi_door.h"
#include "vi_model.h"
#include "vi_names.h"
#include "vi_skeleton.h"
#include <dirent.h>
#include <glob.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/stat.h>

static const float HOLES = 0.05f;                // a solid material whose texture is see-through in more than this part is cut out: grass, fences
enum { PATH = 1024, MOST_MESHES = 127, PART = 'p', SOLID_PART = 's', FLOATING = 'f' };      // the last is solid as it looks

typedef struct { char dictionary[IV_WORD], name[IV_WORD]; uint8_t used, is_colour, used_as_glow, has_holes; } Known;
typedef struct { Known *items; uint32_t count; } KnownList;
typedef struct { long made, no_file, unread, refused, borrowed, missing, triangles; } Counts;

static int by_name(const void *a, const void *b) {
	const Known *p = a, *q = b;
	int order = strcmp(p->name, q->name);
	return order ? order : strcmp(p->dictionary, q->dictionary);
}

// The textures of one dictionary, `file` in the folder. Returns how many; the list is to be freed.
static uint32_t read_known(Known **out, const char *folder, const char *file_name) {
	char path[PATH];
	const char *problem;
	size_t size;
	IvTextures textures;
	*out = NULL;
	snprintf(path, sizeof path, "%s/%s", folder, file_name);
	uint8_t *file = iv_file_read(path, &size);
	int read = file && iv_textures_read(&textures, file, size, &problem);
	free(file);
	if (!read) return 0;
	uint32_t count = textures.count;
	*out = calloc(count + 1, sizeof **out);
	for (uint32_t t = 0; t < count; t++) {
		Known *k = &(*out)[t];
		for (size_t c = 0; c + 1 < sizeof k->dictionary && file_name[c] && file_name[c] != '.'; c++) k->dictionary[c] = file_name[c] | (file_name[c] >= 'A' && file_name[c] <= 'Z' ? 0x20 : 0);
		strcpy(k->name, textures.textures[t].name);
		k->has_holes = iv_transparent_part(&textures.textures[t]) > HOLES;
	}
	iv_textures_free(&textures);
	return count;
}

static int is_not_hidden(const struct dirent *entry) { return entry->d_name[0] != '.'; }

static void list_textures(KnownList *known, const char *unpacked) {
	char folder[PATH];
	struct dirent **entries;
	snprintf(folder, sizeof folder, "%s/wtd", unpacked);
	int files = scandir(folder, &entries, is_not_hidden, alphasort);
	if (files < 0) return;
	#pragma omp parallel for schedule(dynamic)
	for (int i = 0; i < files; i++) {
		Known *found;
		uint32_t count = read_known(&found, folder, entries[i]->d_name);
		#pragma omp critical
		{
			known->items = realloc(known->items, (known->count + count + 1) * sizeof *known->items);
			if (count) memcpy(known->items + known->count, found, count * sizeof *found);
			known->count += count;
		}
		free(found), free(entries[i]);
	}
	free(entries);
	qsort(known->items, known->count, sizeof *known->items, by_name);
}

// The key of the texture that a model means: the one in its own dictionary, or else the first of that name.
typedef enum { AS_DATA, AS_COLOUR, AS_GLOW } Use;

// The name of a texture's other form, with its shape in its brightness.
static uint64_t glow_key(const Known *texture) {
	char name[IV_WORD + 8];
	snprintf(name, sizeof name, "%s+glow", texture->name);
	return vi_texture_key(texture->dictionary, name);
}

static Known *find_known(KnownList *known, const char *dictionary, const char *name) {
	if (!name[0]) return NULL;
	Known key = {0};
	strcpy(key.name, name);
	uint32_t low = 0, high = known->count;
	while (low < high) {
		uint32_t middle = (low + high) / 2;
		if (by_name(&known->items[middle], &key) < 0) low = middle + 1; else high = middle;
	}
	Known *found = NULL;
	for (uint32_t i = low; i < known->count && !strcmp(known->items[i].name, name); i++) {
		if (!found) found = &known->items[i];
		if (!strcmp(known->items[i].dictionary, dictionary)) { found = &known->items[i]; break; }
	}
	return found;
}

// Several models may mark one at once.
static void mark_used(Known *texture, Use use) {
	uint8_t *marks[] = {use == AS_GLOW ? &texture->used_as_glow : &texture->used, use == AS_COLOUR ? &texture->is_colour : NULL};
	for (int i = 0; i < 2; i++) {
		if (!marks[i]) continue;
		#pragma omp atomic write
		*marks[i] = 1;
	}
}

static uint64_t find_texture(KnownList *known, const char *dictionary, const char *name, Use use, Counts *c) {
	Known *found = find_known(known, dictionary, name);
	if (!name[0]) return 0;
	if (!found) { c->missing++; return 0; }
	c->borrowed += strcmp(found->dictionary, dictionary) != 0;
	mark_used(found, use);
	if (use == AS_GLOW) return glow_key(found);
	return vi_texture_key(found->dictionary, found->name);
}

static int is_window(const IvShader *shader) { return strstr(shader->diffuse, "window") != NULL; }

// GTA VI's strength for a material that gives light in GTA IV. A lit window is dimmer than a sign or a bulb.
static float glow_of(const IvShader *shader) {
	static const char *const GLOWING[] = {"gta_emissive", "gta_emissivenight", "gta_glass_emissivenight"};
	static const float WINDOW = 6, SIGN = 20;
	for (size_t i = 0; i < sizeof GLOWING / sizeof *GLOWING; i++)
		if (!strcmp(shader->file, GLOWING[i])) return is_window(shader) ? WINDOW : SIGN;
	return 0;
}

// Neon at night is a sheet of light in front of a wall, but for the lit windows.
static int is_wash(const IvShader *shader, int is_timed) { return is_timed && glow_of(shader) > 0 && !is_window(shader); }

// GTA IV drops the see-through texels of solid materials too.
static ViPass pass_of(const IvShader *shader, const Known *diffuse) {
	static const ViPass BY_BUCKET[6] = {VI_SOLID, VI_SEE_THROUGH, VI_DECAL, VI_CUT_OUT, VI_CUT_OUT, VI_SOLID};    // 4 and 5 are lit signs
	ViPass pass = shader->bucket < 6 ? BY_BUCKET[shader->bucket] : VI_SOLID;
	return pass == VI_SOLID && shader->bucket == 0 && diffuse && diffuse->has_holes ? VI_CUT_OUT : pass;
}

// The shine is left at the game's plain one: its textures hold other things there than GTA IV's.
// is_timed: whether it shows at some hours only; donor: for a door, or NULL.
static const char *convert(ViFile *out, const IvModel *model, const char *name, const char *dictionary, int is_timed, const ViFile *donor, KnownList *known, Counts *c) {
	// Not a tint: the game mixes its material by these. Red full and the others 0 is one of its two most used values; green is nearly always 0.
	static const uint8_t PLAIN[4] = {255, 0, 0, 255}, WHITE[4] = {255, 255, 255, 255};
	static const float WASH = 3;
	ViMesh meshes[MOST_MESHES];
	ViMaterial *materials = calloc(model->shader_count + 1, sizeof *materials);
	uint32_t count = 0;
	int nearest = IV_DETAIL_LEVELS;
	for (uint32_t m = 0; m < model->mesh_count; m++)
		if (model->meshes[m].detail_level < nearest) nearest = model->meshes[m].detail_level;
	for (uint32_t s = 0; s < model->shader_count; s++) {
		const IvShader *from = &model->shaders[s];
		if (is_wash(from, is_timed)) {
			materials[s] = (ViMaterial){.diffuse = find_texture(known, dictionary, from->diffuse, AS_GLOW, c), .pass = VI_SEE_THROUGH, .glow = WASH};
			continue;
		}
		materials[s] = (ViMaterial){.diffuse = find_texture(known, dictionary, from->diffuse, AS_COLOUR, c), .bump = find_texture(known, dictionary, from->bump, AS_DATA, c), .pass = pass_of(from, find_known(known, dictionary, from->diffuse)), .glow = glow_of(from)};
	}
	const char *problem = NULL;
	for (uint32_t m = 0; !problem && m < model->mesh_count; m++) {
		const IvMesh *from = &model->meshes[m];
		if (from->detail_level != nearest || !from->index_count) continue;
		if (count == MOST_MESHES) { problem = "too many meshes"; break; }
		ViVertex *vertices = calloc(from->vertex_count, sizeof *vertices);
		uint32_t *indices = malloc(4 * (size_t)from->index_count);
		for (uint32_t v = 0; v < from->vertex_count; v++) {
			memcpy(vertices[v].position, from->vertices[v].position, 12), memcpy(vertices[v].normal, from->vertices[v].normal, 12);
			memcpy(vertices[v].uv, from->vertices[v].uv, 8), memcpy(vertices[v].colour, PLAIN, 4);
			memcpy(vertices[v].tint, from->has_colours ? from->vertices[v].colour : WHITE, 3), vertices[v].tint[3] = 255;
		}
		for (uint32_t i = 0; i < from->index_count; i++) indices[i] = from->indices[i];
		c->triangles += from->index_count / 3;
		meshes[count++] = (ViMesh){vertices, indices, from->vertex_count, from->index_count, from->shader, donor ? VI_LEAF_BONE : 0, materials[from->shader].glow > 0};
	}
	if (!problem) problem = donor ? vi_door_write(out, donor, meshes, count, materials, model->shader_count) : vi_model_write(out, name, meshes, count, materials, model->shader_count);
	for (uint32_t m = 0; m < count; m++) free((void *)meshes[m].vertices), free((void *)meshes[m].indices);
	free(materials);
	return problem;
}

// The collision that comes and goes with a model: by the city's states.
typedef struct { ViTriangle *triangles; uint32_t count; } Carried;

static Carried copy_solid(const IvSolid *solid, const uint32_t materials[MOST_MATERIALS]) {
	Carried c = {calloc(solid->face_count + 1, sizeof *c.triangles), solid->face_count};
	for (uint32_t f = 0; f < solid->face_count; f++) {
		for (int k = 0; k < 3; k++) memcpy(c.triangles[f].corner[k], solid->corners[solid->faces[f].corner[k]], 12);
		c.triangles[f].material = materials[solid->faces[f].material & 0xFF];
	}
	return c;
}

// Finds the solid of each state in the collision files, and which file has it: the first counts.
static void find_in_file(Carried *carried, size_t *found_in, const States *states, const char *path, size_t number, const uint32_t materials[MOST_MATERIALS]) {
	size_t size;
	const char *problem;
	IvCollision collision;
	uint8_t *file = iv_file_read(path, &size);
	int is_read = file && iv_collision_read(&collision, file, size, &problem);
	free(file);
	if (!is_read) return;
	for (uint32_t s = 0; s < collision.count; s++)
		for (int k = 0; k < states->count; k++) {
			if (collision.solids[s].model != iv_hash(states->items[k].collision)) continue;
			#pragma omp critical
			if (number < found_in[k]) free(carried[k].triangles), carried[k] = copy_solid(&collision.solids[s], materials), found_in[k] = number;
		}
	iv_collision_free(&collision);
}

// One for each state; to be freed, as its triangles.
static Carried *find_carried(const States *states, const char *unpacked, const uint32_t materials[MOST_MATERIALS]) {
	glob_t files = {0};
	char pattern[PATH];
	Carried *carried = calloc(states->count + 1, sizeof *carried);
	size_t *found_in = malloc((states->count + 1) * sizeof *found_in);
	for (int k = 0; k < states->count; k++) found_in[k] = SIZE_MAX;
	snprintf(pattern, sizeof pattern, "%s/wbd/*.wbd", unpacked), glob(pattern, 0, NULL, &files);
	#pragma omp parallel for schedule(dynamic)
	for (size_t i = 0; i < files.gl_pathc; i++) find_in_file(carried, found_in, states, files.gl_pathv[i], i, materials);
	free(found_in), globfree(&files);
	return carried;
}

typedef struct { float turn, bottom; } Hinge;        // how a door was turned about its hinge, in radians, and where its lower edge was

// GTA IV hangs a door at 0, 0 of its model, to any side and at any height. Turns the model so that the leaf goes along x, up from z 0.
static Hinge hang_door(IvModel *model) {
	float x = 0, y = 0, bottom = model->low[2];
	for (uint32_t m = 0; m < model->mesh_count; m++)
		for (uint32_t v = 0; v < model->meshes[m].vertex_count; v++) x += model->meshes[m].vertices[v].position[0], y += model->meshes[m].vertices[v].position[1];
	float turn = atan2f(y, x), cosine = cosf(turn), sine = sinf(turn);
	int first = 1;
	for (uint32_t m = 0; m < model->mesh_count; m++)
		for (uint32_t v = 0; v < model->meshes[m].vertex_count; v++, first = 0) {
			float *p = model->meshes[m].vertices[v].position, *n = model->meshes[m].vertices[v].normal, px = p[0], nx = n[0];
			p[0] = px * cosine + p[1] * sine, p[1] = p[1] * cosine - px * sine, p[2] -= bottom;
			n[0] = nx * cosine + n[1] * sine, n[1] = n[1] * cosine - nx * sine;
			for (int a = 0; a < 3; a++) {
				if (first || p[a] < model->low[a]) model->low[a] = p[a];
				if (first || p[a] > model->high[a]) model->high[a] = p[a];
			}
		}
	return (Hinge){turn, bottom};
}

// Makes a model as solid as it looks: its nearest triangles are its collision. Returns how many it has.
static uint32_t add_own_collision(ViFile *out, const IvModel *model) {
	uint32_t count = 0, room = 0, metal = vi_material_number("METAL_SOLID_GENERIC");
	for (uint32_t m = 0; m < model->mesh_count; m++) room += model->meshes[m].index_count / 3;
	ViTriangle *t = calloc(room + 1, sizeof *t);
	for (uint32_t m = 0; t && m < model->mesh_count; m++) {
		const IvMesh *mesh = &model->meshes[m];
		if (mesh->detail_level != 0) continue;
		for (uint32_t i = 0; i + 2 < mesh->index_count; i += 3, count++) {
			for (int c = 0; c < 3; c++) memcpy(t[count].corner[c], mesh->vertices[mesh->indices[i + c]].position, sizeof t->corner[c]);
			t[count].material = metal;
		}
	}
	uint32_t written = t ? vi_model_add_collision(out, t, count) : 0;
	free(t);
	return written;
}

static int read_donor(ViFile *donor, const char *unpacked) {
	char path[PATH];
	snprintf(path, sizeof path, "%s/template/door.size", unpacked);
	FILE *f = fopen(path, "r");
	int read = f && fscanf(f, "%zu", &donor->system_size) == 1;
	if (f) fclose(f);
	snprintf(path, sizeof path, "%s/template/door.zft", unpacked);
	donor->data = read ? iv_file_read(path, &donor->size) : NULL;
	return donor->data && donor->system_size < donor->size;
}

static int is_part(const CityItem *item) { return item->kind == PART || item->kind == SOLID_PART || item->kind == IV_LOWER || item->kind == IV_UPPER || item->kind == IV_HUNG || item->kind == FLOATING; }

static int by_model(const void *a, const void *b) {
	const CityItem *p = a, *q = b;
	int order = strcmp(p->model, q->model);
	if (order || !is_part(p) || !is_part(q)) return order;
	return p->index != q->index ? (int)p->index - (int)q->index : p->kind - q->kind;
}

// Leaves only what is on one bone, and gives the model the box of that. Returns 0 when nothing is.
static int keep_bone(IvModel *model, uint32_t bone) {
	int kept = 0;
	for (uint32_t m = 0; m < model->mesh_count; m++) {
		IvMesh *mesh = &model->meshes[m];
		if (mesh->bone != bone) { mesh->index_count = 0; continue; }
		for (uint32_t v = 0; v < mesh->vertex_count; v++, kept = 1)
			for (int a = 0; a < 3; a++) {
				float p = mesh->vertices[v].position[a];
				if (!kept || p < model->low[a]) model->low[a] = p;
				if (!kept || p > model->high[a]) model->high[a] = p;
			}
	}
	return kept;
}

static void name_part(char *out, size_t size, const CityItem *item) {
	if (!is_part(item)) snprintf(out, size, "%s", item->model);
	else if (item->kind == PART) snprintf(out, size, "%s_%u", item->model, item->index);
	else snprintf(out, size, "%s_%u%c", item->model, item->index, item->kind);
}

typedef struct { const char *unpacked, *folder; const States *states; const Carried *carried; const ViFile *donor; KnownList *known; } Job;
// Of one model: what to say, its line in models.tsv, and whether its file could not be written.
typedef struct { char message[512], line[512]; Counts counts; int failed; } Result;

static void add_counts(Counts *sum, const Counts *c) {
	sum->made += c->made, sum->no_file += c->no_file, sum->unread += c->unread, sum->refused += c->refused;
	sum->borrowed += c->borrowed, sum->missing += c->missing, sum->triangles += c->triangles;
}

static uint8_t *read_model_file(const char *unpacked, const char *model, size_t *size) {
	static const char *const KINDS[] = {"wdr", "wft"};
	uint8_t *file = NULL;
	for (int i = 0; !file && i < 2; i++) {
		char path[PATH];
		snprintf(path, sizeof path, "%s/%s/%s.%s", unpacked, KINDS[i], model, KINDS[i]);
		file = iv_file_read(path, size);
	}
	return file;
}

static int keep_part(IvModel *model, const CityItem *item) {
	if (!is_part(item)) return 1;
	if (item->kind == FLOATING) return iv_make_floating(model), model->mesh_count > 0;
	return item->kind == PART || item->kind == SOLID_PART ? keep_bone(model, item->index) : iv_keep_pieces(model, item->kind, item->index);
}

static int write_model(const ViFile *model, const char *path) {
	FILE *f = fopen(path, "wb");
	if (!f) return 0;
	int is_written = fwrite(model->data, 1, model->size, f) == model->size;
	return !fclose(f) && is_written;
}

// The triangles are copied: writing puts them in another order.
static uint32_t add_carried(ViFile *model, const Carried *carried) {
	if (!carried->count) return 0;
	ViTriangle *t = malloc(carried->count * sizeof *t);
	memcpy(t, carried->triangles, carried->count * sizeof *t);
	uint32_t written = vi_model_add_collision(model, t, carried->count);
	free(t);
	return written;
}

static Result convert_item(const Job *job, const CityItem *item) {
	Result r = {0};
	size_t size;
	const char *problem = "";
	uint8_t *file = read_model_file(job->unpacked, item->model, &size);
	if (!file) return r.counts.no_file++, snprintf(r.message, sizeof r.message, "no file for %s\n", item->model), r;
	IvModel *model = iv_model_read(file, size, &problem);
	free(file);
	if (!model) return r.counts.unread++, snprintf(r.message, sizeof r.message, "unread %s: %s\n", item->model, problem), r;
	if (!keep_part(model, item)) return iv_model_free(model), snprintf(r.message, sizeof r.message, "nothing on bone %u of %s\n", item->index, item->model), r;
	ViFile out;
	char name[3 * IV_WORD], source[2 * IV_WORD], path[PATH];
	name_part(source, sizeof source, item), snprintf(name, sizeof name, VI_PREFIX "%s", source);
	int is_door = item->kind == 'd';
	Hinge hinge = is_door ? hang_door(model) : (Hinge){0};
	problem = convert(&out, model, name, item->textures, item->hours != 0, is_door ? job->donor : NULL, job->known, &r.counts);
	if (problem) return iv_model_free(model), r.counts.refused++, snprintf(r.message, sizeof r.message, "refused %s: %s\n", item->model, problem), r;
	if (is_part(item)) vi_model_add_skeleton(&out, name);
	if (item->kind == SOLID_PART) snprintf(r.message, sizeof r.message, "%s carries %u triangles of its own as collision\n", source, add_own_collision(&out, model));
	const StateModel *state = states_find(job->states, item->model);
	if (state) snprintf(r.message, sizeof r.message, "%s of %s carries %u triangles of collision\n", item->model, state->state, add_carried(&out, &job->carried[state - job->states->items]));
	snprintf(path, sizeof path, "%s/models/%s.%s", job->folder, name, is_door ? "zft" : "zdr");
	r.failed = !write_model(&out, path);
	snprintf(r.line, sizeof r.line, "%s\t%s\t%zu\t%zu\t%g\t%.4f\t%.4f\t%.4f\t%.4f\t%.4f\t%.4f\t%c\t%.6f\t%.4f\t%u\n", name, source, out.size, out.system_size, item->draw_distance, model->low[0], model->low[1], model->low[2],
		model->high[0], model->high[1], model->high[2], is_door ? 'd' : 'o', hinge.turn, hinge.bottom, item->hours);
	r.counts.made++;
	free(out.data), iv_model_free(model);
	return r;
}

int main(int argc, char **argv) {
	if (argc != 6) return fprintf(stderr, "usage: convert_models UNPACKED CITY.tsv STATES.tsv MATERIALS.dat OUT\n"), 2;
	const char *folder = argv[5];
	uint32_t materials[MOST_MATERIALS];
	States states;
	if (!states_read(&states, argv[3]) || !materials_read(materials, argv[4])) return fprintf(stderr, "cannot read %s or %s\n", argv[3], argv[4]), 1;
	City city;
	KnownList known = {0};
	Counts c = {0};
	char path[PATH];
	if (!city_read(&city, argv[2])) return fprintf(stderr, "cannot read %s\n", argv[2]), 1;
	ViFile donor = {0};
	if (!read_donor(&donor, argv[1])) return fprintf(stderr, "no door in %s/template\n", argv[1]), 1;
	list_textures(&known, argv[1]);
	mkdir(folder, 0777), snprintf(path, sizeof path, "%s/models", folder), mkdir(path, 0777);
	snprintf(path, sizeof path, "%s/models.tsv", folder);
	FILE *list = fopen(path, "w");
	if (!list) return perror(path), 1;
	qsort(city.items, city.count, sizeof *city.items, by_model);
	Carried *carried = find_carried(&states, argv[1], materials);
	Job job = {argv[1], folder, &states, carried, &donor, &known};
	Result *results = calloc(city.count, sizeof *results);
	#pragma omp parallel for schedule(dynamic)
	for (uint32_t i = 0; i < city.count; i++) {
		const CityItem *item = &city.items[i];
		if (item->kind == 'm' || (i && !by_model(item, item - 1))) continue;
		results[i] = convert_item(&job, item);
	}
	int failed = 0;
	for (uint32_t i = 0; i < city.count; i++) {
		fputs(results[i].message, stdout), fputs(results[i].line, list);
		add_counts(&c, &results[i].counts), failed |= results[i].failed;
	}
	for (int k = 0; k < states.count; k++) free(carried[k].triangles);
	free(results), free(carried);
	if (failed) return fprintf(stderr, "a model could not be written to %s\n", folder), 1;
	fclose(list);
	snprintf(path, sizeof path, "%s/textures.tsv", folder);
	list = fopen(path, "w");
	uint32_t used = 0;
	for (uint32_t i = 0; list && i < known.count; i++) {
		const Known *k = &known.items[i];
		if (k->used) fprintf(list, "%016lx\t%s\t%s\t%c\n", vi_texture_key(k->dictionary, k->name), k->dictionary, k->name, k->is_colour ? 'c' : 'n'), used++;
		if (k->used_as_glow) fprintf(list, "%016lx\t%s\t%s\tg\n", glow_key(k), k->dictionary, k->name), used++;
	}
	if (list) fclose(list);
	printf("%ld models made, %ld triangles; %ld have no file, %ld unread, %ld refused\n", c.made, c.triangles, c.no_file, c.unread, c.refused);
	printf("%u textures used; %ld uses from another dictionary, %ld uses of one that is nowhere\n", used, c.borrowed, c.missing);
	free(city.items), free(known.items);
	return c.unread || c.refused;
}
