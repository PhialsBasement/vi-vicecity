// Texture names, as models and texture dictionaries spell them: "pack:/Name.dds" is "name".
#pragma once
#include "iv_resource.h"

enum { IV_NAME = 64 };
void iv_texture_name(const IvResource *resource, uint32_t text, char out[IV_NAME]);
