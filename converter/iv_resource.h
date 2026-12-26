// GTA IV resources (RSC5): a header, then one zlib stream of a system part and a graphics part.
#pragma once
#include <stddef.h>
#include <stdint.h>

typedef struct {
	uint8_t *data;
	size_t size, system_size;
	uint32_t version;
} IvResource;

// Unpacks a resource. Returns 0 when the file is not one.
int iv_resource_open(IvResource *resource, const uint8_t *file, size_t size);
void iv_resource_close(IvResource *resource);

// The bytes that a pointer of the resource means, or NULL when it is null or `length` bytes from there are not in the resource.
const uint8_t *iv_at(const IvResource *resource, uint32_t pointer, size_t length);
