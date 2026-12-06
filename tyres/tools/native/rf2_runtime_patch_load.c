#include "rf2_runtime_patch_load.h"

#include <float.h>
#include <math.h>

int rf2_rt_patch_load_validate(const float table[1716])
{
    if (!table) {
        return -1;
    }
    for (int i = 0; i < 1716; ++i) {
        if (!isfinite(table[i])) {
            return -1;
        }
    }
    return 0;
}

static double clamp(double value, double lower, double upper)
{
    const double limited = value < upper ? value : upper;
    return limited > lower ? limited : lower;
}

static int nonnegative_index(double value, int limit)
{
    if (value <= 0.0) {
        return 0;
    }
    if (value >= limit) {
        return limit;
    }
    return (int)value;
}

int rf2_rt_patch_half_load(double depth, int state_code,
    const double tangent[3], const double direction[3],
    const rf2_patch_load_controls *controls, const float table[1716],
    const int indices[5], const float weights[5], rf2_patch_load_result *out)
{
    if (!out || !isfinite(depth) || state_code < 0 || state_code > 2) {
        return -1;
    }
    rf2_patch_load_result result = {0};
    if (depth <= 0.0 && state_code == 0) {
        result.half_load = -(double)FLT_MAX;
        *out = result;
        return 0;
    }
    if (!tangent || !direction || !controls || !table || !indices || !weights ||
        !isfinite(controls->angle_min) || !isfinite(controls->angle_max) ||
        !isfinite(controls->depth_inverse) || !isfinite(controls->angle_inverse)) {
        return -1;
    }
    for (int axis = 0; axis < 5; ++axis) {
        if (!isfinite(weights[axis]) ||
            (indices[axis] != 1 + 2 * axis && indices[axis] != 2 + 2 * axis)) {
            return -1;
        }
    }
    result.s = ((tangent[1] * direction[1] + tangent[0] * direction[0]) +
                tangent[2] * direction[2]) * controls->angle_inverse + 6.0;
    result.q = depth * controls->depth_inverse;
    if (!isfinite(result.s) || !isfinite(result.q)) {
        return -2;
    }
    result.lookup = 1;
    result.lateral_index = nonnegative_index(result.s, 11);
    result.depth_index = nonnegative_index(result.q, 10);
    result.fraction = clamp(result.s - result.lateral_index,
                            controls->angle_min, controls->angle_max);
    result.depth_fraction = clamp(result.q - result.depth_index, -30.0, 20.0);
    const int base = (13 * result.depth_index + result.lateral_index) * 11;
    static const int offsets[] = {0, 11, 143, 154};
    for (int corner = 0; corner < 4; ++corner) {
        const int offset = base + offsets[corner];
        result.corner_offsets[corner] = offset;
        for (int axis = 0; axis < 5; ++axis) {
            const float rounded = weights[axis] * table[offset + indices[axis]];
            result.corner_contributions[corner][axis] = (double)rounded;
        }
        double value = result.corner_contributions[corner][0] + (double)table[offset];
        for (int axis = 1; axis < 5; ++axis) {
            value = value + result.corner_contributions[corner][axis];
        }
        result.corners[corner] = value;
    }
    result.low = (result.corners[1] - result.corners[0]) * result.fraction + result.corners[0];
    result.high = (result.corners[3] - result.corners[2]) * result.fraction + result.corners[2];
    result.half_load = ((result.high - result.low) * result.depth_fraction + result.low) * 0.5;
    if (!isfinite(result.low) || !isfinite(result.high) || !isfinite(result.half_load)) {
        return -2;
    }
    *out = result;
    return 0;
}
