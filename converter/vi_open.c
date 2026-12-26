#include "vi_model.h"
#include <stdlib.h>
#include <string.h>

ViBlock vi_model_open(const ViFile *model) {
	ViBlock system = {malloc(model->system_size), model->system_size, model->system_size, 0};
	memcpy(system.data, model->data, model->system_size);
	return system;
}

void vi_model_close(ViFile *model, ViBlock *system) {
	enum { PAGE_MAP = 0x08, PIECES = 8 };
	size_t graphics = model->size - model->system_size;
	uint64_t page_map;
	uint8_t pieces = vi_block_close(system);
	memcpy(&page_map, system->data + PAGE_MAP, 8);
	system->data[page_map - VI_SYSTEM + PIECES] = pieces;
	uint8_t *data = malloc(system->size + graphics);
	memcpy(data, system->data, system->size), memcpy(data + system->size, model->data + model->system_size, graphics);
	free(system->data), free(model->data);
	*model = (ViFile){data, system->size + graphics, system->size};
}
