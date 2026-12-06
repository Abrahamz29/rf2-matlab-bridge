#include "rf2_runtime_sector_frame.h"
#include <math.h>
#include <string.h>
#include <xmmintrin.h>

enum {
    M0, M20, M28, M48, M68, M98, MF8, M100, M108, M120, M128, M130, M138,
    M140, M148, M160, M168, M170, M178, M1A0, M1A8, M1B0, MA0, MA8, MB0
};
static const double interval = 0.005333333333333333;

static int finite_array(const double *values, size_t count) {
    for (size_t i = 0; i < count; ++i) {
        if (!isfinite(values[i])) return 0;
    }
    return 1;
}

static double rd(const unsigned char *p, size_t offset) {
    double value;
    memcpy(&value, p + offset, sizeof value);
    return value;
}

static void wd(unsigned char *p, size_t offset, double value) {
    memcpy(p + offset, &value, sizeof value);
}

static uint32_t ru32(const unsigned char *p, size_t offset) {
    uint32_t value;
    memcpy(&value, p + offset, sizeof value);
    return value;
}

static uint16_t ru16(const unsigned char *p, size_t offset) {
    uint16_t value;
    memcpy(&value, p + offset, sizeof value);
    return value;
}

static float word_float(uint32_t word) {
    float value;
    memcpy(&value, &word, sizeof value);
    return value;
}

static uint32_t float_word(float value) {
    uint32_t word;
    memcpy(&word, &value, sizeof word);
    return word;
}

static int supported_mxcsr(void) {
    /* Require round-to-nearest and keep gradual underflow in both directions. */
    return (_mm_getcsr() & 0xe040u) == 0;
}

int rf2_rt_sector_power(double base, double exponent, double *out) {
    if (!out || !supported_mxcsr() || !isfinite(base) || base < 0. || !isfinite(exponent)) return -1;
    float b = (float)base;
    float power = (float)exponent;
    if (!isfinite(b) || !isfinite(power)) return -2;

    /* Keep the native log2 and exp2 polynomial operation order in float32. */
    uint32_t bits = float_word(b);
    float mantissa = word_float((bits & 0x7fffffu) | 0x3f800000u);
    int binary_exponent = (int)((bits >> 23) & 255u) - 127;
    float p = mantissa * word_float(0x3d74552fu);
    p = p - word_float(0x3eee7397u);
    p = p * mantissa;
    p = p + word_float(0x3fbd96ddu);
    p = p * mantissa;
    p = p - word_float(0x402153f6u);
    p = p * mantissa;
    p = p + word_float(0x4038d96cu);
    p = p * (mantissa - 1.f);
    float logarithm = p + (float)binary_exponent;
    float raw = power * logarithm;
    if (!isfinite(raw)) return -2;
    float lower = word_float(0xc2fdffffu);
    float coordinate = raw < lower ? lower : raw;
    if (coordinate > 129.f) return -2;
    int integer = _mm_cvtss_si32(_mm_set_ss(coordinate - .5f));
    if (integer < -127 || integer > 127) return -2;
    float fraction = coordinate - (float)integer;
    p = fraction * word_float(0x3d9fcb52u);
    p = p + word_float(0x3e677e26u);
    p = p * fraction;
    p = p + word_float(0x3f322226u);
    p = p * fraction;
    p = p + word_float(0x3f7ffb19u);
    float value = p * word_float((uint32_t)(integer + 127) << 23);
    if (!isfinite(value)) return -2;
    *out = (double)value;
    return 0;
}

static unsigned char *cell_ptr(rf2_sector_output *out, unsigned cell, unsigned strip) {
    if (strip == 0) return out->left + cell * 0x60;
    if (strip == 8) return out->right + cell * 0x60;
    return out->pool + (cell * 7 + strip - 1) * 0x108;
}

static void depth(double state[12], double dt, const double *material) {
    double t[5], q[4];
    memcpy(t, state, sizeof t);
    for (unsigned i = 0; i < 4; ++i) q[i] = (t[i + 1] - t[i]) * dt;
    state[0] = q[0] * material[M178] + t[0];
    state[1] = (t[1] - q[0] * state[8]) + q[1] * state[9];
    state[2] = (t[2] - q[1] * state[10]) + q[2] * state[11];
    state[3] = q[3] * material[M1A8] + (t[3] - q[2] * material[M1A0]);
    state[4] = t[4] - q[3] * material[M1B0];
}
static int sector(rf2_sector_output *out, const rf2_sector_input *in,
                  const unsigned cells[10], unsigned selected, double speed, double factor) {
    double state[10][9][12], history[10][7], old0[10][9], old4[10][9];
    double sums[9], removed[7] = {0}, convection[9][2], radiation[9];
    double gas = out->gas_temperature;
    unsigned offset = 0x400 + selected * 0x60;
    double queued_heat = rd(out->header, offset + 0x58);
    double air_speed_scale = rd(out->header, 0x718);
    double wear_origin = rd(out->header, 0xb58);
    double wear_rate = rd(out->header, 0xb60);
    double radiation_scale = rd(out->header, 0x1250);
    if (!isfinite(queued_heat) || !isfinite(air_speed_scale) || !isfinite(wear_origin) ||
        !isfinite(wear_rate) || !isfinite(radiation_scale)) return -1;

    /* Reduce removed mass, first moments and diagonal inertia in cell order. */
    for (unsigned c = 0; c < 9; ++c) {
        for (unsigned j = 0; j < 7; ++j) {
            const double *material = in->material[j + 1];
            double x = material[MA8];
            double y = material[MB0] * in->angle[cells[c]][0];
            double z = material[MB0] * in->angle[cells[c]][1];
            double thickness = rd(out->pool, (cells[c] * 7 + j) * 0x108 + 0x30);
            double mass = (material[M68] - thickness) * material[MA0];
            double mx = x * mass, my = y * mass, mz = z * mass;
            double xx = x * mx, yy = y * my, zz = z * mz;
            double values[7] = {mass, mx, my, mz, zz + yy, zz + xx, yy + xx};
            for (unsigned k = 0; k < 7; ++k) removed[k] = values[k] + removed[k];
        }
    }
    if (!finite_array(removed, 7)) return -2;
    memcpy(out->header + offset + 0x18, removed, sizeof removed);

    for (unsigned c = 0; c < 10; ++c) {
        for (unsigned j = 0; j < 9; ++j) {
            unsigned char *p = cell_ptr(out, cells[c], j);
            memcpy(state[c][j], p, sizeof state[c][j]);
            if (!finite_array(state[c][j], 12)) return -1;
            if (j > 0 && j < 8) {
                history[c][j - 1] = rd(p, 0xf0);
                if (!isfinite(history[c][j - 1])) return -1;
            }
        }
    }
    for (unsigned j = 0; j < 9; ++j) {
        sums[j] = 0.;
        for (unsigned c = 0; c < 9; ++c) sums[j] = sums[j] + state[c][j][0];
    }
    double weighted = sums[0] * in->material[0][M98];
    for (unsigned j = 1; j < 9; ++j) weighted = sums[j] * in->material[j][M98] + weighted;
    if (!isfinite(weighted)) return -2;
    wd(out->header, offset + 0x50, weighted);
    if (!out->header[0x13d0]) {
        wd(out->header, offset + 0x58, 0.);
        return 0;
    }

    /* Transfer sidewall heat and save the temperatures used by exchange. */
    for (unsigned j = 0; j < 9; j += 8) {
        double heat = (queued_heat * 0.006944444444444444) * in->material[j][M108];
        for (unsigned c = 0; c < 9; ++c) state[c][j][0] = heat + state[c][j][0];
    }
    for (unsigned c = 0; c < 10; ++c) {
        for (unsigned j = 0; j < 9; ++j) {
            old0[c][j] = state[c][j][0];
            old4[c][j] = state[c][j][4];
        }
    }
    for (unsigned c = 0; c < 9; ++c) {
        for (unsigned j = 1; j < 8; ++j) {
            depth(state[c][j], state[c][j][5], in->material[j]);
            state[c][j][5] = interval;
            if (out->header[0x13d1]) {
                double temperature_delta = state[c][j][2] - wear_origin;
                double hot = temperature_delta > 0. ? temperature_delta : 0.;
                double wear_history = hot * wear_rate + history[c][j - 1];
                history[c][j - 1] = wear_history > 30.999999 ? 30.999999 : wear_history;
            }
        }
    }
    for (unsigned j = 0; j < 9; j += 8) {
        for (unsigned c = 0; c < 9; ++c) depth(state[c][j], interval, in->material[j]);
    }
    for (unsigned c = 0; c < 9; ++c) {
        for (unsigned j = 0; j < 8; ++j) {
            double difference = (old0[c][j + 1] - old0[c][j]) * interval;
            state[c][j][0] = difference * in->material[j][M170] + state[c][j][0];
            state[c][j + 1][0] = state[c][j + 1][0] - difference * in->material[j + 1][M168];
        }
    }
    for (unsigned c = 0; c < 9; ++c) {
        for (unsigned j = 0; j < 9; ++j) {
            double delta = ((old0[c + 1][j] - old0[c][j]) * interval) * in->material[j][M160];
            state[c][j][0] = delta + state[c][j][0];
            state[c + 1][j][0] = state[c + 1][j][0] - delta;
        }
    }

    double base = speed * air_speed_scale;
    for (unsigned j = 0; j < 9; ++j) {
        const double *a = in->material[j];
        double inside, outside;
        if (rf2_rt_sector_power(base, a[M130], &inside) ||
            rf2_rt_sector_power(base, a[M148], &outside)) return -2;
        convection[j][0] = (inside * a[M128] + a[M120]) * ((a[M28] * a[M0]) * interval);
        convection[j][1] = (outside * a[M140] + a[M138]) * ((a[M48] * a[M20]) * interval);
    }
    for (unsigned c = 0; c < 9; ++c) {
        for (unsigned j = 0; j < 9; ++j) {
            const double *a = in->material[j];
            double heat = (in->gas_temperature - old0[c][j]) * convection[j][0];
            gas = gas - heat * factor;
            state[c][j][0] = heat * a[MF8] + state[c][j][0];
            state[c][j][4] = ((298.15 - old4[c][j]) * convection[j][1]) * a[M100] + state[c][j][4];
        }
    }
    double common = (interval * 5.67037321e-08) * radiation_scale;
    for (unsigned j = 0; j < 9; ++j) {
        const double *a = in->material[j];
        radiation[j] = ((a[M48] * a[M20]) * common) * a[M100];
    }
    for (unsigned c = 0; c < 9; ++c) {
        for (unsigned j = 0; j < 9; ++j) {
            double squared = old4[c][j] * old4[c][j];
            state[c][j][4] = (7902040563.763504 - squared * squared) * radiation[j] + state[c][j][4];
        }
    }
    for (unsigned c = 0; c < 10; ++c) {
        for (unsigned j = 0; j < 9; ++j) {
            unsigned char *p = cell_ptr(out, cells[c], j);
            if (!finite_array(state[c][j], 12)) return -2;
            memcpy(p, state[c][j], sizeof state[c][j]);
            if (j > 0 && j < 8) {
                if (!isfinite(history[c][j - 1])) return -2;
                wd(p, 0xf0, history[c][j - 1]);
            }
        }
    }
    if (!isfinite(gas)) return -2;
    out->gas_temperature = gas;
    wd(out->header, offset + 0x58, 0.);
    return 0;
}

int rf2_rt_sector_frame(const rf2_sector_input *in, const unsigned char *header,
                        const unsigned char *pool, const unsigned char *left,
                        const unsigned char *right, const unsigned char *prior,
                        rf2_sector_output *out) {
    if (!in || !header || !pool || !left || !right || !prior || !out || !supported_mxcsr()) return -1;
    if (!isfinite(in->dt) || !isfinite(in->gas_temperature) || !isfinite(in->gas_amount) ||
        !isfinite(in->gas_cp) || !isfinite(in->gas_factor) || in->dt < 0. ||
        in->gas_amount <= 0. || in->gas_cp <= 0.) return -1;
    for (unsigned j = 0; j < 9; ++j) {
        if (!finite_array(in->material[j], 25)) return -1;
    }
    for (unsigned j = 0; j < 72; ++j) {
        if (!finite_array(in->angle[j], 2)) return -1;
    }
    if (header[0x13d0] > 1 || header[0x13d1] > 1) return -1;
    unsigned cells[8][10];
    for (unsigned i = 0; i < 8; ++i) {
        for (unsigned j = 0; j < 10; ++j) {
            cells[i][j] = ru16(header, 0x400 + i * 0x60 + j * 2);
            if (cells[i][j] >= 72) return -1;
            for (unsigned k = 0; k < j; ++k) {
                if (cells[i][j] == cells[i][k]) return -1;
            }
        }
    }
    for (unsigned i = 0; i < 504; ++i) {
        if (!isfinite(rd(pool, i * 0x108 + 0x30))) return -1;
    }
    double v[3];
    for (unsigned i = 0; i < 3; ++i) v[i] = rd(prior, 0xef0 + i * 8);
    if (!finite_array(v, 3)) return -1;
    double speed = sqrt((v[0] * v[0] + v[1] * v[1]) + v[2] * v[2]);
    double factor = in->gas_factor / (in->gas_cp * in->gas_amount);
    double increment = nearbyint(in->dt * 98304000.);
    if (increment < 0. || increment > 524287. || !isfinite(increment)) return -1;
    if (!isfinite(speed) || !isfinite(factor)) return -2;

    /* Stage all changes locally so a failed thermal update cannot publish a partial state. */
    rf2_sector_output work;
    memset(&work, 0, sizeof work);
    memcpy(work.header, header, RF2_SECTOR_HEADER);
    memcpy(work.pool, pool, RF2_SECTOR_POOL);
    memcpy(work.left, left, RF2_SECTOR_SIDE);
    memcpy(work.right, right, RF2_SECTOR_SIDE);
    work.gas_temperature = in->gas_temperature;
    work.initial_phase = ru32(prior, 0x3f8) & 0x7ffffu;
    work.increment = (uint32_t)increment;
    unsigned current = work.initial_phase;
    unsigned target = current + work.increment;
    while (target - current > 0xffffu) {
        current += 0x10000u;
        work.selected[work.selected_count++] = (current >> 16) & 7u;
    }
    if ((current >> 16) != (target >> 16)) {
        work.selected[work.selected_count++] = (target >> 16) & 7u;
    }
    work.final_phase = target;

    unsigned touched[72] = {0};
    for (unsigned i = 0; i < work.selected_count; ++i) {
        unsigned selected = work.selected[i];
        for (unsigned j = 0; j < 10; ++j) touched[cells[selected][j]] = 1;
        int status = sector(&work, in, cells[selected], selected, speed, factor);
        if (status) return status;
    }
    for (unsigned i = 0; i < 72; ++i) {
        if (touched[i]) work.affected[work.affected_count++] = i;
    }
    memcpy(work.header + 0x3f8, &work.final_phase, sizeof work.final_phase);
    wd(work.header, 0x12c0, work.gas_temperature);
    *out = work;
    return 0;
}
