#ifndef RF2_RUNTIME_FORCE_POOL_H
#define RF2_RUNTIME_FORCE_POOL_H

#include "rf2_runtime_force_contact.h"

#ifdef __cplusplus
extern "C" {
#endif

enum { RF2_FORCE_POOL_COUNT = 504, RF2_FORCE_POOL_RECORD = 0x108, RF2_FORCE_HEADER = 0x1408 };

typedef struct {
    double orientation[9], center[3], linear_velocity[3], angular_velocity[3];
    double force[3], torque[3], absolute_pressure, carcass_temperature;
    float runtime52[52];
    uint32_t previous_f88;
    uint8_t thermal_enabled, wear_enabled;
} rf2_force_pool_frame;

/* Decode the carried R1 layout. Geometry pairs and the seven section
   thicknesses are resident, source-derived inputs supplied by the caller. */
RF2_RT_API int rf2_rt_force_read_frame(const uint8_t header[RF2_FORCE_HEADER], rf2_force_pool_frame *out);
RF2_RT_API int rf2_rt_force_read_geometry(const uint8_t record[RF2_FORCE_POOL_RECORD],
    uint16_t active_slot, const rf2_force_pool_frame *, const double geometry_pairs[72][3][2],
    const double original_thickness[7], rf2_contact_geometry_result *out);
RF2_RT_API int rf2_rt_force_read_contact(const uint8_t record[RF2_FORCE_POOL_RECORD],
    uint16_t active_slot, int incoming_j1_scratch, rf2_fc_state *out);

/* Write force-owned fields and the most recent log coordinate. Collision,
   cache and sector lifecycles own all other raw fields. */
RF2_RT_API int rf2_rt_force_write_contact(uint8_t record[RF2_FORCE_POOL_RECORD],
    const rf2_fc_state *, int has_log, double log_coordinate);
RF2_RT_API int rf2_rt_force_remove_contact(uint8_t pool[RF2_FORCE_POOL_COUNT * RF2_FORCE_POOL_RECORD],
    uint16_t *active, size_t *active_count, size_t slot);

#ifdef __cplusplus
}
#endif
#endif
