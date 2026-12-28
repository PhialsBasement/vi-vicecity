# The tools that read Vice City NextGen. make BUILD=folder
BUILD ?= build
CFLAGS ?= -O2 -Wall -Wextra
WRITER = vi_model.c vi_skeleton.c vi_door.c vi_geometry.c vi_material.c vi_open.c vi_block.c
READER = iv_resource.c iv_text.c iv_file.c
TOOLS = iv_key iv_archive iv_census iv_texture_census iv_collision_census iv_city convert_models convert_textures convert_collision convert_lights iv_pictures iv_dump_model convert_vehicle

all: $(TOOLS:%=$(BUILD)/%)
$(BUILD):
	mkdir -p $@
$(BUILD)/iv_key: iv_key.c | $(BUILD)
	$(CC) $(CFLAGS) -o $@ $^ -lcrypto
$(BUILD)/iv_archive: iv_archive.c | $(BUILD)
	$(CC) $(CFLAGS) -Wno-deprecated-declarations -o $@ $^ -lcrypto
$(BUILD)/iv_census: iv_census.c iv_model.c $(READER) | $(BUILD)
	$(CC) $(CFLAGS) -o $@ $^ -lz -lm
$(BUILD)/iv_texture_census: iv_texture_census.c iv_texture.c $(READER) | $(BUILD)
	$(CC) $(CFLAGS) -o $@ $^ -lz
$(BUILD)/iv_pictures: iv_pictures.c iv_texture.c $(READER) | $(BUILD)
	$(CC) $(CFLAGS) -o $@ $^ -lz
$(BUILD)/convert_vehicle: convert_vehicle.c vi_geometry.c iv_file.c | $(BUILD)
	$(CC) $(CFLAGS) -o $@ $^ -lm
$(BUILD)/iv_dump_model: iv_dump_model.c iv_model.c $(READER) | $(BUILD)
	$(CC) $(CFLAGS) -o $@ $^ -lz -lm
$(BUILD)/iv_collision_census: iv_collision_census.c iv_collision.c $(READER) | $(BUILD)
	$(CC) $(CFLAGS) -o $@ $^ -lz -lm
$(BUILD)/iv_city: iv_city.c iv_placement.c iv_collision.c iv_model.c $(READER) | $(BUILD)
	$(CC) $(CFLAGS) -o $@ $^ -lz -lm
$(BUILD)/convert_models: convert_models.c iv_pieces.c iv_floating.c city_list.c states.c materials.c iv_placement.c iv_collision.c iv_model.c iv_texture.c vi_collision.c $(WRITER) $(READER) | $(BUILD)
	$(CC) $(CFLAGS) -fopenmp -o $@ $^ -lz -lm
$(BUILD)/convert_lights: convert_lights.c city_list.c iv_placement.c $(READER) | $(BUILD)
	$(CC) $(CFLAGS) -o $@ $^ -lz -lm
$(BUILD)/convert_textures: convert_textures.c vi_texture.c iv_glow.c iv_texture.c $(READER) | $(BUILD)
	$(CC) $(CFLAGS) -fopenmp -o $@ $^ -lz
$(BUILD)/convert_collision: convert_collision.c road_floors.c ground.c city_list.c states.c materials.c iv_placement.c iv_model.c iv_collision.c vi_collision.c vi_open.c vi_block.c $(READER) | $(BUILD)
	$(CC) $(CFLAGS) -fopenmp -o $@ $^ -lz -lm
