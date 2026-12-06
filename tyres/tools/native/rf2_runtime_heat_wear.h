#ifndef RF2_RUNTIME_HEAT_WEAR_H
#define RF2_RUNTIME_HEAT_WEAR_H
#include "rf2_runtime_core.h"
#ifdef __cplusplus
extern "C" {
#endif
/* Prepared scalar kernels. Kelvin, metres, and native rate coefficients.
   No material/table generation, scheduling, heat capacity inference or force
   solver is performed. Strict IEEE operation order; no fast-math or FMA. */
typedef struct {
    double temperatures[5], thickness, reciprocal, coefficients[4];
} rf2_depth_state;
typedef struct {
    rf2_depth_state state;
    double differences[4], scaled[4], changes[5];
} rf2_depth_transfer_result;
typedef struct {
    rf2_depth_state state;
    double requested, used, fraction, uncapped[4];
} rf2_depth_wear_result;
/* Material index order shared by pre/post inputs. */
enum rf2_thermal_material {
    RF2_TM110, RF2_TM118, RF2_TM178, RF2_TM1A0, RF2_TM1A8, RF2_TM1B0,
    RF2_TM158, RF2_TM150, RF2_TM50, RF2_TM80, RF2_TM88, RF2_TM90,
    RF2_TM180, RF2_TM188, RF2_TM190, RF2_TM198, RF2_TM68, RF2_TM70,
    RF2_TM100, RF2_TM_COUNT
};
typedef struct {
    rf2_depth_state state;
    double dt, remaining_time, normal_force, local_1898, load, temperature,
           local_1650, local_17e0;
    double material[RF2_TM_COUNT], runtime[3]; /* 7e0,7e8,7f0 */
    int thermal_enabled;
} rf2_pre_thermal_input;
typedef struct {
    rf2_depth_state state;
    double remaining_time, normal_power, old_t4, exchange;
    double stages[3][5]; /* normal heat, half-depth transfer, exchange */
} rf2_pre_thermal_result;
typedef struct {
    rf2_depth_state state;
    double dt, sliding_power, energy_multiplier, damping_power,
           log_coordinate, abrasion_origin, abrasion_scale;
    double abrasion[32], wear_grip[32], material[RF2_TM_COUNT];
    int thermal_enabled, wear_enabled;
} rf2_post_thermal_input;
typedef struct {
    rf2_depth_state state;
    double sliding_power, abrasion_rate, requested, used, wear_grip, fraction;
    int abrasion_index, has_abrasion, has_grip, stage_mask;
    double stages[3][5]; /* wear, friction heat, damping heat; mask bits 1,2,4 */
} rf2_post_thermal_result;
/* Return 0 success, -1 invalid input, -2 inadmissible/nonfinite result.
   Outputs are written only on success. Material transfer order 178,1a0,1a8,1b0;
   material wear order 80,88,90,180,188,190,198. Signed removal is preserved. */
RF2_RT_API int rf2_rt_depth_transfer(const rf2_depth_state*, double dt,
    const double material[4], rf2_depth_transfer_result*);
RF2_RT_API int rf2_rt_depth_wear(const rf2_depth_state*, double requested,
    const double material[7], rf2_depth_wear_result*);
RF2_RT_API int rf2_rt_pre_bristle_thermal(const rf2_pre_thermal_input*, rf2_pre_thermal_result*);
RF2_RT_API int rf2_rt_post_bristle_thermal(const rf2_post_thermal_input*, rf2_post_thermal_result*);
#ifdef __cplusplus
}
#endif
#endif
