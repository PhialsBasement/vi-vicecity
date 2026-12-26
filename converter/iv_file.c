#include "iv_file.h"
#include <stdio.h>
#include <stdlib.h>

uint8_t *iv_file_read(const char *path, size_t *size) {
	FILE *f = fopen(path, "rb");
	if (!f) return NULL;
	fseek(f, 0, SEEK_END);
	long length = ftell(f);
	rewind(f);
	uint8_t *data = length >= 0 ? malloc(length + 1) : NULL;
	*size = data ? fread(data, 1, length, f) : 0;
	fclose(f);
	return data;
}
