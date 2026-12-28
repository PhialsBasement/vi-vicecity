#include "iv_resource.h"
#include <stdlib.h>
#include <string.h>
#include <zlib.h>

enum { HEADER = 12, SYSTEM_POINTER = 5, GRAPHICS_POINTER = 6, OFFSET_MASK = 0x0FFFFFFF };
static const size_t LARGEST = (size_t)256 << 20;

static size_t part_size(uint32_t flags) {
	return (size_t)(flags & 0x7FF) << (((flags >> 11) & 0xF) + 8);
}

int iv_resource_open(IvResource *resource, const uint8_t *file, size_t size) {
	uint32_t flags;
	memset(resource, 0, sizeof *resource);
	if (size < HEADER || memcmp(file, "RSC\5", 4)) return 0;
	memcpy(&resource->version, file + 4, 4);
	memcpy(&flags, file + 8, 4);
	resource->system_size = part_size(flags);
	resource->size = resource->system_size + part_size(flags >> 15);
	if (!resource->size || resource->size > LARGEST) return 0;
	// Some of the mod's vehicles have more than their header says, all of it at the end: room for twice as much.
	size_t room = 2 * resource->size;
	resource->data = calloc(1, room);
	uLongf unpacked = room;
	int result = resource->data ? uncompress(resource->data, &unpacked, file + HEADER, size - HEADER) : Z_MEM_ERROR;
	if (result == Z_OK && unpacked >= resource->size) return resource->size = unpacked, 1;
	iv_resource_close(resource);
	return 0;
}

void iv_resource_close(IvResource *resource) {
	free(resource->data);
	resource->data = NULL;
}

const uint8_t *iv_at(const IvResource *resource, uint32_t pointer, size_t length) {
	uint32_t kind = pointer >> 28;
	if (kind != SYSTEM_POINTER && kind != GRAPHICS_POINTER) return NULL;
	size_t offset = (pointer & OFFSET_MASK) + (kind == GRAPHICS_POINTER ? resource->system_size : 0);
	size_t end = kind == SYSTEM_POINTER ? resource->system_size : resource->size;
	return offset <= end && length <= end - offset ? resource->data + offset : NULL;
}
