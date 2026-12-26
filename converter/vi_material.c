#include "vi_material.h"

enum { SHADER = 0x40, S_NAME = 0x00, S_TAG = 0x04, S_SETTINGS = 0x08, S_TEXTURES = 0x10, S_PARAMETERS = 0x20, S_PASS = 0x38 };
enum { TEXTURE = 0x50, T_KIND = 0x10, IN_A_STORE = 0x980, T_NAME = 0x30, T_ONE = 0x3C, T_ALL = 0x40, NAME_NODES = 0x20, HASH_TAG = 5, NUMBER_TAG = 6 };
enum { SETTINGS_TAIL = 0x10, NONE = -1 };
static const uint32_t ATEM = 0x6D657461;
// Textures of the game that this material has when it has none of its own, by how many of its uses have them.
static const uint64_t PLAIN_SECOND = 0x59932052CC65CBEE, PLAIN_SPECULAR = 0xAA3EEFF23A15DC75, PLAIN_BUMP = 0x984614F3CA6C6FD5;

// What a material can be told: a name's hash, and where its value is. The same in every use of it.
static const uint32_t SURFACE_PARAMETERS[][2] = {
	{0xC8E8C282, 0x00000000}, {0x739E3D0D, 0x00000004}, {0x2C8D7182, 0x00000008}, {0x0CD27763, 0x0000000C},
	{0xC6F46E79, 0x00000010}, {0x1E77BF4C, 0x00000014}, {0xFDD796CF, 0x00800003}, {0x98C98378, 0x00400803},
	{0xBCDFE0E9, 0x00400C03}, {0x58A8634F, 0x00401003}, {0x52894254, 0x00401403}, {0x73099393, 0x00401803},
	{0x8F296EC1, 0x00401C03}, {0x5269C0C9, 0x00402003}, {0xB5FE3ACB, 0x00402403}, {0x8B8582AC, 0x00402803},
	{0x7C379C56, 0x00402C03}, {0xFF11711D, 0x00C03003}, {0xF08653A5, 0x01004003}, {0x48A892C5, 0x00405003},
	{0x9FE5F2B2, 0x00405403}, {0xD6659424, 0x00405803}, {0x3E9E055F, 0x00405C03}, {0x37120671, 0x00406003},
	{0x3942822D, 0x00406403}, {0x1B5A9556, 0x00406803}, {0xF6712B81, 0x00406C03}, {0xC68DC426, 0x00407003},
	{0xE9437406, 0x00407403}, {0xC48F7509, 0x00407803}, {0x80C30539, 0x00407C03}, {0xA6934C16, 0x00408003},
	{0xA31BF40F, 0x00408403}, {0x5CE9B178, 0x00408803}, {0x042A8B79, 0x00408C03}, {0xD87B4F49, 0x00409003},
	{0xFB382D27, 0x00409403}, {0x381999F3, 0x00409803}, {0x73511514, 0x00409C03}, {0xB1B16AAF, 0x00C0A003},
	{0x088A4EF3, 0x0040AC03}, {0x6022028B, 0x0100B003}, {0x8FA99D25, 0x0040C003}, {0x24FFD0A6, 0x0040C403},
	{0xA0C4E2D4, 0x0040C803}, {0x5698FF22, 0x0040CC03}, {0xC21F39D4, 0x0040D003}, {0xC5101D8D, 0x0040D403},
	{0x7068D742, 0x0040D803}, {0xA2B41C3C, 0x0040DC03}, {0x0A5F0620, 0x0040E003}, {0x85FFF0BD, 0x0040E403},
	{0x8AA471C5, 0x0040E803}, {0xB4830056, 0x0040EC03}, {0xA6B9E97A, 0x00C0F003},
};
static const uint32_t DECAL_PARAMETERS[][2] = {
	{0xC8E8C282, 0x00000000}, {0x2C8D7182, 0x00000004}, {0x0CD27763, 0x00000008}, {0xC6F46E79, 0x0000000C},
	{0x1E77BF4C, 0x00000010}, {0x739E3D0D, 0x00000014}, {0xFDD796CF, 0x00800003}, {0x98C98378, 0x00400803},
	{0xBCDFE0E9, 0x00400C03}, {0x58A8634F, 0x00401003}, {0x52894254, 0x00401403}, {0x8F296EC1, 0x00401803},
	{0xB5FE3ACB, 0x00401C03}, {0x8B8582AC, 0x00402003}, {0x7C379C56, 0x00402403}, {0xFF11711D, 0x00C03003},
	{0xF08653A5, 0x01004003}, {0x48A892C5, 0x00405003}, {0x9FE5F2B2, 0x00405403}, {0xD6659424, 0x00405803},
	{0x3E9E055F, 0x00405C03}, {0x37120671, 0x00406003}, {0x3942822D, 0x00406403}, {0x1B5A9556, 0x00406803},
	{0xF6712B81, 0x00406C03}, {0xC68DC426, 0x00407003}, {0x80C30539, 0x00407403}, {0xA6934C16, 0x00407803},
	{0xA31BF40F, 0x00407C03}, {0x5CE9B178, 0x00408003}, {0x042A8B79, 0x00408403}, {0xD87B4F49, 0x00408803},
	{0xFB382D27, 0x00408C03}, {0x381999F3, 0x00409003}, {0x73511514, 0x00409403}, {0xB1B16AAF, 0x00C0A003},
	{0xC6313E07, 0x0040AC03}, {0xBE729063, 0x0040B003}, {0x89597F62, 0x0040B403}, {0x6022028B, 0x0100C003},
	{0x8FA99D25, 0x0040D003}, {0x24FFD0A6, 0x0040D403}, {0xA0C4E2D4, 0x0040D803}, {0x5698FF22, 0x0040DC03},
	{0xC21F39D4, 0x0040E003}, {0xC5101D8D, 0x0040E403}, {0x7068D742, 0x0040E803}, {0xA2B41C3C, 0x0040EC03},
	{0x0A5F0620, 0x0040F003}, {0x85FFF0BD, 0x0040F403}, {0x8AA471C5, 0x0040F803}, {0xB4830056, 0x0040FC03},
	{0xA6B9E97A, 0x00C10003},
};
static const uint32_t GLOWING_PARAMETERS[][2] = {
	{0xC8E8C282, 0x00000000}, {0x739E3D0D, 0x00000004}, {0x2C8D7182, 0x00000008}, {0x0CD27763, 0x0000000C},
	{0xC6F46E79, 0x00000010}, {0x1E77BF4C, 0x00000014}, {0x8E0D63EE, 0x00000018}, {0xFDD796CF, 0x00800003},
	{0x98C98378, 0x00400803}, {0xBCDFE0E9, 0x00400C03}, {0x58A8634F, 0x00401003}, {0x52894254, 0x00401403},
	{0x5EEBED48, 0x00401803}, {0x823D5749, 0x00401C03}, {0x7AB0FD74, 0x00C02003}, {0xC0FEE36D, 0x00402C03},
	{0xA6FE2454, 0x00403003}, {0xAEE83FA0, 0x00803403}, {0xB20028F0, 0x00403C03}, {0x4126AC02, 0x00404003},
	{0xB3A71D58, 0x00404403}, {0x8F296EC1, 0x00404803}, {0x7FBC292C, 0x00404C03}, {0x5FCB8723, 0x00C05003},
	{0x38A869CC, 0x00405C03}, {0xBEF7962D, 0x00406003}, {0xB5FE3ACB, 0x00406403}, {0x8B8582AC, 0x00406803},
	{0x7C379C56, 0x00406C03}, {0xFF11711D, 0x00C07003}, {0xF08653A5, 0x01008003}, {0x48A892C5, 0x00409003},
	{0x9FE5F2B2, 0x00409403}, {0xD6659424, 0x00409803}, {0x3E9E055F, 0x00409C03}, {0x37120671, 0x0040A003},
	{0x3942822D, 0x0040A403}, {0x1B5A9556, 0x0040A803}, {0xF6712B81, 0x0040AC03}, {0xC68DC426, 0x0040B003},
	{0xE9437406, 0x0040B403}, {0x80C30539, 0x0040B803}, {0xA6934C16, 0x0040BC03}, {0xA31BF40F, 0x0040C003},
	{0x5CE9B178, 0x0040C403}, {0x042A8B79, 0x0040C803}, {0xD87B4F49, 0x0040CC03}, {0xFB382D27, 0x0040D003},
	{0x381999F3, 0x0040D403}, {0x73511514, 0x0040D803}, {0xB1B16AAF, 0x00C0E003}, {0x088A4EF3, 0x0040EC03},
	{0x6022028B, 0x0100F003}, {0x8FA99D25, 0x00410003}, {0x24FFD0A6, 0x00410403}, {0xA0C4E2D4, 0x00410803},
	{0x5698FF22, 0x00410C03}, {0xC21F39D4, 0x00411003}, {0xC5101D8D, 0x00411403}, {0x7068D742, 0x00411803},
	{0xA2B41C3C, 0x00411C03}, {0x0A5F0620, 0x00412003}, {0x85FFF0BD, 0x00412403}, {0x8AA471C5, 0x00412803},
	{0xB4830056, 0x00412C03}, {0xA6B9E97A, 0x00C13003},
};
static const uint32_t WASH_PARAMETERS[][2] = {
	{0xF0659409, 0x00000000}, {0x8E0D63EE, 0x00000004}, {0x5EEBED48, 0x00400003}, {0x605D899E, 0x00400403}, {0x98C98378, 0x00400803},
};

typedef struct { uint16_t at; float value; } Setting;
// The settings that are not 0, at the value that most uses have.
static const Setting SURFACE_SETTINGS[] = {
	{0x0C, 0.6f}, {0x1C, -0.3f}, {0x30, 1}, {0x40, 1}, {0x44, 1}, {0x48, 1}, {0x50, 1}, {0x6C, 1}, {0x78, 1}, {0x84, 1}, {0x94, 2}, {0xA0, 1}, {0xA4, 1}, {0xA8, 1}, {0xB8, 24}, {0xBC, 24}, {0xC0, -1}, {0xC4, -1},
};
static const Setting DECAL_SETTINGS[] = {
	{0x0C, 0.6f}, {0x18, -0.3f}, {0x30, 1}, {0x40, 1}, {0x44, 1}, {0x48, 1}, {0x6C, 1}, {0x7C, 1}, {0x8C, 2}, {0x90, 1}, {0xA0, 1}, {0xA4, 1}, {0xA8, 1}, {0xAC, 1}, {0xB4, 1}, {0xC8, 24}, {0xCC, 24}, {0xD0, -1}, {0xD4, -1},
};
// Of what glows: its strength is each material's own; its colour is white, for the texture and the vertices have the colour.
static const Setting GLOWING_SETTINGS[] = {
	{0x0C, 0.2f}, {0x1C, -1}, {0x20, 1}, {0x24, 1}, {0x28, 1}, {0x2C, 1}, {0x34, 1}, {0x48, -0.3f}, {0x4C, 1.5f}, {0x50, 1}, {0x54, 1}, {0x58, 1}, {0x60, -1}, {0x70, 1}, {0x80, 1}, {0x84, 1}, {0x88, 1}, {0xAC, 1}, {0xC0, 1}, {0xD0, 2}, {0xE0, 1}, {0xE4, 1}, {0xE8, 1}, {0xF8, 24}, {0xFC, 24}, {0x100, -1}, {0x104, -1},
};
static const Setting WASH_SETTINGS[] = {{0x04, -1}, {0x08, -1}};

#define COUNT(array) (sizeof(array) / sizeof *(array))
typedef struct {
	uint32_t name, kind;
	const uint32_t (*parameters)[2];
	const Setting *settings;
	uint32_t parameter_count, setting_count, settings_end;   // settings_end: where the two closing words are
	int slots, diffuse, second, specular, bump, glow;        // how many texture slots, and which is what; the others are left empty
	uint16_t strength_at;                                    // of its glow, in its settings
} Kind;
// The game's most used material, solid or cut out, and the one for what lies on a surface and blends with it.
static const Kind SURFACE = {0xBCF03FC1, 0x01580000, SURFACE_PARAMETERS, SURFACE_SETTINGS, COUNT(SURFACE_PARAMETERS), COUNT(SURFACE_SETTINGS), 0xF8, 6, 0, 1, 4, 5, NONE, 0};
static const Kind DECAL = {0xE0B4C573, 0x01680000, DECAL_PARAMETERS, DECAL_SETTINGS, COUNT(DECAL_PARAMETERS), COUNT(DECAL_SETTINGS), 0x108, 6, 0, 5, 3, 4, NONE, 0};
// What gives light of its own: signs, bulbs, lit windows.
static const Kind GLOWING = {0xF119F925, 0x01A00000, GLOWING_PARAMETERS, GLOWING_SETTINGS, COUNT(GLOWING_PARAMETERS), COUNT(GLOWING_SETTINGS), 0x138, 7, 0, 1, 4, 5, 6, 0x18};
// Light on something else, such as neon's on a wall: it only adds to what is behind it.
static const Kind WASH = {0xF5BA53DA, 0x00480000, WASH_PARAMETERS, WASH_SETTINGS, COUNT(WASH_PARAMETERS), COUNT(WASH_SETTINGS), 0x18, 2, NONE, NONE, NONE, 0, 1, 0x00};

static size_t add_texture(ViBlock *s, uint64_t hash) {
	size_t texture = vi_block_add(s, TEXTURE), nodes = vi_block_add(s, NAME_NODES);
	vi_put32(s, nodes, NUMBER_TAG), vi_put32(s, nodes + 8, (uint32_t)hash);
	vi_put64(s, nodes + 0x10, (VI_SYSTEM + nodes) | HASH_TAG), vi_put64(s, nodes + 0x18, hash);
	vi_point(s, texture + T_NAME, nodes + 0x10);
	vi_put32(s, texture + T_KIND, IN_A_STORE);                       // without it the texture reads as empty: black, and all cut out
	vi_put32(s, texture + T_ONE, 0x00010001), vi_put32(s, texture + T_ALL, 0x000100FF), vi_put32(s, texture + T_ALL + 4, 0x00010000);
	return texture;
}

static size_t add_parameters(ViBlock *s, const Kind *kind) {
	const uint8_t head[8] = {1, kind->slots, 0, 0, kind->parameter_count, 0, 0, 8};
	size_t size = kind->parameter_count * sizeof *kind->parameters, at = vi_block_add(s, sizeof head + size);
	vi_put(s, at, head, sizeof head), vi_put(s, at + sizeof head, kind->parameters, size);
	return at;
}

static size_t add_settings(ViBlock *s, const Kind *kind, float glow) {
	size_t at = vi_block_add(s, kind->settings_end + SETTINGS_TAIL);
	vi_point(s, at, at + 8);                                         // the values follow the pointer to them
	for (uint32_t i = 0; i < kind->setting_count; i++) vi_put_float(s, at + 8 + kind->settings[i].at, kind->settings[i].value);
	if (kind->glow != NONE) vi_put_float(s, at + 8 + kind->strength_at, glow);
	vi_put32(s, at + kind->settings_end, 0xE4E4E4E4), vi_put32(s, at + kind->settings_end + 4, 0xFFAA5500);
	return at;
}

static const Kind *kind_of(const ViMaterial *material) {
	if (material->glow > 0) return material->pass == VI_SEE_THROUGH ? &WASH : &GLOWING;
	return material->pass == VI_DECAL ? &DECAL : &SURFACE;
}

static void put_texture(ViBlock *s, size_t textures, int slot, uint64_t hash, uint64_t plain) {
	if (slot != NONE) vi_point(s, textures + 8 * slot, add_texture(s, hash ? hash : plain));
}

size_t vi_material_add(ViBlock *s, const ViMaterial *material) {
	const Kind *kind = kind_of(material);
	size_t shader = vi_block_add(s, SHADER), textures = vi_block_add(s, 8 * (size_t)kind->slots);
	vi_put32(s, shader + S_NAME, kind->name), vi_put32(s, shader + S_TAG, ATEM);
	vi_point(s, shader + S_SETTINGS, add_settings(s, kind, material->glow)), vi_point(s, shader + S_TEXTURES, textures), vi_point(s, shader + S_PARAMETERS, add_parameters(s, kind));
	vi_put32(s, shader + S_PASS, kind->kind | material->pass << 8), vi_put32(s, shader + S_PASS + 4, 0xFF00 | 1u << material->pass);
	put_texture(s, textures, kind->diffuse, material->diffuse, material->diffuse);
	put_texture(s, textures, kind->second, 0, PLAIN_SECOND);
	put_texture(s, textures, kind->specular, material->specular, PLAIN_SPECULAR);
	put_texture(s, textures, kind->bump, material->bump, PLAIN_BUMP);
	put_texture(s, textures, kind->glow, material->diffuse, material->diffuse);
	return shader;
}
