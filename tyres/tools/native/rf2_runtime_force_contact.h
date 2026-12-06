#ifndef RF2_RUNTIME_FORCE_CONTACT_H
#define RF2_RUNTIME_FORCE_CONTACT_H
#include <stdint.h>
#include "rf2_runtime_bristle.h"
#include "rf2_runtime_contact_geometry.h"
#include "rf2_runtime_patch_load.h"
#include "rf2_runtime_heat_wear.h"
#ifdef __cplusplus
extern "C" {
#endif
/* Immutable prepared source data; no constructor or table fitting occurs here. */
typedef struct {
    double curves[4][9]; /* 838,898,8f8,958 */
    double wlf[4]; /* temperature mix,reference T,numerator,denominator */
    double rates[2], pressure[3]; /* static,kinetic; 7c8,7cc,7d0 */
    float pressure_coefficients[28], log_table[64];
    double degradation[32], surfaces[7][3];
    double friction[16]; /* 730,7d8,7f8,818,820,828,830,880,888,890,8e0,8e8,8f0,940,948,950 */
    double thermal[3]; /* 7e0,7e8,7f0 */
    double abrasion_origin, abrasion_scale, abrasion[32], wear_grip[32];
} rf2_fc_shared;
typedef struct {
    double spring_affine[4][4]; /* f90,fb0,fe0,1000; each base,P,T,omega^2 */
    double spring_denominators[5]; /* fd0,fd8,1d8,1e0,1e8 */
    double adhesion[4]; /* 1b8,1c0,1c8,1d0 */
    double inverse_area, normal_damper, thermal[RF2_TM_COUNT];
    const float *patch_table; /* 1716 immutable float32 entries */
} rf2_fc_material;
typedef struct {
    double dt, ring_center[3], omega[3], linear_velocity[3];
    double gauge_pressure, carcass_temperature, rotation_squared, runtime1260;
    uint32_t previous_f88;
    int thermal_enabled, wear_enabled;
    rf2_patch_load_controls patch_controls;
    int patch_indices[5];
    float patch_weights[5];
} rf2_fc_context;
typedef struct {
    double origin_xz[2], barycentric[4];
    uint8_t vertex_rgba[3][4];
    float terrain[6]; /* 10,14,18,1c,20,28 */
    int surface_index;
} rf2_fc_terrain;
typedef struct {
    rf2_bristle_state states[2];
    rf2_depth_state depth;
    double remaining_time, wear_grip, degradation_coordinate;
    uint8_t packed_states;
    int active_index, incoming_j1_scratch;
} rf2_fc_state;
enum rf2_fc_status { RF2_FC_WHOLE_NOOP=0, RF2_FC_NEGATIVE_NEW_NOOP=1, RF2_FC_DISPATCH=2 };
typedef struct {
    int status, has_normal, has_dispatch, has_log, history_count;
    double log_coordinate, diagnostic12d8, diagnostic12e0, auxiliary_normal;
    rf2_bristle_result dispatch; /* CLEAR retains an explicit zero contribution */
} rf2_fc_bristle_output;
typedef struct {
    rf2_fc_state state;
    rf2_fc_bristle_output bristles[2];
    double normal_power, damping_power, sliding_power, abrasion_rate;
    int removed, has_scratch, outgoing_j1_scratch;
} rf2_fc_output;
/* Atomic output; 0 success, negative rejected input/intermediate kernel error.
   Frame caller accumulates bristles in j0,j1 order, then performs normal torque
   projection using auxiliary_normal and dispatch.state.anchor. No pool copies. */
RF2_RT_API int rf2_rt_force_contact(const rf2_fc_shared*, const rf2_fc_material*,
    const rf2_fc_context*, const rf2_fc_terrain*, const rf2_contact_geometry_result*,
    const rf2_fc_state*, rf2_fc_output*);
#ifdef __cplusplus
}
#endif
#endif
