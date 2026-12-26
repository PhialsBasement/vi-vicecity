#include "city_list.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { FIELDS = 16, LINE = 1024 };

int city_read(City *out, const char *path) {
	char line[LINE];
	FILE *f = fopen(path, "r");
	memset(out, 0, sizeof *out);
	if (!f || !fgets(line, sizeof line, f)) return 0;
	while (fgets(line, sizeof line, f)) {
		if (!(out->count & (out->count - 1))) out->items = realloc(out->items, (out->count ? 2 * out->count : 1) * sizeof *out->items);
		CityItem *i = memset(&out->items[out->count], 0, sizeof *i);
		// An interior has no texture file, and %[^\t] takes no empty field.
		int got = sscanf(line, "%63[^\t]\t%u\t%63[^\t]", i->file, &i->index, i->model);
		char *rest = line;
		for (int tab = 0; tab < 3 && rest; tab++) rest = strchr(rest, '\t') ? strchr(rest, '\t') + 1 : NULL;
		if (got != 3 || !rest) return fclose(f), 0;
		size_t length = strcspn(rest, "\t");
		if (length >= sizeof i->textures) return fclose(f), 0;
		memcpy(i->textures, rest, length);
		got = sscanf(rest + length, "\t%c\t%f\t%f\t%f\t%f\t%f\t%f\t%f\t%f\t%f\t%u\t%u", &i->kind, &i->position[0], &i->position[1], &i->position[2],
			&i->rotation[0], &i->rotation[1], &i->rotation[2], &i->rotation[3], &i->draw_distance, &i->far_distance, &i->hours, &i->flags);
		if (got != FIELDS - 4) return fclose(f), 0;
		out->count++;
	}
	fclose(f);
	return 1;
}
