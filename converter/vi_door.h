// Writes a door that swings (resource version 3, .zft): a door of the game with another leaf. Its hinge and its physics stay.
#pragma once
#include "vi_model.h"

enum { VI_LEAF_BONE = 3 };       // the bone of the donor's leaf

// donor: prop_am_door_comind_11a_l; its bone DoorMoverLimit lets it turn, where a sliding door's lets it move. The meshes are hung on VI_LEAF_BONE, with the hinge at 0, 0 going up from z 0 and the leaf along x.
// Returns NULL, or what is wrong. The file is to be freed.
const char *vi_door_write(ViFile *out, const ViFile *donor, const ViMesh *meshes, uint32_t mesh_count, const ViMaterial *materials, uint32_t material_count);
