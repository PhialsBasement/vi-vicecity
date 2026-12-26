#include "iv_texture.h"
#include "iv_resource.h"
#include "iv_text.h"
#include <stdlib.h>
#include <string.h>

enum { TEXTURES_VERSION = 8, MODEL_VERSION = 110, SHADER_GROUP = 0x08, MODEL_TEXTURES = 0x04, MOST_TEXTURES = 4096, LARGEST_SIDE = 8192, MOST_LEVELS = 14 };
enum { DICTIONARY = 0x20, TEXTURE = 0x4C, NAME = 0x14, WIDTH = 0x1C, HEIGHT = 0x1E, FORMAT = 0x20, LEVELS = 0x27, DATA = 0x48 };
enum { D3D_A8R8G8B8 = 21, D3D_X8R8G8B8 = 22 };

static uint32_t u32(const uint8_t *at) { uint32_t v; memcpy(&v, at, 4); return v; }
static uint16_t u16(const uint8_t *at) { uint16_t v; memcpy(&v, at, 2); return v; }

static IvFormat format_of(const uint8_t *at) {
	if (!memcmp(at, "DXT1", 4)) return IV_DXT1;
	if (!memcmp(at, "DXT3", 4)) return IV_DXT3;
	if (!memcmp(at, "DXT5", 4)) return IV_DXT5;
	return u32(at) == D3D_A8R8G8B8 || u32(at) == D3D_X8R8G8B8 ? IV_BGRA8 : IV_FORMATS;
}

size_t iv_level_size(IvFormat format, uint32_t width, uint32_t height) {
	if (format == IV_BGRA8) return (size_t)4 * width * height;
	size_t blocks = (size_t)((width + 3) / 4) * ((height + 3) / 4);
	return blocks * (format == IV_DXT1 ? 8 : 16);
}

// Of the 16 texels of a block, those less than half opaque.
static int transparent_in_dxt1(const uint8_t *block) {
	int count = 0;
	if (u16(block) > u16(block + 2)) return 0;
	for (int i = 0; i < 16; i++) count += (u32(block + 4) >> 2 * i & 3) == 3;
	return count;
}

static int transparent_in_dxt3(const uint8_t *block) {
	int count = 0;
	for (int i = 0; i < 16; i++) count += (block[i / 2] >> 4 * (i & 1) & 15) < 8;
	return count;
}

static int transparent_in_dxt5(const uint8_t *block) {
	int first = block[0], second = block[1], steps = first > second ? 7 : 5, count = 0;
	uint64_t codes = 0;
	memcpy(&codes, block + 2, 6);
	for (int i = 0; i < 16; i++) {
		int code = codes >> 3 * i & 7, alpha = code == 0 ? first : code == 1 ? second : ((steps + 1 - code) * first + (code - 1) * second) / steps;
		if (steps == 5 && code > 5) alpha = code == 6 ? 0 : 255;
		count += alpha < 128;
	}
	return count;
}

float iv_transparent_part(const IvTexture *texture) {
	size_t size = iv_level_size(texture->format, texture->width, texture->height), step = texture->format == IV_BGRA8 ? 4 : texture->format == IV_DXT1 ? 8 : 16, count = 0;
	for (size_t at = 0; at + step <= size; at += step) {
		const uint8_t *block = texture->data + at;
		count += texture->format == IV_BGRA8 ? block[3] < 128 : texture->format == IV_DXT1 ? transparent_in_dxt1(block) : texture->format == IV_DXT3 ? transparent_in_dxt3(block) : transparent_in_dxt5(block);
	}
	return (float)count / (size / step * (texture->format == IV_BGRA8 ? 1 : 16));
}

static const char *read_texture(const IvResource *r, uint32_t pointer, IvTexture *texture) {
	const uint8_t *t = iv_at(r, pointer, TEXTURE);
	if (!t) return "texture";
	iv_texture_name(r, u32(t + NAME), texture->name);
	texture->width = u16(t + WIDTH), texture->height = u16(t + HEIGHT), texture->levels = t[LEVELS], texture->format = format_of(t + FORMAT);
	if (texture->format == IV_FORMATS) return "format";
	if (!texture->width || !texture->height || texture->width > LARGEST_SIDE || texture->height > LARGEST_SIDE) return "size";
	if (!texture->levels || texture->levels > MOST_LEVELS) return "levels";
	for (int level = 0; level < texture->levels; level++) {
		uint32_t width = texture->width >> level, height = texture->height >> level;
		texture->size += iv_level_size(texture->format, width ? width : 1, height ? height : 1);
	}
	const uint8_t *data = iv_at(r, u32(t + DATA), texture->size);
	if (!data) return "pixels";
	texture->data = malloc(texture->size);
	memcpy(texture->data, data, texture->size);
	return NULL;
}

// A texture file is a dictionary; a model has one with its shaders.
static const uint8_t *dictionary_of(const IvResource *r) {
	uint32_t at = 0x50000000;
	if (r->version == MODEL_VERSION) {
		const uint8_t *model = iv_at(r, at, SHADER_GROUP + 4), *group = model ? iv_at(r, u32(model + SHADER_GROUP), MODEL_TEXTURES + 4) : NULL;
		at = group ? u32(group + MODEL_TEXTURES) : 0;
	} else if (r->version != TEXTURES_VERSION) return NULL;
	return iv_at(r, at, DICTIONARY);
}

int iv_textures_read(IvTextures *out, const uint8_t *file, size_t size, const char **problem) {
	IvResource r;
	memset(out, 0, sizeof *out);
	*problem = "not a resource";
	if (!iv_resource_open(&r, file, size)) return 0;
	const uint8_t *d = dictionary_of(&r);
	uint32_t count = d ? u16(d + 0x1C) : 0;
	const uint8_t *list = d ? iv_at(&r, u32(d + 0x18), 4 * count) : NULL;
	*problem = !d ? "not textures" : count > MOST_TEXTURES || (count && !list) ? "list" : NULL;
	if (!*problem) out->textures = calloc(count + 1, sizeof *out->textures);
	for (uint32_t i = 0; !*problem && i < count; i++) {
		out->count = i + 1;
		*problem = read_texture(&r, u32(list + 4 * i), &out->textures[i]);
	}
	iv_resource_close(&r);
	if (!*problem) return 1;
	iv_textures_free(out);
	return 0;
}

void iv_textures_free(IvTextures *textures) {
	for (uint32_t i = 0; i < textures->count; i++) free(textures->textures[i].data);
	free(textures->textures);
	memset(textures, 0, sizeof *textures);
}
