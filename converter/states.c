#include "states.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int states_read(States *out, const char *path) {
	StateModel item;
	FILE *f = fopen(path, "r");
	memset(out, 0, sizeof *out);
	if (!f) return 0;
	while (fscanf(f, "%63s %63s %63s", item.state, item.model, item.collision) == 3) {
		out->items = realloc(out->items, (out->count + 1) * sizeof item);
		out->items[out->count++] = item;
	}
	fclose(f);
	return out->count > 0;
}

const StateModel *states_find(const States *states, const char *model) {
	for (int i = 0; i < states->count; i++) if (!strcmp(states->items[i].model, model)) return &states->items[i];
	return NULL;
}
