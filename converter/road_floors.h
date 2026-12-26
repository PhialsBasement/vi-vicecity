// The height of the road under given points, from the city's collision.
#pragma once
#include "vi_collision.h"

typedef struct { float position[3], floor; int found, line; } RoadPoint;

// Reads x, y and z of a point from each line. Returns how many there are, or -1 when the file cannot be read; the points are to be freed.
// They are in the order of their x.
int road_points_read(RoadPoint **out, const char *path);
// Takes the triangle's height for the points that it is under or over, if it is the nearest to them yet.
void road_points_try(RoadPoint *points, int count, const ViTriangle *triangle);
// Writes a line for each point, in the order they were read: the height, or a dash without a floor nearby. Returns 0 when that fails.
int road_points_write(RoadPoint *points, int count, const char *path);
