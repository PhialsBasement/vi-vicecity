#include "iv_text.h"
#include <ctype.h>
#include <string.h>

enum { LONGEST = 255 };

void iv_texture_name(const IvResource *r, uint32_t pointer, char out[IV_NAME]) {
	const uint8_t *text = iv_at(r, pointer, 1);
	out[0] = 0;
	if (!text) return;
	size_t room = r->data + r->size - text, n = strnlen((const char *)text, room < LONGEST ? room : LONGEST);
	const char *start = (const char *)text;
	if (n > 6 && !memcmp(start, "pack:/", 6)) start += 6, n -= 6;
	if (n > 4 && !memcmp(start + n - 4, ".dds", 4)) n -= 4;
	if (n > IV_NAME - 1) n = IV_NAME - 1;
	for (size_t i = 0; i < n; i++) out[i] = tolower((unsigned char)start[i]);
	out[n] = 0;
}
