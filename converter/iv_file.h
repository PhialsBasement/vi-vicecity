#pragma once
#include <stddef.h>
#include <stdint.h>

// A whole file, to be freed; NULL when it cannot be read.
uint8_t *iv_file_read(const char *path, size_t *size);
