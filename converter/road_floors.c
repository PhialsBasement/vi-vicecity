#include "road_floors.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>

static const float REACH = 2.5f;                  // metres up or down: how far off a floor may be
static const float STEEPEST = 0.7f;               // the least upward part of a floor's normal

static int by_x(const void *a, const void *b) {
	float d = ((const RoadPoint *)a)->position[0] - ((const RoadPoint *)b)->position[0];
	return (d > 0) - (d < 0);
}

static int by_line(const void *a, const void *b) { return ((const RoadPoint *)a)->line - ((const RoadPoint *)b)->line; }

int road_points_read(RoadPoint **out, const char *path) {
	FILE *f = fopen(path, "r");
	if (!f) return -1;
	int count = 0;
	RoadPoint point = {0};
	*out = NULL;
	while (fscanf(f, "%f %f %f", &point.position[0], &point.position[1], &point.position[2]) == 3) {
		if (!(count & (count - 1))) *out = realloc(*out, (count ? 2 * (size_t)count : 1) * sizeof **out);
		point.line = count, (*out)[count++] = point;
	}
	fclose(f);
	if (count) qsort(*out, count, sizeof **out, by_x);
	return count;
}

// The height of the triangle at x, y. Returns 0 when that is outside of it or it is no floor.
static int height_at(const ViTriangle *t, float x, float y, float *height) {
	const float *a = t->corner[0], *b = t->corner[1], *c = t->corner[2];
	float u[3] = {b[0] - a[0], b[1] - a[1], b[2] - a[2]}, v[3] = {c[0] - a[0], c[1] - a[1], c[2] - a[2]};
	float n[3] = {u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]};
	if (fabsf(n[2]) < STEEPEST * sqrtf(n[0] * n[0] + n[1] * n[1] + n[2] * n[2]) || n[2] == 0) return 0;
	float s = ((x - a[0]) * v[1] - (y - a[1]) * v[0]) / n[2], r = (u[0] * (y - a[1]) - u[1] * (x - a[0])) / n[2];
	if (s < 0 || r < 0 || s + r > 1) return 0;
	*height = a[2] + s * u[2] + r * v[2];
	return 1;
}

// The first point with at least this x.
static int first_from(const RoadPoint *points, int count, float x) {
	int low = 0;
	while (low < count) {
		int middle = (low + count) / 2;
		if (points[middle].position[0] < x) low = middle + 1;
		else count = middle;
	}
	return low;
}

void road_points_try(RoadPoint *points, int count, const ViTriangle *t) {
	float west = fminf(t->corner[0][0], fminf(t->corner[1][0], t->corner[2][0])), east = fmaxf(t->corner[0][0], fmaxf(t->corner[1][0], t->corner[2][0]));
	for (int i = first_from(points, count, west); i < count && points[i].position[0] <= east; i++) {
		RoadPoint *p = &points[i];
		float height;
		if (!height_at(t, p->position[0], p->position[1], &height)) continue;
		float off = fabsf(height - p->position[2]);
		if (off > REACH || (p->found && off >= fabsf(p->floor - p->position[2]))) continue;
		p->floor = height, p->found = 1;
	}
}

int road_points_write(RoadPoint *points, int count, const char *path) {
	if (count) qsort(points, count, sizeof *points, by_line);
	FILE *f = fopen(path, "w");
	if (!f) return 0;
	for (int i = 0; i < count; i++) points[i].found ? fprintf(f, "%.3f\n", points[i].floor) : fprintf(f, "-\n");
	return !fclose(f);
}
