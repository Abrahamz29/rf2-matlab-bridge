#ifndef RF2_RUNTIME_SERIES_H
#define RF2_RUNTIME_SERIES_H

#include "rf2_runtime_collision_frame.h"
#include "rf2_runtime_hub_motion.h"
#include "rf2_runtime_sector_frame.h"
#include "rf2_runtime_step_finish.h"
#include "rf2_runtime_step_prepare.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    const rf2_rt_lookup *lookup;
    const rf2_rt_heat_capacity *cp;
    const rf2_force_phase_config *force;
    const rf2_sector_input *sector; /* Gas temperature, amount and Cp set per step. */
    double base_ring_mass;
} rf2_r1_model_config;

/* No pointers. One complete carried state, including the complete allocated
   cache and active order. Byte fields follow the R1 source buffer layout. */
typedef struct {
    rf2_rt_ring ring;
    rf2_rt_gas gas;
    double damping_power;
    size_t step, active_count;
    uint16_t cache_capacity;
    int removal_scratch;
    uint8_t written_logs[RF2_FORCE_POOL_COUNT];
    uint16_t active[RF2_FORCE_POOL_COUNT], cache_permutation[RF2_FORCE_CACHE_MAX_CAPACITY];
    uint8_t header[RF2_FORCE_HEADER], pool[RF2_SECTOR_POOL];
    uint8_t left[RF2_SECTOR_SIDE], right[RF2_SECTOR_SIDE];
    uint8_t cache_allocation[RF2_FORCE_CACHE_MAX_CAPACITY * RF2_FORCE_CACHE_RECORD_STRIDE];
} rf2_r1_state;

/* Distinct initial lookup profiles may have different BVH slot maps. The case
   owns its prepared map and initial state; tyre material/lookup data are shared. */
typedef struct {
    const rf2_r1_state *initial;
    rf2_collision_frame_config collision;
    rf2_rt_body hub_initial;
    rf2_rt_ring controlled_hub_initial;
    double stiffness[6], damping[6], external_acceleration[3];
    double camber_deg, longitudinal_velocity, slip_ratio, nominal_radius;
    double goal_load;
    size_t steps, first_sample; /* 1-based inclusive, typically 1 or 2 */
    int free_rolling;
} rf2_r1_case_config;

typedef struct {
    double force[3], torque[3], hub_force[3], hub_torque[3];
    double hub_position[3], hub_angular_velocity[3];
    double ring_position[3], ring_velocity[3], ring_angular_velocity[3];
    double absolute_pressure, gas_temperature, gas_volume, carcass_temperature, max_accumulated_wear;
    size_t active_count;
} rf2_r1_sample;

typedef struct {
    double mean_force[3], mean_torque[3], mean_hub_force[3], mean_hub_torque[3];
    double setup_seconds, physics_seconds, collection_seconds;
    size_t steps, sample_count;
    int hub_controlled;
    rf2_rt_ring controlled_hub_final;
} rf2_r1_statistics;

typedef struct {
    rf2_r1_sample *trajectory; /* Optional buffer for case.steps samples */
    rf2_r1_state *final_state; /* Optional full raw state */
    rf2_r1_statistics statistics;
} rf2_r1_case_result;

typedef struct {
    size_t case_index, step;
    int stage, detail, pool_index;
} rf2_r1_error;

enum rf2_r1_stage {
    RF2_R1_VALIDATE = 1, RF2_R1_PREPARE, RF2_R1_COLLISION, RF2_R1_SECTOR,
    RF2_R1_CONTACT_FORCE, RF2_R1_FINISH, RF2_R1_HUB_MOTION, RF2_R1_HUB_CONTROL
};

typedef struct rf2_r1_runtime rf2_r1_runtime;

/* lookup and Cp remain immutable during the runtime lifetime. Source force
   and sector constants are copied once. Each series starts every case fresh. */
RF2_RT_API int rf2_rt_r1_create(const rf2_r1_model_config *, rf2_r1_runtime **out);
RF2_RT_API void rf2_rt_r1_destroy(rf2_r1_runtime *);
RF2_RT_API int rf2_rt_r1_bind_case(rf2_r1_runtime *, const rf2_r1_case_config *);
RF2_RT_API int rf2_rt_r1_step(rf2_r1_runtime *, rf2_r1_state *, const rf2_rt_body *hub,
    rf2_r1_sample *, rf2_r1_error *);
RF2_RT_API int rf2_rt_r1_series(rf2_r1_runtime *, const rf2_r1_case_config *, size_t case_count,
    rf2_r1_case_result *, rf2_r1_error *);

#ifdef __cplusplus
}
#endif
#endif
