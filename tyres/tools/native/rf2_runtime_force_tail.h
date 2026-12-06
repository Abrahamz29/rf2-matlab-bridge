#ifndef RF2_RUNTIME_FORCE_TAIL_H
#define RF2_RUNTIME_FORCE_TAIL_H
#include "rf2_runtime_core.h"
#ifdef __cplusplus
extern "C" {
#endif

/* Call-local, zero-initialized, ordered in active-contact / bristle order.
 * Diagnostics precede history/dispatch gates; auxiliary_normal belongs to
 * initial_history, not to the damped diagnostic or tangential effective load. */
typedef struct {
    uint32_t f88;
    double load, damped_load, normal_torque[3];
} rf2_force_tail_accumulator;

typedef struct {
    uint32_t f88;
    double load, damped_load, axial_force, third_force;
    double normal_torque[3], axial_normal_torque, torque_after_tail[3];
} rf2_force_tail_result;

/* Boolean flags must be 0/1. increments_f88 is zero when initial_history
 * is absent/rejected. include_torque iff dispatch exists and branch != CLEAR;
 * activation is included. anchor is the returned dispatch state's anchor.
 * normal/anchor/ring_center may be NULL only when include_torque == 0.
 * Ignored normal diagnostics and auxiliary_normal need not be finite.
 * Failure leaves the accumulator unchanged. */
RF2_RT_API int rf2_rt_force_tail_add(rf2_force_tail_accumulator *acc,
    int has_normal, double diagnostic_12d8, double diagnostic_12e0,
    int increments_f88, int include_torque, double auxiliary_normal,
    const double normal[3], const double anchor[3], const double ring_center[3]);

/* force_before_tail and torque_before_tail already include ordinary bristle
 * force/torque accumulation, including their incoming seeds. Force is unchanged
 * by the torque tail. axis_a is explicit; do not silently substitute an
 * orientation row/column. Arithmetic follows the Python reference ordering. */
RF2_RT_API int rf2_rt_force_tail_finish(const rf2_force_tail_accumulator *acc,
    const double orientation[9], const double initial_force[3],
    const double force_before_tail[3], const double torque_before_tail[3],
    const double axis_a[3], rf2_force_tail_result *out);

#ifdef __cplusplus
}
#endif
#endif
