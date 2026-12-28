// Puts every texture that the converted models use into one texture store of GTA VI.
// usage: convert_textures UNPACKED OUT NAME      reads OUT/textures.tsv, writes OUT/NAME.ttpf
// A texture of the dictionary `paint` is in no file: it is one colour, which is its name, such as ab9276.
#include "iv_file.h"
#include "vi_names.h"
#include "iv_glow.h"
#include "vi_texture.h"
#include <stdlib.h>
#include <string.h>
#include <zlib.h>

enum { PATH = 1024, NAME = 64, INDEX_HEAD = 16, DESCRIPTOR = 16, KEY = 8, HEADER = 16, CODEC_STORED = 0, CODEC_ZLIB = 8, OFFSET_UNIT = 256, MOST_TEXTURES = 65535 };
static const uint32_t INDEX_FLAGS = 0x27A;
static const uint64_t STORE_KIND = 0x16ull << 56;         // the header's byte +0xF, the same in every store of the game

typedef struct { uint64_t key; char dictionary[NAME], name[NAME]; int is_colour, is_glow; ViForm form; uint32_t page; int found; } Item;
typedef struct { Item *items; uint32_t count; } Items;

static int by_dictionary(const void *a, const void *b) { return strcmp(((const Item *)a)->dictionary, ((const Item *)b)->dictionary); }
static int by_key(const void *a, const void *b) {
	uint64_t p = ((const Item *)a)->key, q = ((const Item *)b)->key;
	return p < q ? -1 : p > q;
}

static int read_items(Items *out, const char *path) {
	FILE *f = fopen(path, "r");
	Item item = {0};
	char use;
	if (!f) return 0;
	while (fscanf(f, "%lx\t%63[^\t]\t%63[^\t]\t%c\n", &item.key, item.dictionary, item.name, &use) == 4) {
		if (!(out->count & (out->count - 1))) out->items = realloc(out->items, (out->count ? 2 * out->count : 1) * sizeof item);
		item.is_colour = use == 'c', item.is_glow = use == 'g';
		out->items[out->count++] = item;
	}
	fclose(f);
	return out->count > 0 && out->count <= MOST_TEXTURES;
}

static uint64_t word(size_t offset, int codec, uint32_t page, uint32_t pad) {
	return offset / OFFSET_UNIT | (uint64_t)codec << 26 | (uint64_t)page << 30 | (uint64_t)pad << 52;
}

static void use_texture(Item *item, const IvTexture *texture, void (*use)(Item *, const IvTexture *, void *), void *given) {
	if (!item->is_glow) return use(item, texture, given);
	IvTexture glow = iv_glow_texture(texture);
	use(item, &glow, given), free(glow.data);
}

static void use_paint(Item *item, void (*use)(Item *, const IvTexture *, void *), void *given) {
	enum { SIDE = 16 };
	static uint8_t pixels[SIDE * SIDE][4];
	uint32_t colour = strtoul(item->name, NULL, 16);
	for (int i = 0; i < SIDE * SIDE; i++) pixels[i][0] = colour, pixels[i][1] = colour >> 8, pixels[i][2] = colour >> 16, pixels[i][3] = 255;
	use(item, &(IvTexture){.width = SIDE, .height = SIDE, .levels = 1, .format = IV_BGRA8, .data = pixels[0], .size = sizeof pixels}, given);
}

// Calls `use` with each texture that is in the list, dictionary by dictionary.
static void each_texture(Items *items, const char *unpacked, void (*use)(Item *, const IvTexture *, void *), void *given) {
	for (uint32_t i = 0; i < items->count;) {
		uint32_t end = i;
		char path[PATH];
		size_t size;
		const char *problem;
		IvTextures textures;
		while (end < items->count && !strcmp(items->items[end].dictionary, items->items[i].dictionary)) end++;
		if (!strcmp(items->items[i].dictionary, "paint")) {
			for (; i < end; i++) use_paint(&items->items[i], use, given);
			continue;
		}
		snprintf(path, sizeof path, "%s/wtd/%s.wtd", unpacked, items->items[i].dictionary);
		uint8_t *file = iv_file_read(path, &size);
		if (file && iv_textures_read(&textures, file, size, &problem)) {
			for (uint32_t k = i; k < end; k++)
				for (uint32_t t = 0; t < textures.count; t++)
					if (!strcmp(textures.textures[t].name, items->items[k].name)) { use_texture(&items->items[k], &textures.textures[t], use, given); break; }
			iv_textures_free(&textures);
		}
		free(file);
		i = end;
	}
}

static void find_form(Item *item, const IvTexture *texture, void *given) {
	(void)given;
	item->found = vi_texture_form(&item->form, texture, item->is_colour);
	if (!item->found) printf("cannot store %s/%s: %ux%u, %u levels\n", item->dictionary, item->name, texture->width, texture->height, texture->levels);
}

// A piece that waits to be packed. Many are packed at once, on all cores, and written in their order.
typedef struct { uint8_t *data; size_t size, packed; uint32_t page; } Piece;
enum { MOST_WAITING = 512 };
static const size_t MOST_WAITING_BYTES = (size_t)512 << 20;

typedef struct { FILE *out; uint64_t *words; uint32_t word_count, page; size_t offset, problem, waiting_bytes; Piece waiting[MOST_WAITING]; uint32_t waiting_count; } Writer;

// Puts its packed bytes in the place of a piece's own, and zeros up to the next place where one can begin.
static int pack(Piece *piece) {
	uLongf packed = compressBound(piece->size);
	uint8_t *buffer = calloc(1, packed + OFFSET_UNIT);
	int is_good = buffer && compress2(buffer, &packed, piece->data, piece->size, Z_BEST_COMPRESSION) == Z_OK;
	free(piece->data);
	piece->data = buffer, piece->packed = packed;
	return is_good;
}

static void write_waiting(Writer *w) {
	int bad = 0;
	#pragma omp parallel for schedule(dynamic) reduction(+ : bad)
	for (uint32_t i = 0; i < w->waiting_count; i++) bad += !pack(&w->waiting[i]);
	for (uint32_t i = 0; i < w->waiting_count && !bad; i++) {
		const Piece *piece = &w->waiting[i];
		uint32_t pad = (OFFSET_UNIT - piece->packed % OFFSET_UNIT) % OFFSET_UNIT;
		w->words[w->word_count++] = word(w->offset, CODEC_ZLIB, piece->page, pad);
		bad += fwrite(piece->data, 1, piece->packed + pad, w->out) != piece->packed + pad;
		w->offset += piece->packed + pad;
	}
	for (uint32_t i = 0; i < w->waiting_count; i++) free(w->waiting[i].data);
	w->problem |= bad != 0, w->waiting_count = 0, w->waiting_bytes = 0;
}

static void write_piece(Writer *w, const uint8_t *data, size_t size) {
	uint8_t *copy = malloc(size);
	if (!copy) { w->problem = 1; return; }
	memcpy(copy, data, size);
	w->waiting[w->waiting_count++] = (Piece){.data = copy, .size = size, .page = w->page};
	w->page += size / VI_STORE_PAGE, w->waiting_bytes += size;
	if (w->waiting_count == MOST_WAITING || w->waiting_bytes > MOST_WAITING_BYTES) write_waiting(w);
}

static void write_texture(Item *item, const IvTexture *texture, void *given) {
	Writer *w = given;
	if (!item->found) return;
	uint8_t *tiles = vi_texture_tiles(&item->form, texture);
	size_t at = 0;
	item->page = w->page;
	for (uint32_t k = 0; k < item->form.piece_count; k++) write_piece(w, tiles + at, item->form.piece_size[k]), at += item->form.piece_size[k];
	free(tiles);
}

static uint8_t *index_bytes(Items *items, uint32_t count, size_t size) {
	uint8_t *index = calloc(1, size);
	uint32_t n = 0;
	memcpy(index, "ETPF", 4), memcpy(index + 4, &INDEX_FLAGS, 4), memcpy(index + 8, &count, 4);
	qsort(items->items, items->count, sizeof *items->items, by_key);
	for (uint32_t i = 0; i < items->count; i++) {
		Item *item = &items->items[i];
		if (!item->found) continue;
		item->form.descriptor[2] |= item->page;
		memcpy(index + INDEX_HEAD + DESCRIPTOR * (size_t)n, item->form.descriptor, DESCRIPTOR);
		memcpy(index + INDEX_HEAD + DESCRIPTOR * (size_t)count + KEY * (size_t)n, &item->key, KEY);
		n++;
	}
	return index;
}

int main(int argc, char **argv) {
	if (argc != 4) return fprintf(stderr, "usage: convert_textures UNPACKED OUT NAME\n"), 2;
	Items items = {0};
	char path[PATH];
	snprintf(path, sizeof path, "%s/textures.tsv", argv[2]);
	if (!read_items(&items, path)) return fprintf(stderr, "cannot read %s\n", path), 1;
	qsort(items.items, items.count, sizeof *items.items, by_dictionary);
	each_texture(&items, argv[1], find_form, NULL);
	uint32_t count = 0, pieces = 0, forms[4] = {0};
	size_t bytes = 0;
	for (uint32_t i = 0; i < items.count; i++)
		if (items.items[i].found) count++, pieces += items.items[i].form.piece_count, bytes += items.items[i].form.size, forms[items.items[i].form.descriptor[1] >> 24 & 3]++;
	snprintf(path, sizeof path, "%s/%s.ttpf", argv[2], argv[3]);
	Writer w = {.out = fopen(path, "wb"), .words = calloc(pieces + 2, 8)};
	if (!w.out) return perror(path), 1;
	// The head: the words, 16 bytes that the reader takes too, then the index, which is the first piece and stored as it is.
	size_t index_at = (HEADER + 8 * (size_t)(pieces + 2) + 16 + OFFSET_UNIT - 1) / OFFSET_UNIT * OFFSET_UNIT;
	size_t index_size = (INDEX_HEAD + (size_t)(DESCRIPTOR + KEY) * count + VI_STORE_PAGE - 1) / VI_STORE_PAGE * VI_STORE_PAGE;
	w.words[w.word_count++] = word(index_at, CODEC_STORED, 0, 0);
	w.offset = index_at + index_size, w.page = index_size / VI_STORE_PAGE;
	fseek(w.out, w.offset, SEEK_SET);
	each_texture(&items, argv[1], write_texture, &w);
	write_waiting(&w);
	w.words[w.word_count++] = word(w.offset, CODEC_ZLIB, w.page, 0);
	uint8_t *index = index_bytes(&items, count, index_size);
	uint64_t size = (uint64_t)w.page * VI_STORE_PAGE | STORE_KIND;
	fseek(w.out, 0, SEEK_SET);
	fwrite("RDS5", 1, 4, w.out), fwrite(&w.word_count, 4, 1, w.out), fwrite(&size, 8, 1, w.out), fwrite(w.words, 8, w.word_count, w.out);
	fseek(w.out, index_at, SEEK_SET), fwrite(index, 1, index_size, w.out);
	if (w.problem || w.word_count != pieces + 2 || fclose(w.out)) return fprintf(stderr, "could not write %s\n", path), 1;
	printf("%u textures of %u in %s: %zu MB of tiles, %zu MB in the file; by tile mode %u %u %u %u\n", count, items.count, path, bytes >> 20, w.offset >> 20, forms[0], forms[1], forms[2], forms[3]);
	free(index), free(w.words), free(items.items);
	return 0;
}
