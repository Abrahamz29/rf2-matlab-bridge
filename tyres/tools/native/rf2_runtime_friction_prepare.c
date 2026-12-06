#include "rf2_runtime_friction_prepare.h"

#include <float.h>
#include <math.h>
#include <stddef.h>
#include <string.h>

_Static_assert(FLT_RADIX == 2 && FLT_MANT_DIG == 24 && FLT_MAX_EXP == 128 &&
               DBL_MANT_DIG == 53 && DBL_MAX_EXP == 1024 &&
               sizeof(float) == sizeof(uint32_t), "IEEE binary32 and binary64 required");

/* The halfway value above FLT_MAX rounds to infinity under nearest-even.
   Finite doubles immediately below it still round to FLT_MAX. */
static int round_float(double value, float *out)
{
    if (!isfinite(value)) return RF2_FRICTION_PREPARE_NONFINITE;
    if (fabs(value) >= 0x1.ffffffp127) return RF2_FRICTION_PREPARE_FLOAT_OVERFLOW;
    *out = (float)value;
    return RF2_FRICTION_PREPARE_OK;
}

/* The supplied coefficient order is cubic to constant. Use binary64
   operations on the float32 operands, then round every individual lane. */
static int cubic(float x, const float coefficients[4], float stages[6])
{
    float p = coefficients[0];
    for (size_t i = 0; i < 3; ++i) {
        int status = round_float((double)p * x, &stages[2 * i]);
        if (status) return status;
        status = round_float((double)stages[2 * i] + coefficients[i + 1], &stages[2 * i + 1]);
        if (status) return status;
        p = stages[2 * i + 1];
    }
    return RF2_FRICTION_PREPARE_OK;
}

int rf2_runtime_logspeed_wlf(double v0, double v1, double contact_temperature,
                            double terrain_temperature, double temperature_mix,
                            double reference_temperature, double shift_numerator,
                            double shift_denominator, const float table[64], rf2_logspeed_result *out)
{
    if (!table || !out || !isfinite(v0) || !isfinite(v1) ||
        !isfinite(contact_temperature) || !isfinite(terrain_temperature) ||
        !isfinite(temperature_mix) || !isfinite(reference_temperature) ||
        !isfinite(shift_numerator) || !isfinite(shift_denominator)) {
        return RF2_FRICTION_PREPARE_INVALID;
    }
    rf2_logspeed_result result = {0};
    result.speed_squared_double = (v0 * v0 + 0x1p-126) + v1 * v1;
    int status = round_float(result.speed_squared_double, &result.speed_squared_float32);
    if (status) return status;
    if (result.speed_squared_float32 <= 0.0f) return RF2_FRICTION_PREPARE_NONFINITE;
    memcpy(&result.speed_word, &result.speed_squared_float32, sizeof result.speed_word);
    result.mantissa_word = (result.speed_word & UINT32_C(0x007fffff)) | UINT32_C(0x3f800000);
    memcpy(&result.mantissa, &result.mantissa_word, sizeof result.mantissa);
    result.segment = (int32_t)(((result.mantissa_word >> 17) & 0x3cu) / 4u);
    uint32_t exponent_word = (result.speed_word & UINT32_C(0x7f800000)) - UINT32_C(0x3f000001);
    result.exponent = (int32_t)(exponent_word >> 23);
    if (exponent_word & UINT32_C(0x80000000)) result.exponent -= 512;
    memcpy(result.coefficients, table + 4 * result.segment, sizeof result.coefficients);
    const float descending[4] = {result.coefficients[3], result.coefficients[2],
                                 result.coefficients[1], result.coefficients[0]};
    status = cubic(result.mantissa, descending, result.stages);
    if (status) return status;
    result.log_speed = ((double)result.stages[5] + (double)result.exponent) * 0.34657359027997264;
    result.mixed_temperature = (terrain_temperature - contact_temperature) * temperature_mix + contact_temperature;
    result.temperature_delta = result.mixed_temperature - reference_temperature;
    double denominator = result.temperature_delta + shift_denominator;
    if (denominator == 0.0) return RF2_FRICTION_PREPARE_ZERO_DENOMINATOR;
    result.shift = (result.temperature_delta * shift_numerator) / denominator;
    result.coordinate = result.log_speed + result.shift;
    if (!isfinite(result.coordinate)) return RF2_FRICTION_PREPARE_NONFINITE;
    *out = result;
    return RF2_FRICTION_PREPARE_OK;
}

static int32_t convert_bin(double value)
{
    if (value < -2147483648.5 || value >= 2147483647.5) return INT32_MIN;
    double lower = floor(value);
    int64_t integer = (int64_t)lower;
    double fraction = value - lower;
    if (fraction > 0.5 || (fraction == 0.5 && integer % 2 != 0)) ++integer;
    return (int32_t)integer;
}

int rf2_runtime_pressure_factor(double effective_load, double material_50,
                                double runtime_7c8, double runtime_7cc,
                                double runtime_7d0, const float coefficients[28],
                                rf2_pressure_factor_result *out)
{
    if (!coefficients || !out || !isfinite(effective_load) || !isfinite(material_50) ||
        !isfinite(runtime_7c8) || !isfinite(runtime_7cc) || !isfinite(runtime_7d0)) {
        return RF2_FRICTION_PREPARE_INVALID;
    }
    rf2_pressure_factor_result result = {0};
    result.x_double = (effective_load * 2.0) * material_50;
    int status = round_float(result.x_double, &result.x_float32);
    if (status) return status;
    float scale;
    status = round_float(runtime_7c8, &scale);
    if (status) return status;
    result.conversion_input = (double)scale * result.x_double;
    if (!isfinite(result.conversion_input)) return RF2_FRICTION_PREPARE_NONFINITE;
    result.signed_bin = convert_bin(result.conversion_input);
    result.unsigned_bin = (uint32_t)result.signed_bin;
    if (result.unsigned_bin < 7) {
        result.branch = RF2_PRESSURE_CUBIC;
        status = cubic(result.x_float32, coefficients + 4 * result.unsigned_bin, result.stages);
        result.factor = result.stages[5];
    } else {
        result.branch = RF2_PRESSURE_RATIONAL;
        float offset, numerator;
        status = round_float(runtime_7d0, &offset);
        if (status) return status;
        status = round_float((double)result.x_float32 + offset, &result.stages[0]);
        if (status) return status;
        if (result.stages[0] == 0.0f) return RF2_FRICTION_PREPARE_ZERO_DENOMINATOR;
        status = round_float(runtime_7cc, &numerator);
        if (status) return status;
        status = round_float((double)numerator / result.stages[0], &result.stages[1]);
        result.factor = result.stages[1];
    }
    if (status) return status;
    *out = result;
    return RF2_FRICTION_PREPARE_OK;
}
