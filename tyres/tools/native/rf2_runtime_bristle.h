#ifndef RF2_RUNTIME_BRISTLE_H
#define RF2_RUNTIME_BRISTLE_H
#include "rf2_runtime_core.h"
#ifdef __cplusplus
extern "C" {
#endif
/* Prepared per-bristle arithmetic. Outer contact admission, material/friction
   preparation and ordered pre/post thermal phases belong to the caller. */
enum rf2_bristle_branch { RF2_BRISTLE_ACTIVATION=0, RF2_BRISTLE_CLEAR=1,
    RF2_BRISTLE_STICK=2, RF2_BRISTLE_STICK_TO_SLIDE=3,
    RF2_BRISTLE_SLIDE=4, RF2_BRISTLE_SLIDE_TO_STICK=5 };
typedef struct {
    int code;
    double anchor[3], history_velocity[2];
    float micro_history;
} rf2_bristle_state;
typedef struct {
    double point[3], center[3], tangent0[3], normal[3], tangent1[3];
    double velocity[2], spring[2], damping[2], inverse_spring[2];
    double normal_load, static_coefficient, kinetic_coefficient;
} rf2_bristle_common;
typedef struct {
    double normal_velocity, penetration, dt, static_curve;
    double material_slope, material_intercept, adhesion_scale, relaxation;
} rf2_bristle_activation;
typedef struct {
    double target, halfway_history, updated_history;
    float stored_history;
    double effective_load;
} rf2_bristle_load_update;
typedef struct {
    rf2_bristle_state state;
    int branch;
    double world_force[3], world_torque[3];
    double damping_power, sliding_power, effective_load, history;
    double tangent_force[2];
    int clamped;
} rf2_bristle_result;
RF2_RT_API int rf2_bristle_transition_load(double current_history,float stored_history,
    double material_input,double material_slope,double material_intercept,
    double adhesion_scale,double relaxation,double normal_load,rf2_bristle_load_update *out);
/* transition is consumed only on 1->2 or 2->1 and must be prepared from the
   original state/history for that branch. It may be NULL on other branches.
   Actual RSQRTSS executes on the current CPU/MXCSR; no 1/sqrt substitution. */
RF2_RT_API int rf2_bristle_dispatch(const rf2_bristle_state *state,
    const rf2_bristle_common *common,double prepared_history,double effective_load,
    const rf2_bristle_activation *activation,const rf2_bristle_load_update *transition,
    rf2_bristle_result *out);
#ifdef __cplusplus
}
#endif
#endif
