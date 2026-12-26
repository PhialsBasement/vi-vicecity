// A part of a resource that is being written: bytes that grow, and pointers into them.
#pragma once
#include <stddef.h>
#include <stdint.h>

enum { VI_PAGE = 0x10000 };              // no piece may lie across the end of the last whole page
#define VI_SYSTEM 0x50000000u
#define VI_GRAPHICS 0x60000000u

typedef struct {
	uint8_t *data;
	size_t size, room;
	size_t across;                       // the last page's start that a piece lies across, 0 for none
} ViBlock;

// Room for a piece, zeroed, on 16 bytes and inside one page when it fits in one. Returns its offset.
size_t vi_block_add(ViBlock *block, size_t size);
void vi_put(ViBlock *block, size_t at, const void *value, size_t size);
void vi_put16(ViBlock *block, size_t at, uint16_t value);
void vi_put32(ViBlock *block, size_t at, uint32_t value);
void vi_put64(ViBlock *block, size_t at, uint64_t value);
void vi_put_float(ViBlock *block, size_t at, float value);
// The number of pieces that the game loads a finished block in; none may lie across the last page's start.
uint8_t vi_block_close(ViBlock *block);
// A pointer to an offset of the system part.
void vi_point(ViBlock *block, size_t at, size_t to);
