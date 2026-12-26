// Texture dictionaries of GTA IV (resource version 8, .wtd).
#pragma once
#include <stddef.h>
#include <stdint.h>

typedef enum { IV_DXT1, IV_DXT3, IV_DXT5, IV_BGRA8, IV_FORMATS } IvFormat;

typedef struct {
	char name[64];                   // lower case, without its folder and ending
	uint16_t width, height;
	uint8_t levels;
	IvFormat format;
	uint8_t *data;                   // all levels, largest first
	size_t size;
} IvTexture;

typedef struct {
	IvTexture *textures;
	uint32_t count;
} IvTextures;

// Bytes in one level of a texture.
size_t iv_level_size(IvFormat format, uint32_t width, uint32_t height);
// The part of a texture's largest level that is more see-through than not, from 0 to 1.
float iv_transparent_part(const IvTexture *texture);
// Reads a whole .wtd file, or the textures inside a .wdr file. Returns 0 and sets *problem when it is not one that this can read.
int iv_textures_read(IvTextures *out, const uint8_t *file, size_t size, const char **problem);
void iv_textures_free(IvTextures *textures);
