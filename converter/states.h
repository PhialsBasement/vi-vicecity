// The states of the city that the story changes, as states.tsv lists them: state, model, the name of its collision.
#pragma once
#include "iv_placement.h"

typedef struct { char state[IV_WORD], model[IV_WORD], collision[IV_WORD]; } StateModel;
typedef struct { StateModel *items; int count; } States;

int states_read(States *out, const char *path);
// The model's line, or NULL when it is always there.
const StateModel *states_find(const States *states, const char *model);
