#include "vi_block.h"
#include <stdlib.h>
#include <string.h>

size_t vi_block_add(ViBlock *block, size_t size) {
	size_t at = (block->size + 15) & ~(size_t)15;
	if (size <= VI_PAGE && at / VI_PAGE != (at + size - (size > 0)) / VI_PAGE) at = (at + VI_PAGE - 1) & ~(size_t)(VI_PAGE - 1);
	size_t end = at + ((size + 15) & ~(size_t)15);
	if (end > block->room) {
		size_t room = end * 2;
		block->data = realloc(block->data, room);
		memset(block->data + block->room, 0, room - block->room);
		block->room = room;
	}
	size_t last = (at + size - (size > 0)) / VI_PAGE * VI_PAGE;
	if (last > at) block->across = last;
	block->size = end;
	return at;
}

void vi_put(ViBlock *block, size_t at, const void *value, size_t size) { memcpy(block->data + at, value, size); }
void vi_put16(ViBlock *block, size_t at, uint16_t value) { vi_put(block, at, &value, 2); }
void vi_put32(ViBlock *block, size_t at, uint32_t value) { vi_put(block, at, &value, 4); }
void vi_put64(ViBlock *block, size_t at, uint64_t value) { vi_put(block, at, &value, 8); }
void vi_put_float(ViBlock *block, size_t at, float value) { vi_put(block, at, &value, 4); }
void vi_point(ViBlock *block, size_t at, size_t to) { vi_put64(block, at, VI_SYSTEM + to); }

uint8_t vi_block_close(ViBlock *block) {
	size_t rest = block->size % VI_PAGE;
	if (rest && block->across == block->size - rest) vi_block_add(block, VI_PAGE - rest), rest = 0;
	return rest && block->size > VI_PAGE ? 2 : 1;
}
