#ifndef RF2_RUNTIME_HUB_MOTION_H
#define RF2_RUNTIME_HUB_MOTION_H

#include "rf2_runtime_core.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    rf2_rt_body initial;
    double dt, spin, sine_camber, cosine_camber;
    int tilted;
} rf2_hub_motion;

RF2_RT_API int rf2_rt_hub_motion_prepare(const rf2_rt_body *initial, double dt,
    double camber_degrees, double longitudinal_velocity, double slip_ratio, double nominal_radius,
    rf2_hub_motion *out);
/* Step one is the initial pose, at time zero. */
RF2_RT_API int rf2_rt_hub_motion_query(const rf2_hub_motion *, size_t step, rf2_rt_body *out);

RF2_RT_API int rf2_rt_hub_control_input(const rf2_rt_ring *hub, rf2_rt_body *out);
RF2_RT_API int rf2_rt_hub_control_step(const rf2_rt_ring *hub, const rf2_rt_body *reaction,
    double dt, double goal_load, int free_rolling, rf2_rt_ring *out);

#ifdef __cplusplus
}
#endif
#endif
