// Turns the city's collision into tiles for GTA VI: the map's own, and that of every placed model, where it stands. A model that comes
// apart has its collision in a form that is not read yet: each of its parts gets its box.
// What belongs to a state of the city or is a door is left out: its model carries it.
// Writes the height of the ground too, which the game takes its water's depth from.
// usage: convert_collision UNPACKED CITY.tsv STATES.tsv MATERIALS.dat WATER.dat OUT X Y Z WEST NORTH
//        writes OUT/collision/NAME.zbn OUT/ground.raw OUT/floors.raw, and OUT/road_floors.txt for the points in OUT/road_points.txt (convert_roads); X Y Z: where GTA IV's 0, 0, 0 goes; WEST NORTH: the corner of ground.raw
#include "city_list.h"
#include "ground.h"
#include "iv_collision.h"
#include "iv_file.h"
#include "iv_model.h"
#include "materials.h"
#include "road_floors.h"
#include "states.h"
#include "vi_collision.h"
#include "vi_names.h"
#include <glob.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/stat.h>

enum { PATH = 1024, ACROSS = 64 };
static const float SIDE = 128, FIRST = -4096;              // metres: of a tile; the least x and y of GTA IV's map that has one

typedef struct { ViTriangle *items; uint32_t count; } Tile;
// A solid is named after its model with one of these at the end; an interior's walls and floor have the interior's name.
static const char *const ENDS[] = {"", "col", "_col"};
enum { END_COUNT = sizeof ENDS / sizeof *ENDS, FILES_AT_ONCE = 64 };
typedef struct { uint32_t hash[END_COUNT]; } SolidNames;

// has, names: by the city's items
typedef struct { Tile tiles[ACROSS][ACROSS]; uint32_t materials[MOST_MATERIALS]; float move[3]; long taken, outside; uint8_t *has; SolidNames *names; Ground ground; } World;

// What a thing has of collision: none yet, some, or some that its model carries.
enum { NONE, SOME, CARRIED };

static void add_triangle(World *world, const ViTriangle *t) {
	float middle[2];
	for (int a = 0; a < 2; a++) middle[a] = (t->corner[0][a] + t->corner[1][a] + t->corner[2][a]) / 3 - world->move[a] - FIRST;
	int x = (int)floorf(middle[0] / SIDE), y = (int)floorf(middle[1] / SIDE);
	if (x < 0 || x >= ACROSS || y < 0 || y >= ACROSS) { world->outside++; return; }
	Tile *tile = &world->tiles[x][y];
	if (!(tile->count & (tile->count - 1))) tile->items = realloc(tile->items, (tile->count ? 2 * (size_t)tile->count : 1) * sizeof *t);
	tile->items[tile->count++] = *t, world->taken++;
	ground_add(&world->ground, t);
}

// A point of a model that stands at p with the rotation q, which is stored the wrong way round.
static void place(const float q[4], const float p[3], const float v[3], float out[3]) {
	float x = -q[0], y = -q[1], z = -q[2], w = q[3];
	float t[3] = {2 * (y * v[2] - z * v[1]), 2 * (z * v[0] - x * v[2]), 2 * (x * v[1] - y * v[0])};
	out[0] = p[0] + v[0] + w * t[0] + y * t[2] - z * t[1];
	out[1] = p[1] + v[1] + w * t[1] + z * t[0] - x * t[2];
	out[2] = p[2] + v[2] + w * t[2] + x * t[1] - y * t[0];
}

static void add_placed(World *world, const float *const corners[3], uint32_t material, const float position[3], const float rotation[4]) {
	ViTriangle t = {.material = material};
	for (int c = 0; c < 3; c++) {
		place(rotation, position, corners[c], t.corner[c]);
		for (int a = 0; a < 3; a++) t.corner[c][a] += world->move[a];
	}
	add_triangle(world, &t);
}

static void add_solid(World *world, const IvSolid *solid, const float position[3], const float rotation[4]) {
	for (uint32_t f = 0; f < solid->face_count; f++) {
		const uint32_t *corner = solid->faces[f].corner;
		const float *corners[3] = {solid->corners[corner[0]], solid->corners[corner[1]], solid->corners[corner[2]]};
		add_placed(world, corners, world->materials[solid->faces[f].material & 0xFF], position, rotation);
	}
}

typedef struct { IvCollision collision; const char *problem; int is_read; } CollisionFile;

static CollisionFile read_collision(const char *path) {
	CollisionFile read = {.problem = "no such file"};
	size_t size;
	uint8_t *file = iv_file_read(path, &size);
	read.is_read = file && iv_collision_read(&read.collision, file, size, &read.problem);
	free(file);
	return read;
}

// Files are read on all cores, and their solids used one after the other: a tile keeps its triangles in that order.
static void each_solid(World *world, const char *pattern, void (*use)(World *, const IvSolid *, const City *), const City *city) {
	glob_t files = {0};
	glob(pattern, 0, NULL, &files);
	for (size_t first = 0; first < files.gl_pathc; first += FILES_AT_ONCE) {
		CollisionFile read[FILES_AT_ONCE];
		size_t count = files.gl_pathc - first < FILES_AT_ONCE ? files.gl_pathc - first : FILES_AT_ONCE;
		#pragma omp parallel for schedule(dynamic)
		for (size_t i = 0; i < count; i++) read[i] = read_collision(files.gl_pathv[first + i]);
		for (size_t i = 0; i < count; i++) {
			if (!read[i].is_read) { printf("unread %s: %s\n", files.gl_pathv[first + i], read[i].problem); continue; }
			for (uint32_t s = 0; s < read[i].collision.count; s++) use(world, &read[i].collision.solids[s], city);
			iv_collision_free(&read[i].collision);
		}
	}
	globfree(&files);
}

static void add_piece(World *world, const IvSolid *solid, const City *city) {
	static const float NOWHERE[3] = {0}, UNTURNED[4] = {0, 0, 0, 1};
	(void)city;
	add_solid(world, solid, NOWHERE, UNTURNED);
}

static SolidNames solid_names(const char *model) {
	SolidNames names;
	for (int i = 0; i < END_COUNT; i++) {
		char name[IV_WORD + 8];
		snprintf(name, sizeof name, "%s%s", model, ENDS[i]);
		names.hash[i] = iv_hash(name);
	}
	return names;
}

static int is_among(const SolidNames *names, uint32_t solid) {
	for (int i = 0; i < END_COUNT; i++) if (names->hash[i] == solid) return 1;
	return 0;
}

static void add_props(World *world, const IvSolid *solid, const City *city) {
	for (uint32_t i = 0; i < city->count; i++)
		if (world->has[i] != CARRIED && is_among(&world->names[i], solid->model)) add_solid(world, solid, city->items[i].position, city->items[i].rotation), world->has[i] = SOME;
}

static void add_box(World *world, const IvMesh *mesh, const CityItem *item) {
	static const uint8_t SIDES[12][3] = {{0, 2, 1}, {1, 2, 3}, {4, 5, 6}, {5, 7, 6}, {0, 1, 4}, {1, 5, 4}, {2, 6, 3}, {3, 6, 7}, {0, 4, 2}, {2, 4, 6}, {1, 3, 5}, {3, 7, 5}};
	float low[3], high[3], corners[8][3];
	IvFace faces[12] = {0};
	for (uint32_t v = 0; v < mesh->vertex_count; v++)
		for (int a = 0; a < 3; a++) {
			float at = mesh->vertices[v].position[a];
			if (!v || at < low[a]) low[a] = at;
			if (!v || at > high[a]) high[a] = at;
		}
	for (int c = 0; c < 8; c++) for (int a = 0; a < 3; a++) corners[c][a] = c >> a & 1 ? high[a] : low[a];
	for (int f = 0; f < 12; f++) for (int c = 0; c < 3; c++) faces[f].corner[c] = SIDES[f][c];
	add_solid(world, &(IvSolid){.corners = corners, .faces = faces, .corner_count = 8, .face_count = 12}, item->position, item->rotation);
}

static long add_jointed(World *world, const char *unpacked, const City *city) {
	long added = 0;
	for (uint32_t i = 0; i < city->count; i++) {
		char path[PATH];
		size_t size;
		const char *problem;
		if (world->has[i]) continue;
		snprintf(path, sizeof path, "%s/wft/%s.wft", unpacked, city->items[i].model);
		uint8_t *file = iv_file_read(path, &size);
		IvModel *model = file ? iv_model_read(file, size, &problem) : NULL;
		free(file);
		if (!model) continue;
		for (uint32_t m = 0; m < model->mesh_count; m++) if (!model->meshes[m].detail_level) add_box(world, &model->meshes[m], &city->items[i]);
		iv_model_free(model), added++;
	}
	return added;
}

// The sea floor has no collision in GTA IV: nobody gets there. Its own triangles are used.
static int is_sea_floor(const char *model) {
	static const char *const STARTS[] = {"cdseabed", "cdseaan", "seabedshit", "beachblend"};
	for (size_t i = 0; i < sizeof STARTS / sizeof *STARTS; i++) if (!strncmp(model, STARTS[i], strlen(STARTS[i]))) return 1;
	return 0;
}

static long add_sea_floor(World *world, const char *unpacked, const City *city) {
	uint32_t sand = vi_material_number("SUBMERGED_SAND");
	long added = 0;
	for (uint32_t i = 0; i < city->count; i++) {
		const CityItem *item = &city->items[i];
		char path[PATH];
		size_t size;
		const char *problem;
		if (world->has[i] || !is_sea_floor(item->model)) continue;
		snprintf(path, sizeof path, "%s/wdr/%s.wdr", unpacked, item->model);
		uint8_t *file = iv_file_read(path, &size);
		IvModel *model = file ? iv_model_read(file, size, &problem) : NULL;
		free(file);
		if (!model) continue;
		for (uint32_t m = 0; m < model->mesh_count; m++) {
			const IvMesh *mesh = &model->meshes[m];
			if (mesh->detail_level) continue;
			for (uint32_t k = 0; k < mesh->index_count; k += 3) {
				const float *corners[3] = {mesh->vertices[mesh->indices[k]].position, mesh->vertices[mesh->indices[k + 1]].position, mesh->vertices[mesh->indices[k + 2]].position};
				add_placed(world, corners, sand, item->position, item->rotation);
			}
		}
		iv_model_free(model), added++;
	}
	return added;
}

// Finds the floors under the points of the roads.
static int find_road_floors(const World *world, const char *folder) {
	char path[PATH];
	RoadPoint *points;
	snprintf(path, sizeof path, "%s/road_points.txt", folder);
	int count = road_points_read(&points, path), found = 0;
	if (count < 0) return 0;
	for (int x = 0; x < ACROSS; x++)
		for (int y = 0; y < ACROSS; y++)
			for (uint32_t i = 0; i < world->tiles[x][y].count; i++) road_points_try(points, count, &world->tiles[x][y].items[i]);
	for (int i = 0; i < count; i++) found += points[i].found;
	printf("%d of %d points of roads have a floor\n", found, count);
	snprintf(path, sizeof path, "%s/road_floors.txt", folder);
	int written = road_points_write(points, count, path);
	free(points);
	return written;
}

static int write_file(const char *path, const ViFile *file) {
	FILE *f = fopen(path, "wb");
	if (!f) return 0;
	int written = fwrite(file->data, 1, file->size, f) == file->size;
	return !fclose(f) && written;
}

typedef struct { long triangles, tiles; uint32_t largest; int failed; } Written;

static Written add_written(Written a, Written b) {
	return (Written){a.triangles + b.triangles, a.tiles + b.tiles, a.largest > b.largest ? a.largest : b.largest, a.failed || b.failed};
}

// Its triangles are freed.
static Written write_tile(Tile *tile, int x, int y, const char *folder) {
	ViFile file;
	char path[PATH];
	uint32_t count = vi_collision_write(&file, tile->items, tile->count);
	free(tile->items);
	if (tile->count > VI_MOST_TRIANGLES) printf("tile %d %d has too much: %u\n", x, y, tile->count);
	if (!count) return (Written){0};
	snprintf(path, sizeof path, "%s/collision/" VI_PREFIX "col_%d_%d.zbn", folder, x, y);
	int is_written = write_file(path, &file);
	if (!is_written) perror(path);
	free(file.data);
	return (Written){count, 1, count, !is_written};
}

int main(int argc, char **argv) {
	if (argc != 12) return fprintf(stderr, "usage: convert_collision UNPACKED CITY.tsv STATES.tsv MATERIALS.dat WATER.dat OUT X Y Z WEST NORTH\n"), 2;
	const char *folder = argv[6];
	States states;
	static World world;
	City city;
	char path[PATH];
	if (!city_read(&city, argv[2])) return fprintf(stderr, "cannot read %s\n", argv[2]), 1;
	if (!states_read(&states, argv[3])) return fprintf(stderr, "cannot read %s\n", argv[3]), 1;
	world.has = calloc(city.count, 1), world.names = calloc(city.count, sizeof *world.names);
	for (uint32_t i = 0; i < city.count; i++) world.names[i] = solid_names(city.items[i].model);
	for (uint32_t i = 0; i < city.count; i++) if (city.items[i].kind == 'd' || states_find(&states, city.items[i].model)) world.has[i] = CARRIED;
	int materials = materials_read(world.materials, argv[4]);
	if (!materials) return fprintf(stderr, "cannot read %s\n", argv[4]), 1;
	for (int a = 0; a < 3; a++) world.move[a] = strtof(argv[7 + a], NULL);
	if (!ground_start(&world.ground, strtof(argv[10], NULL), strtof(argv[11], NULL))) return fprintf(stderr, "no memory for the ground\n"), 1;
	int sea = ground_read_sea(&world.ground, argv[5], world.move);
	if (!sea) return fprintf(stderr, "no sea in %s\n", argv[5]), 1;
	snprintf(path, sizeof path, "%s/wbn/*.wbn", argv[1]), each_solid(&world, path, add_piece, &city);
	long own = world.taken;
	snprintf(path, sizeof path, "%s/wbd/*.wbd", argv[1]), each_solid(&world, path, add_props, &city);
	printf("%ld things got boxes\n", add_jointed(&world, argv[1], &city));
	printf("%ld pieces of sea floor\n", add_sea_floor(&world, argv[1], &city));
	snprintf(path, sizeof path, "%s/ground.raw", folder);
	if (!ground_write(&world.ground, path)) return perror(path), 1;
	snprintf(path, sizeof path, "%s/floors.raw", folder);
	if (!ground_write_floors(&world.ground, path)) return perror(path), 1;
	snprintf(path, sizeof path, "%s/earth.raw", folder);
	if (!ground_write_earth(&world.ground, path)) return perror(path), 1;
	ground_free(&world.ground);
	printf("the ground is written; the sea has %d areas\n", sea);
	if (!find_road_floors(&world, folder)) return fprintf(stderr, "no road_points.txt in %s\n", folder), 1;
	snprintf(path, sizeof path, "%s/collision", folder), mkdir(path, 0777);
	Written all = {0};
	#pragma omp parallel for schedule(dynamic)
	for (int i = 0; i < ACROSS * ACROSS; i++) {
		Written one = write_tile(&world.tiles[i / ACROSS][i % ACROSS], i / ACROSS, i % ACROSS, folder);
		#pragma omp critical
		all = add_written(all, one);
	}
	if (all.failed) return 1;
	printf("%d materials; %ld triangles of the map, %ld of models; %ld outside of all tiles\n", materials, own, world.taken - own, world.outside);
	printf("%ld triangles in %ld tiles, %u in the largest; %ld too thin\n", all.triangles, all.tiles, all.largest, world.taken - all.triangles);
	return 0;
}
