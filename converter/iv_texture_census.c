// Lists the textures in the files given: name, size, levels, format. usage: iv_texture_census FILE.wtd...
#include "iv_texture.h"
#include "iv_file.h"
#include <stdio.h>
#include <stdlib.h>

int main(int argc, char **argv) {
	static const char *const FORMAT_NAME[IV_FORMATS] = {"DXT1", "DXT3", "DXT5", "BGRA8"};
	long unread = 0;
	for (int i = 1; i < argc; i++) {
		size_t size;
		uint8_t *file = iv_file_read(argv[i], &size);
		if (!file) { perror(argv[i]); continue; }
		IvTextures textures;
		const char *problem;
		int read = iv_textures_read(&textures, file, size, &problem);
		free(file);
		if (!read) { printf("unread %s: %s\n", argv[i], problem); unread++; continue; }
		for (uint32_t t = 0; t < textures.count; t++) {
			const IvTexture *x = &textures.textures[t];
			printf("texture %s %u %u %u %s %zu\n", x->name, x->width, x->height, x->levels, FORMAT_NAME[x->format], x->size);
		}
		iv_textures_free(&textures);
	}
	return unread != 0;
}
