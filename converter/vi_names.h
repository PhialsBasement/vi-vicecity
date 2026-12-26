// Names of what is made for GTA VI: none that the game has itself.
#pragma once
#include <stdint.h>
#include <stdio.h>

#define VI_PREFIX "vcne_"

// The key of a texture in the texture store: FNV-1a of its dictionary and its name.
static inline uint64_t vi_texture_key(const char *dictionary, const char *name) {
	uint64_t hash = 0xCBF29CE484222325u;
	const char *parts[4] = {VI_PREFIX, dictionary, "/", name};
	for (int i = 0; i < 4; i++)
		for (const char *c = parts[i]; *c; c++) hash = (hash ^ (uint8_t)*c) * 0x100000001B3u;
	return hash;
}

// The game's 32-bit hash of a name in lower case.
static inline uint32_t vi_joaat(const char *name) {
	uint32_t hash = 0;
	for (const char *c = name; *c; c++) hash += (uint8_t)*c, hash += hash << 10, hash ^= hash >> 6;
	hash += hash << 3, hash ^= hash >> 11;
	return hash + (hash << 15);
}
