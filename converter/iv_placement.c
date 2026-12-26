#include "iv_placement.h"
#include <ctype.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>

enum { WPL_VERSION = 3, WPL_HEADER = 0x44, INSTANCE = 0x30, LONGEST_LINE = 1024, MOST_FIELDS = 32 };
enum { SWINGING_DOOR = 6 };          // a definition's use, after its flags; 5 is a garage door
enum { ROTATION = 0x0C, MODEL = 0x1C, FLAGS = 0x20, LOW_DETAIL = 0x24 };

uint32_t iv_hash(const char *name) {
	uint32_t hash = 0;
	for (; *name; name++) {
		hash += (uint8_t)*name;
		hash += hash << 10;
		hash ^= hash >> 6;
	}
	hash += hash << 3;
	hash ^= hash >> 11;
	return hash + (hash << 15);
}

static int split(char *line, char *fields[MOST_FIELDS]) {
	int count = 0;
	for (char *field = strtok(line, ","); field && count < MOST_FIELDS; field = strtok(NULL, ",")) {
		while (isspace((unsigned char)*field)) field++;
		for (char *end = field + strlen(field); end > field && isspace((unsigned char)end[-1]);) *--end = 0;
		fields[count++] = field;
	}
	return count;
}

static void copy_lower(char out[IV_WORD], const char *from) {
	int i = 0;
	for (; from[i] && i < IV_WORD - 1; i++) out[i] = tolower((unsigned char)from[i]);
	out[i] = 0;
}

// Fields by section. objs: model, textures, distance, flags; tobj, its hours last; anim and tanm have the animation third;
// mlo: only the line that starts an interior, which has no texture file.
static void add_definition(IvDefinitions *out, char kind, char *line) {
	char *field[MOST_FIELDS];
	int count = split(line, field), distance = kind == 'a' || kind == 'n' ? 3 : 2;
	if (count < (kind == 'm' ? 2 : 6)) return;
	if (!(out->count & (out->count - 1))) out->items = realloc(out->items, (out->count ? 2 * out->count : 1) * sizeof *out->items);
	IvDefinition *d = memset(&out->items[out->count++], 0, sizeof *d);
	copy_lower(d->model, field[0]);
	d->hash = iv_hash(d->model), d->kind = kind;
	if (kind == 'm') return;
	copy_lower(d->textures, field[1]);
	d->draw_distance = strtof(field[distance], NULL), d->flags = strtoul(field[distance + 1], NULL, 10);
	if (kind == 'o' && strtoul(field[distance + 2], NULL, 10) == SWINGING_DOOR) d->kind = 'd';
	if (kind == 't' || kind == 'n') d->hours = strtoul(field[count - 1], NULL, 10) & 0xFFFFFF;
}

// A line of an interior: model, position, rotation, whether it only stands in for the interior while that is not loaded, flags.
static void add_part(IvDefinitions *out, uint32_t interior, char *line) {
	enum { POSITION_FIELD = 1, ROTATION_FIELD = 4, STAND_IN = 8, PART_FIELDS = 9 };
	char *field[MOST_FIELDS];
	if (split(line, field) < PART_FIELDS || atoi(field[STAND_IN])) return;
	if (!(out->part_count & (out->part_count - 1))) out->parts = realloc(out->parts, (out->part_count ? 2 * out->part_count : 1) * sizeof *out->parts);
	IvPart *part = &out->parts[out->part_count++];
	part->interior = interior;
	copy_lower(part->model, field[0]);
	for (int a = 0; a < 3; a++) part->position[a] = strtof(field[POSITION_FIELD + a], NULL);
	for (int a = 0; a < 4; a++) part->rotation[a] = strtof(field[ROTATION_FIELD + a], NULL);
}

static char section_of(const char *line) {
	static const struct { const char *name; char kind; } SECTIONS[] = {{"objs", 'o'}, {"tobj", 't'}, {"anim", 'a'}, {"tanm", 'n'}, {"mlo", 'm'}};
	for (size_t i = 0; i < sizeof SECTIONS / sizeof *SECTIONS; i++)
		if (!strcasecmp(line, SECTIONS[i].name)) return SECTIONS[i].kind;
	return 0;
}

void iv_definitions_read(IvDefinitions *out, const char *text) {
	char section = 0, line[LONGEST_LINE];
	enum { NOT_INSIDE, PARTS, ROOMS } inside = NOT_INSIDE;             // of one interior, whose lines are not definitions
	while (*text) {
		size_t length = strcspn(text, "\r\n"), kept = length < sizeof line ? length : sizeof line - 1;
		memcpy(line, text, kept), line[kept] = 0;
		text += length + strspn(text + length, "\r\n");
		if (line[0] == '#') continue;
		if (!strncasecmp(line, "end", 3)) { section = 0, inside = NOT_INSIDE; continue; }
		if (!strncasecmp(line, "mloend", 6)) { inside = NOT_INSIDE; continue; }
		if (!strncasecmp(line, "mloroom", 7)) { inside = ROOMS; continue; }
		if (section_of(line)) { section = section_of(line); continue; }
		if (!section || inside == ROOMS || !line[strspn(line, " \t")]) continue;
		if (inside == PARTS) { add_part(out, out->items[out->count - 1].hash, line); continue; }
		add_definition(out, section, line);
		inside = section == 'm' ? PARTS : NOT_INSIDE;
	}
}

static int by_hash(const void *a, const void *b) {
	const IvDefinition *p = a, *q = b;
	return p->hash < q->hash ? -1 : p->hash > q->hash;
}

const IvDefinition *iv_definition_find(IvDefinitions *definitions, uint32_t hash) {
	static const IvDefinitions *sorted;
	static uint32_t sorted_count;
	if (sorted != definitions || sorted_count != definitions->count) {
		qsort(definitions->items, definitions->count, sizeof *definitions->items, by_hash);
		sorted = definitions, sorted_count = definitions->count;
	}
	IvDefinition key = {.hash = hash};
	const IvDefinition *found = definitions->count ? bsearch(&key, definitions->items, definitions->count, sizeof key, by_hash) : NULL;
	while (found && found > definitions->items && found[-1].hash == hash) found--;
	return found;
}

int iv_placements_read(IvPlacements *out, const uint8_t *file, size_t size) {
	uint32_t version, count;
	memset(out, 0, sizeof *out);
	if (size < WPL_HEADER) return 0;
	memcpy(&version, file, 4), memcpy(&count, file + 4, 4);
	if (version != WPL_VERSION || count > (size - WPL_HEADER) / INSTANCE) return 0;
	out->items = calloc(count + 1, sizeof *out->items);
	for (uint32_t i = 0; i < count; i++) {
		const uint8_t *from = file + WPL_HEADER + (size_t)i * INSTANCE;
		IvPlacement *p = &out->items[i];
		memcpy(p->position, from, 12), memcpy(p->rotation, from + ROTATION, 16);
		memcpy(&p->model, from + MODEL, 4), memcpy(&p->flags, from + FLAGS, 4), memcpy(&p->low_detail, from + LOW_DETAIL, 4);
		for (int a = 0; a < 3; a++)
			if (!isfinite(p->position[a])) return 0;
	}
	out->count = count;
	return 1;
}
