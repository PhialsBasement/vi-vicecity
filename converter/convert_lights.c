// Lists the lights that GTA IV's models carry. A model that comes apart has none in its file: lamps.tsv has those of the street lamps.
// usage: convert_lights UNPACKED CITY.tsv OUT      writes OUT/lights.tsv: model, type (1 point, 2 spot), x y z, direction x y z,
//        red green blue, intensity, reach (metres), inner and outer cone (degrees from the middle)
#include "city_list.h"
#include "iv_file.h"
#include "iv_resource.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { PATH = 1024, DRAWABLE_SIZE = 0x88, LIGHTS = 0x80, LIGHT_COUNT = 0x84, MOST_LIGHTS = 256 };
// A light's fields; its colour is red, green, blue.
enum { POSITION = 0x04, DIRECTION = 0x10, COLOUR = 0x28, INTENSITY = 0x38, REACH = 0x3C, INNER = 0x44, OUTER = 0x48, TYPE = 0x5B, LIGHT_SIZE = 0x6C };
enum { POINT = 1, SPOT = 2 };

static int by_model(const void *a, const void *b) { return strcmp(((const CityItem *)a)->model, ((const CityItem *)b)->model); }

static int is_good(const float *values, int count) {
	for (int i = 0; i < count; i++) if (!isfinite(values[i])) return 0;
	return 1;
}

static int write_light(FILE *out, const char *model, const uint8_t *light) {
	float place[6], strength[2], cone[2];
	memcpy(place, light + POSITION, 12), memcpy(place + 3, light + DIRECTION, 12), memcpy(strength, light + INTENSITY, 8), memcpy(cone, light + INNER, 8);
	int type = light[TYPE];
	if ((type != POINT && type != SPOT) || !is_good(place, 6) || !is_good(strength, 2) || !is_good(cone, 2) || strength[0] <= 0 || strength[1] <= 0) return 0;
	if (type == POINT) cone[0] = cone[1] = 0;
	fprintf(out, "%s\t%d\t%.4f\t%.4f\t%.4f\t%.5f\t%.5f\t%.5f\t%u\t%u\t%u\t%.4g\t%.4g\t%.4g\t%.4g\n", model, type, place[0], place[1], place[2], place[3], place[4], place[5],
		light[COLOUR], light[COLOUR + 1], light[COLOUR + 2], strength[0], strength[1], cone[0], cone[1]);
	return 1;
}

int main(int argc, char **argv) {
	if (argc != 4) return fprintf(stderr, "usage: convert_lights UNPACKED CITY.tsv OUT\n"), 2;
	City city;
	char path[PATH];
	if (!city_read(&city, argv[2])) return fprintf(stderr, "cannot read %s\n", argv[2]), 1;
	snprintf(path, sizeof path, "%s/lights.tsv", argv[3]);
	FILE *out = fopen(path, "w");
	if (!out) return perror(path), 1;
	qsort(city.items, city.count, sizeof *city.items, by_model);
	long models = 0, lights = 0, left_out = 0;
	for (uint32_t i = 0; i < city.count; i++) {
		if (i && !strcmp(city.items[i].model, city.items[i - 1].model)) continue;
		size_t size;
		IvResource resource;
		snprintf(path, sizeof path, "%s/wdr/%s.wdr", argv[1], city.items[i].model);
		uint8_t *file = iv_file_read(path, &size);
		if (!file || !iv_resource_open(&resource, file, size)) { free(file); continue; }
		free(file);
		if (resource.size >= DRAWABLE_SIZE) {
			uint32_t pointer;
			uint16_t count;
			memcpy(&pointer, resource.data + LIGHTS, 4), memcpy(&count, resource.data + LIGHT_COUNT, 2);
			const uint8_t *list = count && count <= MOST_LIGHTS ? iv_at(&resource, pointer, (size_t)count * LIGHT_SIZE) : NULL;
			models += list != NULL;
			for (uint16_t k = 0; list && k < count; k++)
				if (write_light(out, city.items[i].model, list + k * LIGHT_SIZE)) lights++; else left_out++;
		}
		iv_resource_close(&resource);
	}
	free(city.items);
	if (fclose(out)) return perror("lights.tsv"), 1;
	printf("%ld lights of %ld models; %ld left out\n", lights, models, left_out);
	return 0;
}
