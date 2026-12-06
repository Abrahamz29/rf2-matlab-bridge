#ifndef RF2_RUNTIME_FRICTION_PREPARE_H
#define RF2_RUNTIME_FRICTION_PREPARE_H

#include <stdint.h>

#ifdef _WIN32
#define RF2_FRICTION_PREPARE_API __declspec(dllexport)
#else
#define RF2_FRICTION_PREPARE_API
#endif

#ifdef __cplusplus
extern "C" {
#endif

enum rf2_friction_prepare_status {
    RF2_FRICTION_PREPARE_OK = 0,
    RF2_FRICTION_PREPARE_INVALID = -1,
    RF2_FRICTION_PREPARE_FLOAT_OVERFLOW = -2,
    RF2_FRICTION_PREPARE_ZERO_DENOMINATOR = -3,
    RF2_FRICTION_PREPARE_NONFINITE = -4
};

enum rf2_pressure_branch {
    RF2_PRESSURE_CUBIC = 0,
    RF2_PRESSURE_RATIONAL = 1
};

typedef struct {
    double speed_squared_double;
    float speed_squared_float32;
    uint32_t speed_word, mantissa_word;
    float mantissa;
    int32_t segment, exponent;
    float coefficients[4], stages[6];
    double log_speed, mixed_temperature, temperature_delta, shift, coordinate;
} rf2_logspeed_result;

typedef struct {
    double x_double, conversion_input;
    float x_float32;
    int32_t signed_bin;
    uint32_t unsigned_bin;
    int32_t branch;
    float stages[6], factor;
} rf2_pressure_factor_result;

/* Prepared immutable row-major float32 tables. Build without contraction
   and call under native default nearest-even floating-point mode.
   The result is only written on success. */
RF2_FRICTION_PREPARE_API int rf2_runtime_logspeed_wlf(
    double velocity0, double velocity1, double contact_temperature,
    double terrain_temperature, double temperature_mix,
    double reference_temperature, double shift_numerator,
    double shift_denominator, const float table[64], rf2_logspeed_result *out);

/* Seven [cubic, quadratic, linear, constant] float32 rows. The last four
   stages remain zero for the two-stage rational branch. */
RF2_FRICTION_PREPARE_API int rf2_runtime_pressure_factor(
    double effective_load, double material_50, double runtime_7c8,
    double runtime_7cc, double runtime_7d0, const float coefficients[28],
    rf2_pressure_factor_result *out);

#ifdef __cplusplus
}
#endif

#endif
