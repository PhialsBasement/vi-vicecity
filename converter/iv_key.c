// Finds GTA IV's 32-byte file key in GTAIV.exe by its known SHA-1. usage: iv_key GTAIV.exe OUT
#include <openssl/sha.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { KEY = 32 };
static const unsigned char KEY_SHA1[SHA_DIGEST_LENGTH] = {
	0xDE, 0xA3, 0x75, 0xEF, 0x1E, 0x6E, 0xF2, 0x22, 0x3A, 0x12, 0x21, 0xC2, 0xC5, 0x75, 0xC4, 0x7B, 0xF1, 0x7E, 0xFA, 0x5E,
};

static unsigned char *read_file(const char *path, long *size) {
	FILE *f = fopen(path, "rb");
	if (!f) return NULL;
	fseek(f, 0, SEEK_END);
	*size = ftell(f);
	rewind(f);
	unsigned char *data = malloc(*size + 1);
	*size = fread(data, 1, *size, f);
	fclose(f);
	return data;
}

static long find_key(const unsigned char *data, long size) {
	unsigned char hash[SHA_DIGEST_LENGTH];
	for (long at = 0; at + KEY <= size; at++) {
		SHA1(data + at, KEY, hash);
		if (!memcmp(hash, KEY_SHA1, sizeof hash)) return at;
	}
	return -1;
}

int main(int argc, char **argv) {
	if (argc != 3) return fprintf(stderr, "usage: iv_key GTAIV.exe OUT\n"), 2;
	long size, at;
	unsigned char *data = read_file(argv[1], &size);
	if (!data) return perror(argv[1]), 1;
	if ((at = find_key(data, size)) < 0) return fprintf(stderr, "no key in %s\n", argv[1]), 1;
	FILE *out = fopen(argv[2], "wb");
	if (!out || fwrite(data + at, 1, KEY, out) != KEY || fclose(out)) return perror(argv[2]), 1;
	printf("key at 0x%lx\n", at);
	return 0;
}
