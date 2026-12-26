// As in the 17 models of one bone among the 36 plain ones that stock scenes move; they differ only in the name and the three signatures.
#include "vi_skeleton.h"
#include "vi_names.h"
#include <stdio.h>
#include <string.h>

enum { MODEL_SKELETON = 0x18, SKELETON_SIZE = 0x80, BONE_SIZE = 0x50, MATRIX_SIZE = 0x40, TAG_SLOTS = 32, TAG_SLOT = 8, BONES_HEAD = 16 };
enum { REFERENCES = 0x10, SLOT_COUNT = 0x18, TAG_ROOM = 0x1C, TAGS = 0x20, BONES = 0x28, TO_BONE = 0x30, FROM_BONE = 0x38, PARENTS = 0x40, NAMES = 0x48, SIGNATURES = 0x60, COUNTS = 0x6C };
enum { BONE_TURN_W = 0x0C, BONE_HASH = 0x1C, BONE_SCALE = 0x20, BONE_NAME = 0x30, BONE_FREEDOMS = 0x40, BONE_RELATIVES = 0x44, BONE_COUNT = 0x4E };
enum { COUNT_FIELDS = 6, NAMES_HEAD = 10, NAMES_SIZE = 2, NAMES_REST = 8, LONGEST_NAME = 128 };
static const uint32_t FREEDOMS = 0x7C077, NONE = 0xFFFFFFFF;
static const uint16_t NO_BONE = 0xFFFF;
static const float ROW_1_END = 4, ROW_2_END = -3;            // unexplained numbers in the last column of the matrix from the bone

static size_t add_matrix(ViBlock *block) {
	size_t at = vi_block_add(block, MATRIX_SIZE);
	for (int i = 0; i < 3; i++) vi_put_float(block, at + 20 * i, 1);
	return at;
}

// Finds a bone by its tag, 0 for the root, and by its name's hash: each is in the slot of its last bits, or the next free one.
static size_t add_tags(ViBlock *block, uint32_t hash) {
	size_t at = vi_block_add(block, TAG_SLOTS * TAG_SLOT);
	uint32_t named = hash % TAG_SLOTS ? hash % TAG_SLOTS : 1;
	for (uint32_t slot = 1; slot < TAG_SLOTS; slot++) vi_put32(block, at + TAG_SLOT * slot, slot == named ? hash : NONE);
	return at;
}

// The number of bones stands in front of them: the game reads it when it destroys the skeleton with its model (sub_144FB05E0).
static size_t add_bone(ViBlock *block, uint32_t hash, size_t name) {
	size_t count = vi_block_add(block, BONES_HEAD + BONE_SIZE), at = count + BONES_HEAD;
	vi_put64(block, count, 1);
	vi_put_float(block, at + BONE_TURN_W, 1);
	vi_put32(block, at + BONE_HASH, hash);
	for (int axis = 0; axis < 3; axis++) vi_put_float(block, at + BONE_SCALE + 4 * axis, 1);
	vi_point(block, at + BONE_NAME, name);
	vi_put32(block, at + BONE_FREEDOMS, FREEDOMS), vi_put32(block, at + BONE_RELATIVES, NONE);
	vi_put16(block, at + BONE_COUNT, 1);
	return at;
}

static size_t add_names(ViBlock *block, const char *name) {
	size_t length = strlen(name) + 1, size = NAMES_HEAD + length, at = vi_block_add(block, size);
	vi_put16(block, at, 1), vi_put16(block, at + NAMES_SIZE, size), vi_put16(block, at + NAMES_REST, size - 4);
	vi_put(block, at + NAMES_HEAD, name, length);
	return at;
}

void vi_model_add_skeleton(ViFile *model, const char *name) {
	ViBlock system = vi_model_open(model);
	uint32_t hash = vi_joaat(name);
	size_t skeleton = vi_block_add(&system, SKELETON_SIZE), text = vi_block_add(&system, strlen(name) + 1);
	vi_put(&system, text, name, strlen(name) + 1);
	vi_put32(&system, skeleton + REFERENCES, 1), vi_put32(&system, skeleton + SLOT_COUNT, TAG_SLOTS), vi_put32(&system, skeleton + TAG_ROOM, 2);
	size_t tags = add_tags(&system, hash), bone = add_bone(&system, hash, text), to_bone = add_matrix(&system), from_bone = add_matrix(&system);
	for (int i = 0; i < 4; i++) vi_put_float(&system, to_bone + 48 + 4 * i, -0.0f);
	vi_put_float(&system, from_bone + 28, ROW_1_END), vi_put_float(&system, from_bone + 44, ROW_2_END), vi_put32(&system, from_bone + 60, hash);
	size_t parents = vi_block_add(&system, sizeof NO_BONE), names = add_names(&system, name);
	vi_put16(&system, parents, NO_BONE);
	const size_t parts[][2] = {{TAGS, tags}, {BONES, bone}, {TO_BONE, to_bone}, {FROM_BONE, from_bone}, {PARENTS, parents}, {NAMES, names}};
	for (size_t i = 0; i < sizeof parts / sizeof *parts; i++) vi_point(&system, skeleton + parts[i][0], parts[i][1]);
	for (int i = 0; i < 3; i++) {
		char signed_name[LONGEST_NAME];
		snprintf(signed_name, sizeof signed_name, "%s/%d", name, i);            // only has to be this skeleton's own
		vi_put32(&system, skeleton + SIGNATURES + 4 * i, vi_joaat(signed_name));
	}
	for (int i = 0; i < COUNT_FIELDS; i++) vi_put16(&system, skeleton + COUNTS + 2 * i, 1);
	vi_point(&system, MODEL_SKELETON, skeleton);
	vi_model_close(model, &system);
}
