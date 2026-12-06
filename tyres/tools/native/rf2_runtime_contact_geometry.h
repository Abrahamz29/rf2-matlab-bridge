#ifndef RF2_RUNTIME_CONTACT_GEOMETRY_H
#define RF2_RUNTIME_CONTACT_GEOMETRY_H
#include "rf2_runtime_core.h"
#ifdef __cplusplus
extern "C" {
#endif

/* Prepared world coordinates, not collision detection. Geometry pairs are
   explicit (sin,cos) samples; no hidden angle table or trigonometric producer.
   Profile inputs are rounded to binary32 before any geometric arithmetic. */
typedef struct {
    double axis_a[3], axis_b[3], axis_c[3], ring_center[3], normal[3];
    double plane_constant, geometry_pairs[3][2], profile[4];
    double material_thickness, remaining_thickness;
} rf2_contact_geometry_input;

typedef struct {
    float profile[4];
    double wear_depth, lateral, radial;
    double directions[3][3], offsets[3][3], depths[3], projected_points[3][3];
    int positive_depth_count;
    double tangent0[3], normal[3], tangent1[3], tangent_norm;
} rf2_contact_geometry_result;

typedef struct {
    double projected_point[3], ring_center[3], angular_velocity[3], linear_velocity[3];
    double tangent0[3], normal[3], tangent1[3];
    double patch_half_load, runtime_1260, material_220;
    int state_code;
} rf2_normal_contact_input;

typedef struct {
    double projected_offset[3], world_velocity[3];
    double velocity0, normal_velocity, velocity1, clamped_normal_velocity;
    double damping_force, normal_load, diagnostic_12d8, diagnostic_12e0;
    int enter_dispatch;
} rf2_normal_contact_result;

/* No allocations. Return 0 success, -1 invalid input, -2 nonfinite result.
   Output is only written on success. Build with strict arithmetic/no FMA. */
RF2_RT_API int rf2_rt_contact_geometry(const rf2_contact_geometry_input *input,
                                      rf2_contact_geometry_result *out);
RF2_RT_API int rf2_rt_normal_contact_load(const rf2_normal_contact_input *input,
                                         rf2_normal_contact_result *out);
#ifdef __cplusplus
}
#endif
#endif
