#include "vi_texture.h"
#include <stdlib.h>
#include <string.h>

// The tiles are those of AMD's GFX10 "S" modes, by the rules of AMD's addrlib (MIT, Copyright (c) Advanced Micro Devices), as
// OpenVI's rpf9_texture.py has them; the 64 KiB patterns are from vicerpf's docs (MIT, Copyright (c) Ethan Aldrich).
enum { MOST_LEVELS = 16, TAIL_SMALL = 8, TAIL_LARGE = 12 };
static const size_t SMALL_PIECE = 0x10000, SMALL_TEXTURE = 0x18000, OWN_LEVEL = 0x4000, LARGE_LEVEL = 0x100000;
// Lengths that a descriptor can name for a piece.
static const uint32_t LENGTHS[] = {0, 0x1000, 0x2000, 0x3000, 0x4000, 0x5000, 0x6000, 0x7000, 0x8000, 0xB000, 0xC000, 0x10000, 0x18000, 0x20000, 0x30000, 0x40000,
	0x80000, 0x100000, 0x200000, 0x400000, 0x16000, 0x12000, 0x50000, 0x60000, 0x90000, 0xC0000, 0x110000, 0x180000, 0x210000};
enum { LENGTH_COUNT = sizeof LENGTHS / sizeof *LENGTHS };

// Set on every texture of the game's stores that is no cube, array or volume.
enum { FLAT_TEXTURE = 1 << 21 };

typedef struct { uint32_t width, height, tail_x, tail_y; size_t offset; int in_tail; } Level;    // in elements
typedef struct {
	const char *bits;                                // of an element's place in a tile, the lowest first
	uint32_t element, width, height, micro_width, micro_height, tail_levels;
	size_t size;
} Tile;
typedef struct { Level level[MOST_LEVELS]; int count, first_in_tail; size_t size; } Layout;

static Tile tile_of(IvFormat format, int large) {
	uint32_t element = format == IV_BGRA8 ? 4 : format == IV_DXT1 ? 8 : 16;
	Tile t = {.element = element, .size = large ? 0x10000 : 0x1000, .tail_levels = large ? TAIL_LARGE : TAIL_SMALL};
	if (element == 4) t.bits = large ? "xxyyxyyxyxyxyx" : "xxyyyxyxyx", t.micro_width = 8, t.micro_height = 8;
	if (element == 8) t.bits = large ? "xyxxyyxyxyxyx" : "xyyxxyxyx", t.micro_width = 8, t.micro_height = 4;
	if (element == 16) t.bits = large ? "xyxyyxyxyxyx" : "yyxxyxyx", t.micro_width = 4, t.micro_height = 4;
	t.width = t.height = 1;
	for (const char *b = t.bits; *b; b++) if (*b == 'x') t.width *= 2; else t.height *= 2;
	return t;
}

static uint32_t in_elements(uint32_t pixels, IvFormat format) { return format == IV_BGRA8 ? pixels : (pixels + 3) / 4; }

static void place_in_tail(Level *level, const Tile *tile, int slot) {
	uint32_t offset = slot > 6 ? 16u << slot : (uint32_t)slot << 8;
	for (int k = 0; k < 6; k++) level->tail_x |= (offset >> (9 + 2 * k) & 1) << k, level->tail_y |= (offset >> (8 + 2 * k) & 1) << k;
	level->tail_x *= tile->micro_width, level->tail_y *= tile->micro_height, level->in_tail = 1;
}

// The small levels share one tile, at the start; the others follow, the smallest first.
static Layout lay_out(const Tile *tile, IvFormat format, uint32_t width, uint32_t height, int levels) {
	Layout l = {.count = levels, .first_in_tail = levels};
	for (int i = 0; i < levels; i++) {
		uint32_t w = (in_elements(width, format) + (1u << i) - 1) >> i, h = (in_elements(height, format) + (1u << i) - 1) >> i;
		l.level[i] = (Level){.width = w, .height = h};
		if (l.first_in_tail == levels && levels > 1 && w <= tile->width / 2 && h <= tile->height && levels - i <= (int)tile->tail_levels) l.first_in_tail = i;
	}
	l.size = l.first_in_tail < levels ? tile->size : 0;
	for (int i = l.first_in_tail - 1; i >= 0; i--) {
		l.level[i].offset = l.size;
		l.size += (size_t)((l.level[i].width + tile->width - 1) / tile->width) * ((l.level[i].height + tile->height - 1) / tile->height) * tile->size;
	}
	for (int i = l.first_in_tail; i < levels; i++) place_in_tail(&l.level[i], tile, tile->tail_levels - 1 - (i - l.first_in_tail));
	return l;
}

static int dxgi_of(IvFormat format, int is_colour) {
	static const int LINEAR[IV_FORMATS] = {71, 74, 77, 87}, COLOUR[IV_FORMATS] = {72, 75, 78, 91};
	return is_colour ? COLOUR[format] : LINEAR[format];
}

// The cuts that the game's own textures have: a texture over 0x18000 bytes has its three largest levels apart, a smaller one its largest
// when that is 16 KiB or more. What is cut must be of a length that a descriptor can name; if not, less is cut.
static int cut(ViForm *form, const Layout *l, int own) {
	size_t from = 0;
	form->piece_count = 0;
	for (int i = own - 1; i >= -1; i--) {
		size_t to = i < 0 ? l->size : l->level[i].offset;
		if (i == own - 1 && own < l->count && own > l->first_in_tail) return 0;       // the tail is one piece
		if (to == from) continue;
		form->piece_size[form->piece_count++] = to - from, from = to;
	}
	return form->piece_count <= VI_MOST_PIECES;
}

static uint64_t name_pieces(const ViForm *form, int *named) {
	uint64_t q = 0;
	*named = 1;
	for (uint32_t k = 0; k < form->piece_count; k++) {
		uint32_t n = 1;
		while (n < LENGTH_COUNT && LENGTHS[n] != form->piece_size[k]) n++;
		if (n == LENGTH_COUNT) *named = 0;
		q |= (uint64_t)n << (21 + 5 * k);
	}
	return q;
}

static int find_form(ViForm *out, const IvTexture *t, int is_colour, int large) {
	memset(out, 0, sizeof *out);
	int levels = t->levels;
	out->large = large;
	Tile tile = tile_of(t->format, large);
	if (t->format >= IV_FORMATS || t->width > 1 << 14 || t->height > 1 << 14) return 0;
	Layout l = lay_out(&tile, t->format, t->width, t->height, levels);
	size_t largest = iv_level_size(t->format, t->width, t->height);
	int own = large || l.size > SMALL_TEXTURE ? 3 : largest >= OWN_LEVEL && levels > 1 ? 1 : 0, named = 1;
	uint64_t q = 0;
	for (;; own--) {
		if (own < 0) return 0;
		int tail_first = l.first_in_tail;
		if (own > levels || own > tail_first || !cut(out, &l, own)) continue;
		if (large || out->piece_count == 1) break;
		q = name_pieces(out, &named);
		if (named) break;
	}
	out->size = l.size;
	int mode = 0;
	if (!large) {
		size_t small = 0;
		int small_pieces = 0;
		for (uint32_t k = 0; k < out->piece_count; k++) if (out->piece_size[k] < SMALL_PIECE) small += out->piece_size[k], small_pieces++;
		mode = l.size > SMALL_TEXTURE ? small_pieces : (int)out->piece_count;
		if (!mode || mode > 3 || small > SMALL_PIECE) return 0;
		if (l.size > SMALL_TEXTURE && out->piece_count > 1) q |= (uint64_t)mode << (32 + 19) | (uint64_t)((SMALL_PIECE - small) / VI_STORE_PAGE) << (32 + 21);
	}
	int rest = levels - own;
	if (rest > 15) return 0;
	out->descriptor[0] = (t->width - 1) | (t->height - 1) << 14 | (uint32_t)rest << 28;
	out->descriptor[1] = own | dxgi_of(t->format, is_colour) << 3 | FLAT_TEXTURE | mode << 24;
	out->descriptor[2] = (uint32_t)q, out->descriptor[3] = q >> 32;
	return 1;
}

// Large tiles for a texture whose largest level has 1 MiB, or that has no piece small enough for the small ones.
int vi_texture_form(ViForm *out, const IvTexture *t, int is_colour) {
	int large = iv_level_size(t->format, t->width, t->height) >= LARGE_LEVEL;
	return (!large && find_form(out, t, is_colour, 0)) || find_form(out, t, is_colour, 1);
}

uint8_t *vi_texture_tiles(const ViForm *form, const IvTexture *t) {
	Tile tile = tile_of(t->format, form->large);
	Layout l = lay_out(&tile, t->format, t->width, t->height, t->levels);
	uint8_t *out = calloc(1, form->size);
	const uint8_t *from = t->data;
	uint32_t x_bits[16] = {0}, y_bits[16] = {0}, xs = 0, ys = 0;
	for (uint32_t b = 0; tile.bits[b]; b++) if (tile.bits[b] == 'x') x_bits[xs++] = b; else y_bits[ys++] = b;
	for (int i = 0; i < l.count; i++) {
		const Level *v = &l.level[i];
		uint32_t across = v->in_tail ? 1 : (v->width + tile.width - 1) / tile.width;
		for (uint32_t row = 0; row < v->height; row++)
			for (uint32_t column = 0; column < v->width; column++, from += tile.element) {
				uint32_t x = column + v->tail_x, y = row + v->tail_y, in_tile = 0;
				for (uint32_t b = 0; b < xs; b++) in_tile |= (x >> b & 1) << x_bits[b];
				for (uint32_t b = 0; b < ys; b++) in_tile |= (y >> b & 1) << y_bits[b];
				size_t number = v->in_tail ? 0 : (size_t)(y / tile.height) * across + x / tile.width;
				memcpy(out + v->offset + number * tile.size + (size_t)in_tile * tile.element, from, tile.element);
			}
	}
	return out;
}
