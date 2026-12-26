// The parts of a model that a door shares with it.
#pragma once
#include "vi_block.h"
#include "vi_geometry.h"

// Fills in a drawable that is there: its box, materials and meshes, which are added to the two blocks. It gets one level of detail.
void vi_drawable_fill(ViBlock *system, ViBlock *graphics, size_t drawable, const ViGeometry *geometries, const ViMesh *meshes, uint32_t mesh_count,
	const ViMaterial *materials, uint32_t material_count);
// Call it last: adds the page map, which says in how many pieces the game loads the two blocks, and points to it from `at`.
void vi_page_map_add(ViBlock *system, ViBlock *graphics, size_t at);
