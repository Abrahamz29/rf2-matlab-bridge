/* The finite CRT angle branches and ordered ring reduction used by
 * qsa_native_crt_atan.py and qsa_observers.py. Return failure outside the
 * supported domain so the caller uses its complete Python implementation. */
#include <math.h>
#include <stdint.h>
#include <stddef.h>
#include <string.h>

static const double pi = 3.141592653589793;

static uint64_t bits(double x)
{
    uint64_t u;
    memcpy(&u, &x, sizeof(u));
    return u;
}

static double word(uint64_t u)
{
    double x;
    memcpy(&x, &u, sizeof(x));
    return x;
}

static int exponent(double x)
{
    return (int)((bits(x) >> 52) & 0x7ff);
}

static double table_correction(double num, double den, double ratio,
                               const double *highs, const double *lows, double *high)
{
    int i = (int)(ratio * 256.0 + 0.5) - 16;
    if (i < 0 || i >= 241) return NAN;
    double t = (i + 16) * 0.00390625;
    int scale = -ilogb(den);
    int first = scale / 2;
    double a = ldexp(ldexp(num, first), scale - first);
    double b = ldexp(ldexp(den, first), scale - first);
    double b_high = word(bits(b) & UINT64_C(0xfffffffff8000000));
    double corr = ((a - b_high * t) - (b - b_high) * t) / (t * a + b);
    *high = highs[i];
    return (corr + lows[i]) - (0.33333333333224097 - corr * corr * 0.19999918038989142)
                               * corr * corr * corr;
}

static double small_correction(double num, double den, double ratio)
{
    double square = ratio * ratio;
    double ratio_high = word(bits(ratio) & UINT64_C(0xffffffff00000000));
    double den_high = word(bits(den) & UINT64_C(0xffffffff00000000));
    double corr = num - ratio_high * den_high;
    corr -= (den - den_high) * ratio_high;
    corr -= (ratio - ratio_high) * den;
    corr /= den;
    double poly = 0.11110736283514526 - square * 0.09002981028544979;
    poly = 0.1428571356180717 - poly * square;
    poly = 0.19999999999393223 - poly * square;
    poly = 0.3333333333333317 - poly * square;
    corr -= poly * square * ratio;
    return corr + ratio;
}

static double angle(double y, double x, const double *highs, const double *lows)
{
    if (!isfinite(x) || !isfinite(y)) return NAN;
    if (y == 0.0) return signbit(x) ? copysign(pi, y) : y;
    if (x == 0.0) return copysign(1.5707963267948966, y);
    int ex = exponent(x), ey = exponent(y);
    if (!ex || !ey) return NAN;
    if (ex < 0x3fd && ey < 0x3fd) {
        x = word(bits(x) + UINT64_C(0x4000000000000000));
        y = word(bits(y) + UINT64_C(0x4000000000000000));
    }
    int gap = ey - ex;
    if (gap > 0x38) return copysign(1.5707963267948966, y);
    if (gap < -0x1c && x > 0.0) return gap > -0x3ff ? y / x : NAN;
    if (gap < -0x38 && x < 0.0) return copysign(pi, y);
    double ax = fabs(x), ay = fabs(y);
    int swap = ax < ay;
    double num = swap ? ax : ay, den = swap ? ay : ax;
    double ratio = num / den, high = 0.0, corr;
    if (ratio > 0.0625)
        corr = table_correction(num, den, ratio, highs, lows, &high);
    else if (ratio >= 1e-8)
        corr = small_correction(num, den, ratio);
    else
        corr = ratio == 0.0 ? NAN : ratio;
    if (swap) {
        high = 1.5707963267948966 - high;
        corr = 6.123233995736766e-17 - corr;
    }
    if (x < 0.0) {
        high = 3.1415926218032837 - high;
        corr = 3.178650954705639e-08 - corr;
    }
    double result = high + corr;
    return y < 0.0 ? -result : result;
}

__declspec(dllexport) int rf2_qsa_patch_ring(size_t count, size_t sections, size_t layers, size_t nodes,
    const double *positions, const double *masses, const double *factors, const double *inner, const double *outer,
    const double *sincos, const double *high, const double *low, double *out)
{
    if (!positions || !masses || !factors || !inner || !outer || !sincos || !high || !low || !out ||
        !sections || !layers || !nodes || sections > count / layers || sections * layers > count / nodes ||
        sections * layers * nodes != count || count > SIZE_MAX / 3)
        return -1;
    double total = 0., center[3] = {0}, numerator[3] = {0}, denominator[3] = {0};
    for (size_t i = 0; i < count; ++i) {
        double weight = masses[i] * factors[i % nodes];
        if (!isfinite(weight) || masses[i] < 0.) return -1;
        total += weight;
        for (size_t axis = 0; axis < 3; ++axis) {
            double coordinate = positions[3 * i + axis];
            if (!isfinite(coordinate)) return -1;
            center[axis] += weight * coordinate;
        }
    }
    if (total == 0.) return -1;
    double inverse = 1. / total;
    for (int j = 0; j < 3; ++j) center[j] *= inverse;

    static const int first[3] = {2, 0, 1}, second[3] = {1, 2, 0};
    static const int pidx[3] = {2, 2, 1}, qidx[3] = {1, 0, 0};
    for (size_t section = 0; section < sections; ++section) {
        for (size_t layer = 0; layer < layers; ++layer) {
            double fraction = layers == 1 ? 0. : (double)layer / (layers - 1);
            for (size_t n = 0; n < nodes; ++n) {
                size_t i = (section * layers + layer) * nodes + n;
                double rad = (outer[2*n + 1] - inner[2*n + 1]) * fraction + inner[2*n + 1];
                double ref[3] = {(outer[2*n] - inner[2*n]) * fraction + inner[2*n],
                                 rad * sincos[2*section + 1], rad * sincos[2*section]};
                double cur[3] = {positions[3*i] - center[0], positions[3*i + 1] - center[1],
                                 positions[3*i + 2] - center[2]};
                for (int axis = 0; axis < 3; ++axis) {
                    int j = first[axis], k = second[axis], p = pidx[axis], q = qidx[axis];
                    double delta = angle(cur[j], cur[k], high, low) - angle(ref[j], ref[k], high, low);
                    if (!isfinite(delta)) return -1;
                    if (delta >= pi) delta -= 2. * pi;
                    else if (delta < -pi) delta += 2. * pi;
                    double radius = (sqrt(cur[p]*cur[p] + cur[q]*cur[q])
                                   + sqrt(ref[p]*ref[p] + ref[q]*ref[q])) * .5;
                    double weight = radius * radius * (masses[i] * factors[n]);
                    denominator[axis] += weight;
                    numerator[axis] += weight * delta;
                }
            }
        }
    }
    for (int axis = 0; axis < 3; ++axis) {
        if (denominator[axis] == 0.) return -1;
        out[axis] = numerator[axis] / denominator[axis];
        if (!isfinite(out[axis])) return -1;
    }
    return 0;
}

__declspec(dllexport) int rf2_qsa_copy_patch_rotations(const double *records, size_t record_count,
                                                        double *out, size_t double_count)
{
    if (!records || !out || !record_count || record_count > SIZE_MAX / (23 * sizeof(double)) ||
        double_count != 9 * record_count) return -1;
    for (size_t t = 0; t < record_count; ++t)
        memcpy(out + 9*t, records + 23*t, 9 * sizeof(double));
    return 0;
}
