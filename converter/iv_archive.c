// GTA IV image archives (IMG version 3). usage: iv_archive KEY ARCHIVE [OUTDIR [SUFFIX]]    lists it, or takes out the files with that suffix
#include <openssl/aes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#define MAGIC 0xA94E2A52u
enum { SECTOR = 2048, HEADER = 20, ENTRY = 16, MAX_TABLE = 64 << 20 };
static const int ROUNDS = 16;
static AES_KEY key;
// The game's cipher: AES-256-ECB, 16 times over, on whole blocks; the rest is stored as it is.
static void unscramble(uint8_t *data, size_t size) {
	for (size_t at = 0; at + 16 <= size; at += 16)
		for (int round = 0; round < ROUNDS; round++) AES_decrypt(data + at, data + at, &key);
}
int main(int argc, char **argv) {
	uint8_t raw[32], head[HEADER];
	if (argc < 3) return 2;
	FILE *f = fopen(argv[1], "rb");
	if (!f || fread(raw, 1, 32, f) != 32) return fprintf(stderr, "no key\n"), 1;
	fclose(f);
	AES_set_decrypt_key(raw, 256, &key);
	f = fopen(argv[2], "rb");
	if (!f || fread(head, 1, HEADER, f) != HEADER) return fprintf(stderr, "cannot read %s\n", argv[2]), 1;
	int scrambled = *(uint32_t *)head != MAGIC;
	if (scrambled) unscramble(head, HEADER);
	uint32_t *h = (uint32_t *)head, count = h[2], table = h[3];
	if (h[0] != MAGIC || h[1] != 3 || table > MAX_TABLE || (uint64_t)count * ENTRY > table) return fprintf(stderr, "not a version 3 archive\n"), 1;
	uint8_t *data = calloc(1, table + 1);
	if (fread(data, 1, table, f) != table) return 1;
	if (scrambled) unscramble(data, table);
	char *name = (char *)data + count * ENTRY, *end = (char *)data + table;
	for (uint32_t i = 0; i < count && name < end; i++, name += strlen(name) + 1) {
		uint32_t *e = (uint32_t *)(data + i * ENTRY);
		uint16_t blocks = ((uint16_t *)e)[6], unused = ((uint16_t *)e)[7] & 0x7FF;
		size_t size = (size_t)blocks * SECTOR - unused;
		const char *suffix = argc > 4 ? argv[4] : "";
		size_t n = strlen(name), k = strlen(suffix);
		if (argc < 4) { printf("%-40s %4u %10zu\n", name, e[1], size); continue; }
		if (n < k || strcasecmp(name + n - k, suffix) || strchr(name, '/')) continue;
		char path[1024]; uint8_t *body = malloc(size);
		fseek(f, (long)e[2] * SECTOR, SEEK_SET);
		size = fread(body, 1, size, f);
		snprintf(path, sizeof path, "%s/%s", argv[3], name);
		FILE *o = fopen(path, "wb");
		if (o) { fwrite(body, 1, size, o); fclose(o); }
		free(body);
	}
}
