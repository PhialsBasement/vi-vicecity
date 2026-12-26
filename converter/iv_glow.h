// A texture of light: GTA IV's have their shape in the transparency, GTA VI's in the brightness.
#pragma once
#include "iv_texture.h"

// The same texture with its colours multiplied by its transparency, as DXT1; one without transparency is copied. Its data is to be freed.
IvTexture iv_glow_texture(const IvTexture *texture);
