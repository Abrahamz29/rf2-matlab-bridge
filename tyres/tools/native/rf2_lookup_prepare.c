#include "rf2_lookup_prepare.h"

#include <float.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>

static const double pi = 0x1.921fb54442d18p+1;

static double crossing(double a, double b, double target)
{
    a -= target;
    b -= target;
    while (a < -pi) a += 2.0 * pi;
    while (a >= pi) a -= 2.0 * pi;
    while (b < -pi) b += 2.0 * pi;
    while (b >= pi) b -= 2.0 * pi;
    if (a * b <= 0.0) {
        return a == 0.0 && b == 0.0 ? 0.5 : a / (a - b);
    }
    return -1.0;
}

static double angle_at(const double *g, size_t nodes, size_t i)
{
    const double *p = g + 3 * i;
    double incoming = i == 0 ? 0.0 : atan2(p[1] - p[-2], p[0] - p[-3]);
    const double outgoing = i + 1 == nodes ? incoming + pi : atan2(p[1] - p[4], p[0] - p[3]);
    if (i == 0) {
        incoming = outgoing - pi;
    }
    double half = (outgoing - incoming) * 0.5;
    if (half <= 0.0) {
        half += pi;
    }
    return incoming + half + pi * 0.5;
}

static int advance(const double *lengths, size_t count, double distance,
                   struct rf2_lookup_sample *at)
{
    while (at->index < count) {
        const double left = 1.0 - at->fraction;
        const double remaining = left * lengths[at->index];
        if (distance <= remaining) {
            at->fraction += remaining > 0.0 ? (distance / remaining) * left : 0.0;
            return 0;
        }
        distance -= remaining;
        ++at->index;
        at->fraction = 0.0;
    }
    return -2;
}

int rf2_lookup_profile_samples(const double *geometry, size_t nodes, double camber_degrees,
                               struct rf2_lookup_sample samples[7])
{
    if (!geometry || !samples || nodes < 2 || nodes > SIZE_MAX / (3 * sizeof(double)) ||
        !isfinite(camber_degrees) || camber_degrees <= 0.0 || camber_degrees > 180.0) {
        return -1;
    }
    for (size_t i = 0; i < nodes; ++i) {
        if (!isfinite(geometry[i * 3]) || !isfinite(geometry[i * 3 + 1])) {
            return -1;
        }
    }
    const double camber = (camber_degrees * pi) / 180.0;
    const double left_target = (double)nodes / 3.0;
    const double right_target = ((double)nodes * 2.0) / 3.0;
    double left = -1e9;
    double right = -1e9;
    double a = angle_at(geometry, nodes, 0);
    for (size_t i = 0; i + 1 < nodes; ++i) {
        const double b = angle_at(geometry, nodes, i + 1);
        const double l = crossing(a, b, camber);
        const double r = crossing(a, b, -camber);
        if (l >= 0.0 && fabs(l + i - left_target) < fabs(left - left_target)) left = l + i;
        if (r >= 0.0 && fabs(r + i - right_target) < fabs(right - right_target)) right = r + i;
        a = b;
    }
    if (left == -1e9 || right == -1e9) {
        return -2;
    }
    left = fmin(fmax(left, 1e-9), nodes - 1 - 1e-9);
    right = fmin(fmax(right, 1e-9), nodes - 1 - 1e-9);
    if (!(right > left) || right >= (double)(nodes - 1)) {
        return -2;
    }

    double *lengths = malloc((nodes - 1) * sizeof(double));
    if (!lengths) {
        return -3;
    }
    for (size_t i = 0; i + 1 < nodes; ++i) {
        const double dx = geometry[3 * i + 3] - geometry[3 * i];
        const double dy = geometry[3 * i + 4] - geometry[3 * i + 1];
        lengths[i] = sqrt(dx * dx + dy * dy);
        if (!isfinite(lengths[i]) || lengths[i] <= 0.0) {
            free(lengths);
            return -2;
        }
    }
    const size_t il = (size_t)left;
    const size_t ir = (size_t)right;
    const double left_partial = (left - il) * lengths[il];
    const double right_partial = (right - ir) * lengths[ir];
    double width = right_partial - left_partial;
    for (size_t i = il; i < ir; ++i) width += lengths[i];
    const double half_interval = (width * (1.0 / 7.0)) * 0.5;
    double left_length = left_partial;
    for (size_t i = 0; i < il; ++i) left_length += lengths[i];

    struct rf2_lookup_sample cursor = {0, 0.0};
    int status = advance(lengths, nodes - 1, left_length * 0.5, &cursor);
    if (!status) status = advance(lengths, nodes - 1, left_length * 0.5, &cursor);
    for (int i = 0; i < 7 && !status; ++i) {
        status = advance(lengths, nodes - 1, half_interval, &cursor);
        if (!status) {
            samples[i] = cursor;
            status = advance(lengths, nodes - 1, half_interval, &cursor);
        }
    }
    free(lengths);
    return status;
}

static double read_double(const uint8_t *raw)
{
    uint64_t bits = 0;
    for (unsigned i = 0; i < 8; ++i) bits |= (uint64_t)raw[i] << (8 * i);
    double value;
    memcpy(&value, &bits, sizeof value);
    return value;
}

static int narrow(double value, float *out)
{
    if (!isfinite(value) || fabs(value) > FLT_MAX) {
        return -2;
    }
    *out = (float)value;
    return 0;
}

int rf2_lookup_prepare(const uint8_t *lookup, size_t length, size_t nodes, size_t points,
                       const struct rf2_lookup_sample samples[7],
                       const struct rf2_lookup_scales *scales, float *runtime52)
{
    if (!lookup || !samples || !scales || !runtime52 || nodes < 2 || points == 0 ||
        nodes > (SIZE_MAX / 32) - 6 || points > SIZE_MAX / (52 * sizeof(float))) {
        return -1;
    }
    const size_t stride = (nodes + 6) * 32;
    if (length % stride || length / stride != points) {
        return -1;
    }
    for (int i = 0; i < 7; ++i) {
        if (samples[i].index >= nodes - 1 || !isfinite(samples[i].fraction) ||
            samples[i].fraction < 0.0 || samples[i].fraction > 1.0) {
            return -1;
        }
    }
    if (!isfinite(scales->size[0]) || !isfinite(scales->size[1])) return -1;
    for (int i = 0; i < 3; ++i) {
        if (!isfinite(scales->inertia[i]) || fabs(scales->inertia[i]) > FLT_MAX ||
            (scales->override_enabled &&
             (!isfinite(scales->inertia_override[i]) || scales->inertia_override[i] <= 0.0 ||
              !isfinite(scales->source_ring_inertia[i]) || scales->source_ring_inertia[i] <= 0.0 ||
              !isfinite(scales->source_total_inertia[i])))) {
            return -1;
        }
    }
    for (size_t point = 0; point < points; ++point) {
        const uint8_t *record = lookup + point * stride;
        float *row = runtime52 + point * 52;
        for (int i = 0; i < 24; ++i) {
            if (narrow(read_double(record + 8 * i), row + i)) return -2;
        }
        for (int i = 0; i < 7; ++i) {
            const uint8_t *a = record + 192 + samples[i].index * 32;
            const double t = samples[i].fraction;
            double mixed[4];
            for (int j = 0; j < 4; ++j) {
                const double base = read_double(a + j * 8);
                mixed[j] = (read_double(a + 32 + j * 8) - base) * t + base;
                if (!isfinite(mixed[j])) return -2;
            }
            float *destination = row + 24 + i * 4;
            const double norm = sqrt(mixed[3] * mixed[3] + mixed[2] * mixed[2]);
            if (!isfinite(norm) || narrow(mixed[0] * scales->size[0], destination) ||
                narrow(mixed[1] * scales->size[1], destination + 1)) {
                return -2;
            }
            destination[2] = norm > 0.0 ? (float)((1.0 / norm) * mixed[2]) : 0.0f;
            destination[3] = norm > 0.0 ? (float)((1.0 / norm) * mixed[3]) : -1.0f;
            if (!isfinite(destination[2]) || !isfinite(destination[3])) return -2;
        }
        for (int i = 0; i < 3; ++i) {
            if (scales->override_enabled &&
                (narrow((scales->inertia_override[i] / scales->source_ring_inertia[i]) *
                        scales->source_total_inertia[i], row + i) ||
                 narrow(scales->inertia_override[i], row + 5 + i))) {
                return -2;
            }
            if (scales->inertia[i] != 1.0) {
                row[i] = (float)scales->inertia[i] * row[i];
                row[5 + i] = (float)scales->inertia[i] * row[5 + i];
                if (!isfinite(row[i]) || !isfinite(row[5 + i])) return -2;
            }
        }
    }
    return 0;
}
