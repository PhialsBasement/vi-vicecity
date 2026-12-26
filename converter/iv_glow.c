#include "iv_glow.h"
#include <stdlib.h>
#include <string.h>

enum { TEXELS = 16, BLOCK = 16, PACKED = 8 };        // of a block of 4 by 4; its bytes, and those of a DXT1 one

static void read_alphas(const uint8_t *block, IvFormat format, uint8_t out[TEXELS]) {
	uint64_t bits;
	memcpy(&bits, block, 8);
	if (format == IV_DXT3) {
		for (int i = 0; i < TEXELS; i++) out[i] = (bits >> 4 * i & 15) * 17;
		return;
	}
	int first = block[0], second = block[1];
	uint8_t steps[8] = {first, second, 0, 0, 0, 0, 0, 255};
	int between = first > second ? 6 : 4;
	for (int i = 1; i <= between; i++) steps[1 + i] = ((between + 1 - i) * first + i * second) / (between + 1);
	bits >>= 16;
	for (int i = 0; i < TEXELS; i++) out[i] = steps[bits >> 3 * i & 7];
}

// A 565 colour, times a transparency.
static uint16_t dimmed(uint16_t colour, int alpha) {
	return (colour >> 11) * alpha / 255 << 11 | (colour >> 5 & 63) * alpha / 255 << 5 | (colour & 31) * alpha / 255;
}

static uint16_t middle_of(uint16_t a, uint16_t b) {
	return ((a >> 11) + (b >> 11)) / 2 << 11 | ((a >> 5 & 63) + (b >> 5 & 63)) / 2 << 5 | ((a & 31) + (b & 31)) / 2;
}

static void write_block(const uint8_t *block, IvFormat format, uint8_t *out) {
	static const uint8_t NUMBER[4] = {1, 3, 2, 0};           // DXT1's, from its second colour to its first
	uint8_t alphas[TEXELS], low = 255, high = 0;
	uint16_t colours[2];
	uint32_t numbers = 0;
	read_alphas(block, format, alphas), memcpy(colours, block + 8, 4);
	for (int i = 0; i < TEXELS; i++) low = alphas[i] < low ? alphas[i] : low, high = alphas[i] > high ? alphas[i] : high;
	uint16_t middle = middle_of(colours[0], colours[1]), ends[2] = {dimmed(middle, high), dimmed(middle, low)};
	if (ends[0] > ends[1])
		for (int i = 0; i < TEXELS; i++) numbers |= (uint32_t)NUMBER[((alphas[i] - low) * 3 + (high - low) / 2) / (high - low)] << 2 * i;
	memcpy(out, ends, 4), memcpy(out + 4, &numbers, 4);
}

IvTexture iv_glow_texture(const IvTexture *texture) {
	IvTexture glow = *texture;
	if (texture->format != IV_DXT3 && texture->format != IV_DXT5) {
		glow.data = memcpy(malloc(texture->size), texture->data, texture->size);
		return glow;
	}
	size_t blocks = texture->size / BLOCK;
	glow.format = IV_DXT1, glow.size = blocks * PACKED, glow.data = malloc(glow.size);
	for (size_t i = 0; i < blocks; i++) write_block(texture->data + BLOCK * i, texture->format, glow.data + PACKED * i);
	return glow;
}
