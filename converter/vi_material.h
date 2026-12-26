// The materials that Vice City is made of: the game's most used one, one for decals, one that glows, and one for light on a wall.
#pragma once
#include "vi_block.h"
#include "vi_model.h"

// Adds a material to a model's system part. Returns its offset.
size_t vi_material_add(ViBlock *system, const ViMaterial *material);
