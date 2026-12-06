#ifndef RF2_RUNTIME_PATCH_LOAD_H
#define RF2_RUNTIME_PATCH_LOAD_H

#include "rf2_runtime_core.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    double angle_min, angle_max, depth_inverse, angle_inverse;
} rf2_patch_load_controls;

typedef struct {
    int lookup, lateral_index, depth_index;
    int corner_offsets[4];
    double s, q, fraction, depth_fraction;
    double corner_contributions[4][5], corners[4], low, high, half_load;
} rf2_patch_load_result;

/* A prepared material table has 12 depth rows, 13 angle stations and 11
 * float32 lanes. Validate it once before issuing queries. Selected lanes are
 * one of the negative/positive contributions for each of the five axes. */
RF2_RT_API int rf2_rt_patch_load_validate(const float table[1716]);
RF2_RT_API int rf2_rt_patch_half_load(double depth, int state_code,
    const double tangent[3], const double direction[3],
    const rf2_patch_load_controls *controls, const float table[1716],
    const int indices[5], const float weights[5], rf2_patch_load_result *out);

#ifdef __cplusplus
}
#endif
#endif
