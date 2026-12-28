// A thing to pick up, as Vice City shows them: in the middle of its own axes, large enough to be seen, and with a border that gives light.
#pragma once
#include "iv_model.h"

#define IV_BORDER_TEXTURE "vc_pinkk"          // make_border.py writes it

// Changes a model so. Leaves only its nearest level of detail.
void iv_make_floating(IvModel *model);
