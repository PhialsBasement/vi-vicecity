// The form a texture has in a texture store of GTA VI: its levels in tiles, cut into pieces that load on their own.
#pragma once
#include "iv_texture.h"

enum { VI_MOST_PIECES = 4, VI_STORE_PAGE = 0x1000 };

typedef struct {
	uint32_t descriptor[4];              // as in the store's index, but for the page it starts at
	uint32_t piece_count;
	int large;                           // whether its tiles are of 64 KiB, not 4
	size_t piece_size[VI_MOST_PIECES], size;
} ViForm;

// Finds the form. Returns 0 for a size or format that this cannot store.
int vi_texture_form(ViForm *out, const IvTexture *texture, int is_colour);
// The bytes, form->size of them, to be freed.
uint8_t *vi_texture_tiles(const ViForm *form, const IvTexture *texture);
