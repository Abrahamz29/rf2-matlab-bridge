#ifndef RF2_RUNTIME_STEP_FINISH_H
#define RF2_RUNTIME_STEP_FINISH_H
#include "rf2_runtime_core.h"
#include "rf2_runtime_force_phase.h"
#ifdef __cplusplus
extern "C" {
#endif
#define RF2_RUNTIME_HEADER_SIZE 0x1408
typedef struct {
    const rf2_rt_lookup *lookup;
    const rf2_rt_heat_capacity *cp;
    double dt, gas_factor, stiffness[6], damping[6], external_acceleration[3];
} rf2_step_finish_config;
typedef struct {
    const uint8_t *header;
    size_t header_size;
    const rf2_force_phase_result *force;
    rf2_rt_ring ring; /* collision-prepared state, before force/coupling */
    rf2_rt_gas gas; /* preceding-step gas, sector temperature supplied below */
    const rf2_rt_body *hub; /* NULL preserves native uncoupled branch */
    double carcass_temperature, rotation_squared, sector_gas_temperature;
    double previous_damping_power;
} rf2_step_finish_input;
typedef struct {
    uint8_t header[RF2_RUNTIME_HEADER_SIZE];
    rf2_rt_ring ring;
    rf2_rt_gas gas;
    rf2_rt_coupling coupling;
    double force[3], torque[3]; /* final ring-frame accumulators */
    double local_mass_offset[3], old_world_offset[3], new_world_offset[3];
    int has_hub, ring_integrated;
} rf2_step_finish_result;
/* Exact little-endian native header stores; fields outside ring slots preserved.
   Shared with the pre-collision stage. Inputs must use finite prepared state. */
RF2_RT_API int rf2_rt_pack_ring_header(uint8_t *header, size_t header_size,
                                      const rf2_rt_ring *ring);
/* Ordered feedback stores -> gas -> hub coupling/heat -> ring frame/header.
   Uses header thermal/rigid flags13d0/13d2, e18 mass and eight sector moments.
   Source static table validation belongs at resident create; no callbacks or
   allocation. Failure preserves output. 0 success, negative rejected stage. */
RF2_RT_API int rf2_rt_step_finish(const rf2_step_finish_config*,
    const rf2_step_finish_input*, rf2_step_finish_result*);
#ifdef __cplusplus
}
#endif
#endif
