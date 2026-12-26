// Writes collision of GTA VI (.zbn): a piece of the world made of triangles.
#pragma once
#include "vi_model.h"

typedef struct { float corner[3][3]; uint32_t material; } ViTriangle;      // material: from vi_material_number

enum { VI_MOST_TRIANGLES = 1 << 19 };    // of a file

// The number of a material, from its name in capitals.
uint32_t vi_material_number(const char *name);
// Puts the triangles in another order. Returns how many were written: thin ones are left out. The file is to be freed.
uint32_t vi_collision_write(ViFile *out, ViTriangle *triangles, uint32_t count);
// Gives a model collision that comes and goes with it; the triangles are in the model's own space. Returns how many it got.
uint32_t vi_model_add_collision(ViFile *model, ViTriangle *triangles, uint32_t count);
