#include "vi_collision.h"
#include "vi_block.h"
#include <float.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>

// The layout and the values of the fields are as vicerpf writes them (MIT, Copyright (c) Ethan Aldrich; src/zbn.rs and docs/FORMAT.md).
enum { IN_MESH = 16000, IN_LEAF = 4, TREE_FROM = 6 };                       // most triangles of a mesh and of a leaf; children of a root that has a tree
enum { ROOT = 0xB0, PAGE_MAP = 0x20, MESH = 0x150, TREE = 0x70, MATRIX = 64, ROW = 16 };
enum { KIND = 0x10, SPHERE_RADIUS = 0x14, HIGH = 0x20, LOW = 0x30, ONE = 0x3C, CENTRE = 0x40, MASS_CENTRE = 0x50, INERTIA = 0x60 };
enum { ROOT_KIND = 0x0106, MESH_KIND = 0x4105, CHILDREN = 0x70, MATRICES = 0x78, MATRICES_AGAIN = 0x80, CHILD_FLAGS = 0x88, CHILD_COUNT = 0x98, ROOT_TREE = 0xA0 };
enum { VERTEX_COUNT_AGAIN = 0x84, ROWS = 0x88, STEP = 0x90, MIDDLE = 0xA0, VERTICES = 0xB0, VERTEX_COUNT = 0xD0, ROW_COUNT = 0xD4, HAS_TREE = 0xDA,
	MATERIALS = 0xF0, ROW_MATERIALS = 0x118, MATERIAL_COUNT = 0x120, MESH_TREE = 0x130 };
static const uint64_t SOLID_PIECE = 0x3E, SOLID_MEETS = 0x2007F33E40;       // flags of a child: what it is, and what it meets
static const float MARGIN = 0.005f, PAST = 0.001f, STEPS = 32767;           // metres round a shape; metres its box goes past it; of 16 bits
enum { MOST_MATERIALS = 254, NO_NEIGHBOUR = 0xFFFF, OWN_SIDE = 0xFF };

typedef struct { float low[3], high[3]; } Box;
typedef struct { Box box; uint32_t first, count; } Node;                    // as in the file: count 0 for one that holds others
typedef struct { Node *nodes; uint32_t count, in_leaf; } Tree;
typedef struct { size_t at; Box box; float middle[3]; } Child;
typedef struct { uint16_t low, high, triangle; uint8_t side, backwards; } Side;
typedef struct { uint16_t corner[3], next[3]; uint8_t angle[3]; } Row;

static const Box NOTHING = {{FLT_MAX, FLT_MAX, FLT_MAX}, {-FLT_MAX, -FLT_MAX, -FLT_MAX}};
static int sort_axis;

uint32_t vi_material_number(const char *name) {
	uint32_t hash = 0;
	for (; *name; name++) hash = (hash << 4) + (uint8_t)*name, hash = (hash & 0x0FFFFFFF) ^ (hash >> 24 & 0xF0);
	return hash % 0x7FED + 0x12;
}

static void grow(Box *box, const float low[3], const float high[3]) {
	for (int a = 0; a < 3; a++) box->low[a] = fminf(box->low[a], low[a]), box->high[a] = fmaxf(box->high[a], high[a]);
}

static Box box_of(const ViTriangle *t) {
	Box box = NOTHING;
	for (int c = 0; c < 3; c++) grow(&box, t->corner[c], t->corner[c]);
	return box;
}

static float middle_of(const Box *box, int axis) { return (box->low[axis] + box->high[axis]) / 2; }
static float step_of(const Box *box, int axis) { return (box->high[axis] - box->low[axis]) / 2 / STEPS; }

static int by_middle(const void *a, const void *b) {
	Box p = box_of(a), q = box_of(b);
	float x = middle_of(&p, sort_axis), y = middle_of(&q, sort_axis);
	return x < y ? -1 : x > y;
}

// Sorts the triangles into halves along the axis they lie most apart on, down to leaves.
static void build_tree(Tree *tree, ViTriangle *t, uint32_t first, uint32_t count) {
	Box box = NOTHING, middles = NOTHING;
	for (uint32_t i = first; i < first + count; i++) {
		Box b = box_of(&t[i]);
		float m[3] = {middle_of(&b, 0), middle_of(&b, 1), middle_of(&b, 2)};
		grow(&box, b.low, b.high), grow(&middles, m, m);
	}
	uint32_t at = tree->count++;
	tree->nodes[at] = (Node){box, first, count};
	if (count <= tree->in_leaf) return;
	sort_axis = 0;
	for (int a = 1; a < 3; a++) if (step_of(&middles, a) > step_of(&middles, sort_axis)) sort_axis = a;
	qsort(t + first, count, sizeof *t, by_middle);
	uint32_t leaves = (count + tree->in_leaf - 1) / tree->in_leaf, half = (leaves + 1) / 2 * tree->in_leaf;
	build_tree(tree, t, first, half);
	build_tree(tree, t, first + half, count - half);
	tree->nodes[at].first = tree->count - at, tree->nodes[at].count = 0;
}

static Tree tree_over(ViTriangle *t, uint32_t count, uint32_t in_leaf) {
	Tree tree = {malloc((2 * (size_t)count / in_leaf + 4) * sizeof(Node)), 0, in_leaf};
	build_tree(&tree, t, 0, count);
	return tree;
}

static void put_floats(ViBlock *out, size_t at, float x, float y, float z, float w) { vi_put(out, at, (float[4]){x, y, z, w}, 16); }

static void add_head(ViBlock *out, size_t at, uint16_t kind, const Box *b, float radius) {
	float x = middle_of(b, 0), y = middle_of(b, 1), z = middle_of(b, 2);
	vi_put16(out, at + KIND, kind), vi_put_float(out, at + SPHERE_RADIUS, radius);
	put_floats(out, at + HIGH, b->high[0], b->high[1], b->high[2], MARGIN);
	vi_put(out, at + LOW, b->low, 12), vi_put32(out, at + ONE, 1);
	put_floats(out, at + CENTRE, x, y, z, 0), put_floats(out, at + MASS_CENTRE, x, y, z, 0), put_floats(out, at + INERTIA, 1, 1, 1, 1);
}

// Nodes count in 16-bit steps from the middle of the box `b`.
static size_t add_tree(ViBlock *out, const Box *b, const Tree *tree) {
	size_t at = vi_block_add(out, TREE), rows = vi_block_add(out, (size_t)ROW * tree->count);
	float step[3], middle[3], margin_step = MARGIN / 2 / STEPS;
	for (int a = 0; a < 3; a++) step[a] = step_of(b, a), middle[a] = middle_of(b, a);
	for (uint32_t i = 0; i < tree->count; i++) {
		const Node *n = &tree->nodes[i];
		int16_t row[8];
		for (int a = 0; a < 3; a++) {
			row[a] = fmaxf(-STEPS, fminf(STEPS, floorf((n->box.low[a] - MARGIN / 2 - middle[a]) / step[a])));
			row[3 + a] = fmaxf(-STEPS, fminf(STEPS, ceilf((n->box.high[a] + MARGIN / 2 - middle[a]) / step[a])));
		}
		row[6] = (int16_t)n->first, row[7] = (int16_t)n->count;
		vi_put(out, rows + ROW * (size_t)i, row, ROW);
	}
	vi_put(out, at, b->low, 12), vi_put32(out, at + 0x0C, 1);
	put_floats(out, at + 0x10, b->high[0], b->high[1], b->high[2], MARGIN), put_floats(out, at + 0x20, middle[0], middle[1], middle[2], MARGIN / 2);
	put_floats(out, at + 0x30, 1 / step[0], 1 / step[1], 1 / step[2], 1 / margin_step), put_floats(out, at + 0x40, step[0], step[1], step[2], margin_step);
	vi_point(out, at + 0x50, rows), vi_put32(out, at + 0x58, tree->count), vi_put32(out, at + 0x5C, tree->count);
	return at;
}

static uint64_t packed_corner(const float corner[3], const Box *b) {
	uint64_t packed = 0;
	for (int a = 0; a < 3; a++) {
		float steps = roundf((corner[a] - middle_of(b, a)) / step_of(b, a));
		packed |= (uint64_t)(uint16_t)(int16_t)fmaxf(-STEPS, fminf(STEPS, steps)) << 16 * a;
	}
	return packed;
}

static void unpack(uint64_t packed, int64_t out[3]) { for (int a = 0; a < 3; a++) out[a] = (int16_t)(packed >> 16 * a); }

// Whether the corners are in one line once they are stored.
static int is_thin(const uint64_t packed[3]) {
	int64_t p[3], q[3], r[3];
	unpack(packed[0], p), unpack(packed[1], q), unpack(packed[2], r);
	for (int a = 0; a < 3; a++) {
		int b = (a + 1) % 3, c = (a + 2) % 3;
		if ((q[b] - p[b]) * (r[c] - p[c]) != (q[c] - p[c]) * (r[b] - p[b])) return 0;
	}
	return 1;
}

static Box box_round(const ViTriangle *t, uint32_t count) {
	Box box = NOTHING;
	for (uint32_t i = 0; i < count; i++) for (int c = 0; c < 3; c++) grow(&box, t[i].corner[c], t[i].corner[c]);
	for (int a = 0; a < 3; a++) box.low[a] -= PAST, box.high[a] += PAST;
	return box;
}

// Takes out the triangles that have no area once stored; the box round the rest can then be smaller, which changes the steps.
static uint32_t without_thin(ViTriangle *t, uint32_t count, Box *box) {
	for (;;) {
		uint32_t kept = 0;
		*box = box_round(t, count);
		for (uint32_t i = 0; i < count; i++) {
			uint64_t packed[3];
			for (int c = 0; c < 3; c++) packed[c] = packed_corner(t[i].corner[c], box);
			if (!is_thin(packed)) t[kept++] = t[i];
		}
		if (kept == count || !kept) return kept;
		count = kept;
	}
}

static int by_number(const void *a, const void *b) {
	uint64_t p = *(const uint64_t *)a, q = *(const uint64_t *)b;
	return p < q ? -1 : p > q;
}

static int by_side(const void *a, const void *b) {
	const Side *p = a, *q = b;
	if (p->low != q->low) return p->low - q->low;
	if (p->high != q->high) return p->high - q->high;
	if (p->backwards != q->backwards) return p->backwards - q->backwards;
	return p->triangle - q->triangle;
}

static void normal_of(const ViTriangle *t, float n[3]) {
	const float *p = t->corner[0], *q = t->corner[1], *r = t->corner[2];
	float length = 0;
	for (int a = 0; a < 3; a++) {
		int b = (a + 1) % 3, c = (a + 2) % 3;
		n[a] = (q[b] - p[b]) * (r[c] - p[c]) - (q[c] - p[c]) * (r[b] - p[b]), length += n[a] * n[a];
	}
	length = length > 0 ? sqrtf(length) : 1;
	for (int a = 0; a < 3; a++) n[a] /= length;
}

// The angle at the side two triangles share, 255 for half a turn; 0 for a flat or a hollow one.
static uint8_t angle_at(const ViTriangle *t, const Side *p, const Side *q) {
	float n[3], m[3], along = 0, beyond = 0;
	normal_of(&t[p->triangle], n), normal_of(&t[q->triangle], m);
	const float *far = t[q->triangle].corner[(q->side + 2) % 3], *near = t[p->triangle].corner[p->side];
	for (int a = 0; a < 3; a++) along += n[a] * m[a], beyond += n[a] * (far[a] - near[a]);
	float turn = acosf(fmaxf(-1, fminf(1, along))) * 255 / (float)M_PI;
	return beyond < 0 && turn >= 0.1f ? (uint8_t)fmaxf(1, fminf(254, turn)) : 0;
}

static void join_sides(const ViTriangle *t, Row *rows, uint32_t count) {
	Side *sides = malloc(3 * (size_t)count * sizeof *sides);
	for (uint32_t i = 0; i < count; i++)
		for (int s = 0; s < 3; s++) {
			uint16_t from = rows[i].corner[s], to = rows[i].corner[(s + 1) % 3];
			sides[3 * i + s] = (Side){from < to ? from : to, from < to ? to : from, (uint16_t)i, (uint8_t)s, from > to};
			rows[i].next[s] = NO_NEIGHBOUR, rows[i].angle[s] = OWN_SIDE;
		}
	qsort(sides, 3 * (size_t)count, sizeof *sides, by_side);
	for (uint32_t start = 0, end; start < 3 * count; start = end) {
		uint32_t back = start;
		for (end = start; end < 3 * count && sides[end].low == sides[start].low && sides[end].high == sides[start].high; end++) back += !sides[end].backwards;
		for (uint32_t p = start, q = back; p < back && q < end; p++, q++) {
			uint8_t angle = angle_at(t, &sides[p], &sides[q]);
			rows[sides[p].triangle].next[sides[p].side] = sides[q].triangle, rows[sides[p].triangle].angle[sides[p].side] = angle;
			rows[sides[q].triangle].next[sides[q].side] = sides[p].triangle, rows[sides[q].triangle].angle[sides[q].side] = angle;
		}
	}
	free(sides);
}

static size_t add_corners(ViBlock *out, const ViTriangle *t, Row *rows, uint32_t count, const Box *box, uint32_t *corner_count) {
	uint64_t *packed = malloc(3 * (size_t)count * sizeof *packed);
	for (uint32_t i = 0; i < 3 * count; i++) packed[i] = packed_corner(t[i / 3].corner[i % 3], box);
	qsort(packed, 3 * (size_t)count, sizeof *packed, by_number);
	uint32_t n = 0;
	for (uint32_t i = 0; i < 3 * count; i++) if (!i || packed[i] != packed[n - 1]) packed[n++] = packed[i];
	for (uint32_t i = 0; i < 3 * count; i++) {
		uint64_t key = packed_corner(t[i / 3].corner[i % 3], box);
		rows[i / 3].corner[i % 3] = (uint16_t)((uint64_t *)bsearch(&key, packed, n, sizeof key, by_number) - packed);
	}
	size_t at = vi_block_add(out, 6 * (size_t)n);
	for (uint32_t i = 0; i < n; i++) vi_put(out, at + 6 * (size_t)i, &packed[i], 6);
	free(packed);
	*corner_count = n;
	return at;
}

static void add_materials(ViBlock *out, size_t mesh, const ViTriangle *t, uint32_t count) {
	uint64_t list[MOST_MATERIALS];
	uint32_t n = 0;
	size_t each = vi_block_add(out, count);
	for (uint32_t i = 0; i < count; i++) {
		uint32_t k = 0;
		while (k < n && list[k] != t[i].material) k++;
		if (k == n && n < MOST_MATERIALS) list[n++] = t[i].material;
		out->data[each + i] = k < n ? k : 0;
	}
	size_t materials = vi_block_add(out, 8 * (size_t)n);
	vi_put(out, materials, list, 8 * (size_t)n);
	vi_point(out, mesh + MATERIALS, materials), vi_point(out, mesh + ROW_MATERIALS, each), out->data[mesh + MATERIAL_COUNT] = n;
}

static uint32_t add_mesh(ViBlock *out, ViTriangle *t, uint32_t count, Child *child) {
	Box box;
	float middle[3], furthest = 0;
	uint32_t corner_count;
	count = without_thin(t, count, &box);
	if (!count) return 0;
	Tree tree = tree_over(t, count, IN_LEAF);
	Row *rows = malloc(count * sizeof *rows);
	size_t mesh = vi_block_add(out, MESH), corners = add_corners(out, t, rows, count, &box, &corner_count);
	join_sides(t, rows, count);
	size_t table = vi_block_add(out, (size_t)ROW * count);
	for (uint32_t i = 0; i < count; i++) {
		vi_put(out, table + ROW * (size_t)i, rows[i].angle, 3);                 // and 0, the number of a triangle, after them
		vi_put(out, table + ROW * (size_t)i + 4, rows[i].corner, 6), vi_put(out, table + ROW * (size_t)i + 10, rows[i].next, 6);
	}
	add_materials(out, mesh, t, count);
	for (int a = 0; a < 3; a++) middle[a] = middle_of(&box, a);
	for (uint32_t i = 0; i < 3 * count; i++) {
		const float *p = t[i / 3].corner[i % 3];
		furthest = fmaxf(furthest, hypotf(hypotf(p[0] - middle[0], p[1] - middle[1]), p[2] - middle[2]));
	}
	add_head(out, mesh, MESH_KIND, &box, furthest + MARGIN);
	put_floats(out, mesh + STEP, step_of(&box, 0), step_of(&box, 1), step_of(&box, 2), MARGIN / 2 / STEPS), put_floats(out, mesh + MIDDLE, middle[0], middle[1], middle[2], MARGIN / 2);
	vi_put32(out, mesh + VERTEX_COUNT_AGAIN, corner_count), vi_put32(out, mesh + VERTEX_COUNT, corner_count), vi_put32(out, mesh + ROW_COUNT, count);
	out->data[mesh + HAS_TREE] = 1;
	vi_point(out, mesh + VERTICES, corners), vi_point(out, mesh + ROWS, table);
	size_t nodes = add_tree(out, &box, &tree);
	vi_point(out, mesh + MESH_TREE, nodes);
	*child = (Child){mesh, box, {middle[0], middle[1], middle[2]}};
	free(rows), free(tree.nodes);
	return count;
}

// The tree over the children, one a leaf: made as if each was a triangle with its box.
static size_t add_root_tree(ViBlock *out, const Box *box, const Child *children, uint32_t count) {
	ViTriangle *stand_ins = calloc(count, sizeof *stand_ins);
	for (uint32_t i = 0; i < count; i++) {
		memcpy(stand_ins[i].corner[0], children[i].box.low, 12), memcpy(stand_ins[i].corner[1], children[i].box.high, 12), memcpy(stand_ins[i].corner[2], children[i].box.high, 12);
		stand_ins[i].material = i;
	}
	Tree tree = tree_over(stand_ins, count, 1);
	for (uint32_t i = 0; i < tree.count; i++) if (tree.nodes[i].count) tree.nodes[i].first = stand_ins[tree.nodes[i].first].material;
	size_t at = add_tree(out, box, &tree);
	free(stand_ins), free(tree.nodes);
	return at;
}

static void add_children(ViBlock *out, size_t root, const Child *children, uint32_t count) {
	static const float UNTURNED[16] = {1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0};
	size_t list = vi_block_add(out, 8 * (size_t)count), matrices = vi_block_add(out, (size_t)MATRIX * count), flags = vi_block_add(out, 16 * (size_t)count);
	Box box = NOTHING;
	float mean[3] = {0}, spread[3] = {0}, size = 0;
	for (uint32_t i = 0; i < count; i++) {
		vi_point(out, list + 8 * (size_t)i, children[i].at), vi_put(out, matrices + MATRIX * (size_t)i, UNTURNED, MATRIX);
		vi_put64(out, flags + 16 * (size_t)i, SOLID_PIECE), vi_put64(out, flags + 16 * (size_t)i + 8, SOLID_MEETS);
		grow(&box, children[i].box.low, children[i].box.high);
		for (int a = 0; a < 3; a++) mean[a] += children[i].middle[a] / count;
	}
	for (int a = 0; a < 3; a++) {
		size += (box.high[a] - box.low[a]) * (box.high[a] - box.low[a]);
		for (uint32_t i = 0; i < count; i++) spread[a] += (children[i].middle[a] - mean[a]) * (children[i].middle[a] - mean[a]) / count;
	}
	add_head(out, root, ROOT_KIND, &box, sqrtf(size) / 2);
	put_floats(out, root + MASS_CENTRE, mean[0], mean[1], mean[2], 0);
	put_floats(out, root + INERTIA, 1 + spread[1] + spread[2], 1 + spread[0] + spread[2], 1 + spread[0] + spread[1], count);
	vi_point(out, root + CHILDREN, list), vi_point(out, root + MATRICES, matrices), vi_point(out, root + MATRICES_AGAIN, matrices), vi_point(out, root + CHILD_FLAGS, flags);
	vi_put16(out, root + CHILD_COUNT, count), vi_put16(out, root + CHILD_COUNT + 2, count), vi_put16(out, root + CHILD_COUNT + 4, 5);
	if (count < TREE_FROM) return;
	size_t tree = add_root_tree(out, &box, children, count);
	vi_point(out, root + ROOT_TREE, tree);
}

// Puts a shape made of the triangles after what is there. Returns how many were written; *root: where it is.
static uint32_t add_shape(ViBlock *block, ViTriangle *t, uint32_t count, size_t *root) {
	*root = vi_block_add(block, ROOT);
	Tree pieces = tree_over(t, count, IN_MESH);
	Child *children = malloc(pieces.count * sizeof *children);
	uint32_t written = 0, child_count = 0;
	for (uint32_t i = 0; i < pieces.count; i++) {
		if (!pieces.nodes[i].count) continue;
		uint32_t added = add_mesh(block, t + pieces.nodes[i].first, pieces.nodes[i].count, &children[child_count]);
		written += added, child_count += added > 0;
	}
	if (child_count) add_children(block, *root, children, child_count);
	free(children), free(pieces.nodes);
	return written;
}

// Fills the last page up if something lies across its start. Returns in how many pieces the game loads the block.
static uint8_t close_block(ViBlock *block) {
	size_t rest = block->size % VI_PAGE;
	if (rest && block->across == block->size - rest) vi_block_add(block, VI_PAGE - rest), rest = 0;
	return rest && block->size > VI_PAGE ? 2 : 1;
}

uint32_t vi_collision_write(ViFile *out, ViTriangle *t, uint32_t count) {
	memset(out, 0, sizeof *out);
	if (!count || count > VI_MOST_TRIANGLES) return 0;
	ViBlock block = {0};
	size_t root;
	uint32_t written = add_shape(&block, t, count, &root);
	size_t page_map = vi_block_add(&block, PAGE_MAP);
	vi_point(&block, root + 8, page_map);
	uint8_t pieces = close_block(&block);
	block.data[page_map + 8] = pieces;
	if (written) *out = (ViFile){block.data, block.size, block.size}; else free(block.data);
	return written;
}

uint32_t vi_model_add_collision(ViFile *model, ViTriangle *t, uint32_t count) {
	enum { MODEL_PAGE_MAP = 0x08, MODEL_COLLISION = 0xC8 };
	if (!count || count > VI_MOST_TRIANGLES) return 0;
	size_t graphics = model->size - model->system_size, root;
	ViBlock system = {malloc(model->system_size), model->system_size, model->system_size, 0};
	memcpy(system.data, model->data, model->system_size);
	uint32_t written = add_shape(&system, t, count, &root);
	if (!written) return free(system.data), 0;
	vi_point(&system, MODEL_COLLISION, root);
	uint64_t page_map;
	uint8_t pieces = close_block(&system);
	memcpy(&page_map, system.data + MODEL_PAGE_MAP, 8);
	system.data[page_map - VI_SYSTEM + 8] = pieces;
	uint8_t *data = malloc(system.size + graphics);
	memcpy(data, system.data, system.size), memcpy(data + system.size, model->data + model->system_size, graphics);
	free(system.data), free(model->data);
	*model = (ViFile){data, system.size + graphics, system.size};
	return written;
}
