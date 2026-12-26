// A skeleton of one bone: the game moves an object only if its model has a skeleton, though the object moves as a whole.
#pragma once
#include "vi_model.h"

// Adds it to a finished model. name: of the bone, as the game's own have the model's.
void vi_model_add_skeleton(ViFile *model, const char *name);
