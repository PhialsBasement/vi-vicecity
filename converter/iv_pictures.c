// Writes the largest level of each texture of a dictionary as a DDS picture. usage: iv_pictures FILE.wtd OUT
#include "iv_file.h"
#include "iv_texture.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { HEADER_WORDS = 32, FLAGS = 0x1007, HAS_CODE = 4, HAS_COLOURS = 0x41, IS_TEXTURE = 0x1000 };

static void make_header(const IvTexture *texture, uint32_t header[HEADER_WORDS]) {
	static const char *CODES[] = {"DXT1", "DXT3", "DXT5"};
	memset(header, 0, HEADER_WORDS * sizeof *header);
	memcpy(header, "DDS ", 4);
	header[1] = 124, header[2] = FLAGS, header[3] = texture->height, header[4] = texture->width, header[19] = 32, header[27] = IS_TEXTURE;
	if (texture->format < IV_BGRA8) {
		header[20] = HAS_CODE, memcpy(&header[21], CODES[texture->format], 4);
		return;
	}
	header[20] = HAS_COLOURS, header[22] = 32, header[23] = 0xFF0000, header[24] = 0xFF00, header[25] = 0xFF, header[26] = 0xFF000000;
}

static int write_picture(const IvTexture *texture, const char *folder) {
	uint32_t header[HEADER_WORDS];
	char path[4096];
	size_t size = iv_level_size(texture->format, texture->width, texture->height);
	if (strchr(texture->name, '/') || (size_t)snprintf(path, sizeof path, "%s/%s.dds", folder, texture->name) >= sizeof path) return 0;
	FILE *file = fopen(path, "wb");
	if (!file) return 0;
	make_header(texture, header);
	int is_written = fwrite(header, sizeof header, 1, file) == 1 && fwrite(texture->data, 1, size, file) == size;
	return !fclose(file) && is_written;
}

int main(int argc, char **argv) {
	if (argc != 3) return fprintf(stderr, "usage: iv_pictures FILE.wtd OUT\n"), 2;
	size_t size;
	const char *problem = "cannot be read";
	IvTextures textures;
	uint8_t *file = iv_file_read(argv[1], &size);
	if (!file || !iv_textures_read(&textures, file, size, &problem)) return fprintf(stderr, "%s: %s\n", argv[1], problem), 1;
	for (uint32_t i = 0; i < textures.count; i++)
		if (!write_picture(&textures.textures[i], argv[2])) return fprintf(stderr, "%s: cannot be written\n", textures.textures[i].name), 1;
	printf("%u pictures\n", textures.count);
	iv_textures_free(&textures), free(file);
	return 0;
}
