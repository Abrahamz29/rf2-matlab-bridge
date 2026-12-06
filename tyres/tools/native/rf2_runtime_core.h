#ifndef RF2_RUNTIME_CORE_H
#define RF2_RUNTIME_CORE_H
#include <stddef.h>
#include <stdint.h>
#if defined(_WIN32)
#define RF2_RT_API __declspec(dllexport)
#else
#define RF2_RT_API
#endif
#ifdef __cplusplus
extern "C" {
#endif
/* Ordered arithmetic primitives, not a complete tyre simulator.
   Build without fast-math, FMA contraction or reduction reassociation.
   Caller owns arrays. No allocation, callbacks or hidden state in these calls.
   Return 0 on success; -1 invalid input; -2 invalid computed state. */
typedef struct {
    size_t count;
    const double *values;
    float low_scale, low_min, high_scale, high_max;
} rf2_rt_axis;
typedef struct {
    rf2_rt_axis axes[3]; /* pressure slowest, omega squared fastest */
    size_t rows;
    const float *runtime52; /* row-major rows x 52 */
} rf2_rt_lookup;
typedef struct {
    double position[3], velocity[3], orientation[9], momentum[3];
    double angular_velocity[3], inverse_mass;
    double principal_inertia[3], inverse_principal_inertia[3];
    double inverse_world_inertia[6]; /* xx,xy,yy,xz,yz,zz */
    uint32_t rotation_counter;
} rf2_rt_ring;
typedef struct {
    double position[3], velocity[3], orientation[9], angular_velocity[3];
    double force[3], torque[3];
} rf2_rt_body;
typedef struct {
    rf2_rt_body ring, body;
    double sector_heat[8], damping_power;
    double local_force[3], local_torque[3], world_force[3], world_torque[3];
    double rotation_vector[3];
} rf2_rt_coupling;
typedef struct { double volume, amount, temperature, absolute_pressure; } rf2_rt_gas;
typedef struct {
    size_t count;
    const double *axis_pairs; /* temperature, prepared reciprocal interval */
    const double *values;
    double boundary[4];
} rf2_rt_heat_capacity;
RF2_RT_API int rf2_rt_lookup_validate(const rf2_rt_lookup *lookup);
/* Query assumes successful immutable-table validation; validates query/outputs.
   Either output may be NULL to avoid calculating an unused interpolation. */
RF2_RT_API int rf2_rt_lookup_query(const rf2_rt_lookup *lookup, const double query[3],
                                 float runtime52[52], double coefficients[4]);
RF2_RT_API int rf2_rt_heat_capacity_query(const rf2_rt_heat_capacity *table, double temperature, double *out);
RF2_RT_API int rf2_rt_ring_impulse(const rf2_rt_ring *state, double dt,
                                 const double force[3], const double torque[3], rf2_rt_ring *out);
RF2_RT_API int rf2_rt_ring_drift(const rf2_rt_ring *state, double dt, rf2_rt_ring *out);
RF2_RT_API int rf2_rt_ring_step(const rf2_rt_ring *state, double dt,
                              const double force[3], const double torque[3], rf2_rt_ring *out);
RF2_RT_API int rf2_rt_ring_couple(const rf2_rt_body *ring, const rf2_rt_body *body,
                                double dt, const float coefficients[12],
                                const double stiffness[6], const double damping[6],
                                const double heat[8], double previous_power,
                                rf2_rt_coupling *out);
RF2_RT_API int rf2_rt_gas_update(const rf2_rt_gas *state, int thermal_enabled,
                               const rf2_rt_heat_capacity *cv, double gas_factor,
                               const rf2_rt_lookup *lookup, double carcass_temperature,
                               double rotation_squared, double contact_load, rf2_rt_gas *out);
#ifdef __cplusplus
}
#endif
#endif
