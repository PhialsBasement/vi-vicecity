// Parts of a model by its pieces: triangles that hang together by their corners' places.
#pragma once
#include "iv_model.h"

typedef enum { IV_LOWER = 'l', IV_UPPER = 'u', IV_HUNG = 'h' } IvPieces;

// Leaves the pieces of the meshes on a bone that lie below its origin (IV_LOWER) or do not (IV_UPPER), or those pieces of a model with
// weights that hang on the bone alone (IV_HUNG). Gives the model the box of them. Returns 0 when there are none.
int iv_keep_pieces(IvModel *model, IvPieces kind, uint32_t bone);
