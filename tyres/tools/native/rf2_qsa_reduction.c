#include "rf2_qsa_reduction.h"
#include "rf2_qsa_patch_prepare.h"

#include <float.h>
#include <math.h>
#include <stdint.h>
#include <string.h>

static int finite_array(const double *values, size_t count)
{
    for (size_t i = 0; i < count; ++i) {
        if (!isfinite(values[i])) {
            return 0;
        }
    }
    return 1;
}

/* Both native solvers exchange the active tail only. The volume solver
 * has its own stage-1 tie rule and subtraction order. */
static int solve_rows(double *rows, int n, int volume)
{
    const int stride = n + 1;
    for (int k = 0; k < n; ++k) {
        int best = k;
        if (volume && k == 1) {
            const int candidate = fabs(rows[2 * stride + 1]) <=
                                  fabs(rows[3 * stride + 1]) ? 3 : 2;
            if (fabs(rows[candidate * stride + 1]) > fabs(rows[stride + 1])) {
                best = candidate;
            }
        } else {
            for (int j = k + 1; j < n; ++j) {
                if (fabs(rows[j * stride + k]) > fabs(rows[best * stride + k])) {
                    best = j;
                }
            }
        }
        double *pivot = rows + k * stride;
        double *selected = rows + best * stride;
        for (int c = k; c <= n; ++c) {
            const double previous = pivot[c];
            pivot[c] = selected[c];
            selected[c] = previous;
        }
        if (pivot[k] == 0.0) {
            return RF2_QSA_REDUCTION_SINGULAR;
        }
        const double reciprocal = 1.0 / pivot[k];
        for (int c = k + 1; c <= n; ++c) {
            pivot[c] = pivot[c] * reciprocal;
        }
        for (int j = k + 1; j < n; ++j) {
            double *row = rows + j * stride;
            for (int c = k + 1; c <= n; ++c) {
                if (volume) {
                    row[c] = row[c] - pivot[c] * row[k];
                } else {
                    const double product = pivot[c] * -row[k];
                    row[c] = product + row[c];
                }
            }
        }
    }
    for (int k = n - 2; k >= 0; --k) {
        double *row = rows + k * stride;
        for (int j = k + 1; j < n; ++j) {
            row[n] = row[n] - rows[j * stride + n] * row[j];
        }
    }
    return finite_array(rows, (size_t)n * (size_t)stride)
        ? RF2_QSA_REDUCTION_OK : RF2_QSA_REDUCTION_RANGE;
}

static void transverse_rows(double *row, const struct rf2_qsa_ring_observation *test,
                            double scale)
{
    row[1] = scale * test->center[1];
    row[2] = scale * test->center[2];
    row[4] = scale * test->rotation[1];
    row[5] = scale * test->rotation[2];
    row[7] = -row[2];
    row[8] = row[1];
    row[10] = -row[5];
    row[11] = row[4];
}

int rf2_qsa_reduce_structure(double mass,
                            const struct rf2_qsa_ring_observation tests[5],
                            struct rf2_qsa_structural_result *out)
{
    if (!tests || !out || !isfinite(mass) || mass <= 0.0) {
        return RF2_QSA_REDUCTION_INVALID;
    }
    for (int test = 0; test < 5; ++test) {
        if (!finite_array(tests[test].center, 3) || !finite_array(tests[test].rotation, 3)) {
            return RF2_QSA_REDUCTION_INVALID;
        }
    }
    const double force = mass * 40.0;
    const double torque = mass * 12.5;
    if (!isfinite(force) || !isfinite(torque)) {
        return RF2_QSA_REDUCTION_RANGE;
    }
    const double inv_force = 1.0 / force;
    const double inv_torque = 1.0 / torque;
    struct rf2_qsa_structural_result result = {0};
    double *matrix = result.compliance;
    matrix[0] = (tests[1].center[0] - tests[0].center[0]) * inv_force;
    matrix[3] = (tests[1].rotation[0] - tests[0].rotation[0]) * inv_force;
    matrix[18] = (tests[2].center[0] - tests[0].center[0]) * inv_torque;
    matrix[21] = (tests[2].rotation[0] - tests[0].rotation[0]) * inv_torque;
    transverse_rows(matrix + 6, &tests[3], inv_force);
    transverse_rows(matrix + 24, &tests[4], inv_torque);
    if (!finite_array(matrix, 36)) {
        return RF2_QSA_REDUCTION_RANGE;
    }

    for (int column = 0; column < 6; ++column) {
        double augmented[42];
        for (int row = 0; row < 6; ++row) {
            memcpy(augmented + row * 7, matrix + row * 6, 6 * sizeof(double));
            augmented[row * 7 + 6] = (double)(row == column);
        }
        const int status = solve_rows(augmented, 6, 0);
        if (status != RF2_QSA_REDUCTION_OK) {
            return status;
        }
        for (int row = 0; row < 6; ++row) {
            result.inverse[row * 6 + column] = augmented[row * 7 + 6];
        }
    }
    static const int stored[] = {0, 3, 7, 8, 10, 11, 18, 21, 25, 26, 28, 29};
    for (int i = 0; i < 12; ++i) {
        result.packed_inverse[i] = result.inverse[stored[i]];
    }
    *out = result;
    return RF2_QSA_REDUCTION_OK;
}

int rf2_qsa_fit_volume(const double samples[20], double out[4], int *used_fallback)
{
    if (!samples || !out || !finite_array(samples, 20)) {
        return RF2_QSA_REDUCTION_INVALID;
    }
    double rows[20];
    for (int i = 0; i < 4; ++i) {
        const double force = samples[i * 4];
        const double square = force * force;
        rows[i * 5] = 1.0;
        rows[i * 5 + 1] = force;
        rows[i * 5 + 2] = square;
        rows[i * 5 + 3] = force * square;
        rows[i * 5 + 4] = samples[i * 4 + 1];
    }
    if (!finite_array(rows, 20)) {
        return RF2_QSA_REDUCTION_RANGE;
    }
    const int status = solve_rows(rows, 4, 1);
    if (status == RF2_QSA_REDUCTION_RANGE) {
        return status;
    }
    const int fallback = status == RF2_QSA_REDUCTION_SINGULAR;
    double values[4] = {0};
    if (!fallback) {
        for (int i = 0; i < 4; ++i) {
            values[i] = rows[i * 5 + 4];
        }
    } else if (samples[0] < samples[18]) {
        const double denominator = samples[18] * samples[18] - samples[0] * samples[0];
        if (!isfinite(denominator) || denominator == 0.0) {
            return RF2_QSA_REDUCTION_RANGE;
        }
        const double quadratic = (samples[19] - samples[1]) / denominator;
        values[0] = samples[1] - quadratic * samples[0] * samples[0];
        values[2] = quadratic;
    }
    if (!finite_array(values, 4)) {
        return RF2_QSA_REDUCTION_RANGE;
    }
    memcpy(out, values, sizeof values);
    if (used_fallback) {
        *used_fallback = fallback;
    }
    return RF2_QSA_REDUCTION_OK;
}

static double negative_quiet_nan(void)
{
    const uint64_t bits = UINT64_C(0xfff8000000000000);
    double value;
    memcpy(&value, &bits, sizeof value);
    return value;
}

int rf2_qsa_blend_volume(const double cases[49], const double query[3],
                        double unloaded_volume, double header[4])
{
    if (!cases || !query || !header || !finite_array(cases, 49) ||
        !finite_array(query, 3) || !isfinite(unloaded_volume)) {
        return RF2_QSA_REDUCTION_INVALID;
    }
    double result[4] = {unloaded_volume, 0.0, 0.0, 0.0};
    if (cases[3] > 0.0) {
        double mixed[4];
        memcpy(mixed, cases + 3, sizeof mixed);
        for (int axis = 0; axis < 3; ++axis) {
            const double midpoint = cases[axis];
            const int selected = 1 + 2 * axis + (midpoint <= query[axis]);
            const double *side = cases + selected * 7;
            if (side[3] > 0.0) {
                const double numerator = query[axis] - midpoint;
                const double denominator = side[axis] - midpoint;
                if (numerator == 0.0 && denominator == 0.0) {
                    for (int i = 0; i < 4; ++i) {
                        mixed[i] = negative_quiet_nan();
                    }
                    break;
                }
                const double fraction = numerator / denominator;
                for (int i = 0; i < 4; ++i) {
                    mixed[i] = mixed[i] + (side[i + 3] - cases[i + 3]) * fraction;
                }
            }
        }
        const double scale = unloaded_volume / mixed[0];
        for (int i = 1; i < 4; ++i) result[i] = mixed[i] * scale;
    }
    memcpy(header, result, sizeof result);
    return finite_array(result, 4) ? RF2_QSA_REDUCTION_OK : RF2_QSA_REDUCTION_DIAGNOSTIC;
}

static double interpolate(const double x[37], const double y[37], double target)
{
    int upper = 1;
    while (upper < 36 && !(target < x[upper])) {
        ++upper;
    }
    const int lower = upper - 1;
    return ((target - x[lower]) / (x[upper] - x[lower])) *
           (y[upper] - y[lower]) + y[lower];
}

static int patch_d_sample(const double *samples, int angle, double step, float output[156])
{
    double x[37];
    double y[37];
    for (int i = 0; i < 10; ++i) {
        x[4 * i] = samples[(13 * i + angle) * 2];
        y[4 * i] = samples[(13 * i + angle) * 2 + 1];
    }
    for (int i = 0; i < 36; i += 4) {
        const double dx = x[i + 4] - x[i];
        const double dy = y[i + 4] - y[i];
        for (int j = 1; j <= 3; ++j) {
            const double weight = j * 0.25;
            x[i + j] = dx * weight + x[i];
            y[i + j] = dy * weight + y[i];
        }
    }
    for (int i = 1; i < 37; ++i) {
        if (!(x[i] > x[i - 1])) {
            return RF2_QSA_REDUCTION_INVALID;
        }
    }
    for (int c = 8; c < 36; c += 4) {
        if (y[c - 4] > 0.0 && y[c] > 0.0 && x[c - 8] < x[c] && x[c - 4] < x[c + 4]) {
            const double left = (y[c] - y[c - 8]) / (x[c] - x[c - 8]);
            const double right = (y[c + 4] - y[c - 4]) / (x[c + 4] - x[c - 4]);
            static const double weights[] = {0.0625, 0.25, 0.5625};
            for (int j = 0; j < 3; ++j) {
                const int i = c - 3 + j;
                const double previous = y[i];
                y[i] = (((x[i] - x[c]) * right + y[c]) - previous) * weights[j]
                     + (((x[i] - x[c - 4]) * left + y[c - 4]) - previous) * weights[2 - j]
                     + previous;
            }
        }
    }
    double depths[12];
    for (int i = 0; i < 12; ++i) {
        depths[i] = interpolate(x, y, i * step);
    }
    if (depths[0] > 0.0) {
        depths[0] = 0.0;
    }
    const double inverse_step = 1.0 / step;
    for (int pass = 0; pass < 10; ++pass) {
        for (int i = 0; i < 12; ++i) {
            const double low = i == 0 ? 0.0 : (double)i - 0.5;
            const double high = i == 11 ? 11.0 : (double)i + 0.5;
            double residual = 0.0;
            for (int j = 0; j < 7; ++j) {
                const double position = j * (high * step - low * step) * (1.0 / 6.0) + low * step;
                const double scaled = inverse_step * position;
                const int lower = scaled > 10.0 ? 10 : (int)scaled;
                const double smooth = (depths[lower + 1] - depths[lower]) *
                                      (scaled - lower) + depths[lower];
                residual = residual + (smooth - interpolate(x, y, position));
            }
            depths[i] = depths[i] - residual * 0.25 * (1.0 / 7.0);
            if (depths[0] > 0.0) {
                depths[0] = 0.0;
            }
        }
    }
    for (int i = 0; i < 12; ++i) {
        if (!isfinite(depths[i]) || fabs(depths[i]) > FLT_MAX) {
            return RF2_QSA_REDUCTION_RANGE;
        }
        output[i * 13 + angle] = (float)depths[i];
    }
    return RF2_QSA_REDUCTION_OK;
}

int rf2_qsa_reduce_patch_d(const double samples[260], double step, float out[156])
{
    if (!samples || !out || !finite_array(samples, 260) || !isfinite(step) || step <= 0.0) {
        return RF2_QSA_REDUCTION_INVALID;
    }
    if (!isfinite(1.0 / step) || step > DBL_MAX / 12.0) {
        return RF2_QSA_REDUCTION_RANGE;
    }
    float result[156];
    for (int angle = 0; angle < 13; ++angle) {
        const int status = patch_d_sample(samples, angle, step, result);
        if (status != RF2_QSA_REDUCTION_OK) {
            return status;
        }
    }
    memcpy(out, result, sizeof result);
    return RF2_QSA_REDUCTION_OK;
}

static double middle_coordinate(const double *raw, int nodes, int test)
{
    const size_t start = (size_t)test * (size_t)nodes * 52 + 6 * 4;
    const size_t left = (size_t)(nodes - 1) / 2;
    const size_t right = (size_t)nodes / 2;
    return (raw[start + left * 52] + raw[start + right * 52]) * 0.5;
}

int rf2_qsa_reduce_patch_case(int nodes, int sections, const double *profile,
                             const double *raw, const double headers[32],
                             const double volume_samples[20], double step,
                             double *areas, double *processed,
                             double patch_r[16], float *patch_d)
{
    if (!headers || !patch_r || !patch_d || !finite_array(headers, 32) ||
        !isfinite(step) || step <= 0.0) {
        return RF2_QSA_REDUCTION_INVALID;
    }
    const int prepared = rf2_patch_prepare_records(nodes, sections, profile, raw, areas, processed);
    if (prepared != 0) {
        return prepared == -402 ? RF2_QSA_REDUCTION_RANGE : RF2_QSA_REDUCTION_INVALID;
    }
    double r[16];
    memcpy(r, headers, sizeof r);
    const double first = middle_coordinate(raw, nodes, 0);
    const double last = middle_coordinate(raw, nodes, 9);
    const double delta = last - first;
    if (!isfinite(delta)) {
        return RF2_QSA_REDUCTION_RANGE;
    }
    if (delta > 0.0) {
        const double reciprocal = 1.0 / delta;
        r[14] = (headers[16] - headers[0]) * reciprocal;
        r[15] = (headers[22] - headers[6]) * reciprocal;
        r[0] = r[0] - first * r[14];
        r[6] = r[6] - first * r[15];
    }
    const int fit = rf2_qsa_fit_volume(volume_samples, r + 10, NULL);
    if (fit != RF2_QSA_REDUCTION_OK) {
        return fit;
    }
    if (!finite_array(r, 16)) {
        return RF2_QSA_REDUCTION_RANGE;
    }
    for (int node = 0; node < nodes; ++node) {
        double samples[260];
        for (size_t test = 0; test < 10; ++test) {
            for (size_t angle = 0; angle < 13; ++angle) {
                const double *record = processed + ((test * (size_t)nodes + (size_t)node) * 13 + angle) * 4;
                samples[(test * 13 + angle) * 2] = record[0];
                samples[(test * 13 + angle) * 2 + 1] = record[3];
            }
        }
        const int status = rf2_qsa_reduce_patch_d(samples, step, patch_d + (size_t)node * 156);
        if (status != RF2_QSA_REDUCTION_OK) {
            return status;
        }
    }
    memcpy(patch_r, r, sizeof r);
    return RF2_QSA_REDUCTION_OK;
}
