#ifndef RF2_RUNTIME_STEP_PREPARE_H
#define RF2_RUNTIME_STEP_PREPARE_H
#include "rf2_runtime_core.h"
#ifdef __cplusplus
extern "C" {
#endif

#define RF2_STEP_PREPARE_HEADER_SIZE 0x1408u
typedef struct {
    rf2_rt_ring ring;
    double mass, carcass_temperature, rotation_squared;
    double cached_inertia[3], force[3], torque[3];
    float runtime52[52];
    uint8_t header[RF2_STEP_PREPARE_HEADER_SIZE];
} rf2_step_prepared;

/* Enabled R1 step prefix, before collision/sector/contact work. lookup is an
 * immutable previously validated table with explicit admitted boundary policy.
 * Query uses OLD omega, then inertia replacement preserves updated omega.
 * No drift or force integration. The full header is copied, preserving every
 * unwritten byte; output is unchanged on failure. Input may alias old output.
 * Returns 0 success, -1 invalid input, -2 nonfinite/invalid computation,
 * -3 lookup query rejected. Raw ring packing is shared with step_finish. */
RF2_RT_API int rf2_rt_step_prepare(const rf2_rt_lookup *lookup, double base_mass,
    const rf2_rt_ring *prior, const rf2_rt_gas *gas,
    const uint8_t *prior_header, size_t header_size, rf2_step_prepared *out);

#ifdef __cplusplus
}
#endif
#endif
