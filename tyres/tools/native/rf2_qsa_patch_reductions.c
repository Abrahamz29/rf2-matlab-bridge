/* Terminal observers only. Match qsa_air_volume.air_volume and
 * qsa_convergence.completion_metric in their scalar traversal and association. */
#include <math.h>
#include <stddef.h>
#include <stdint.h>

__declspec(dllexport) int rf2_qsa_patch_air_volume(
    const double *positions, size_t count, size_t nodes, size_t layers, size_t sections,
    const double *inner_x, double rim_volume, double *out)
{
    if (!positions || !inner_x || !out || nodes < 2 || !layers || !sections ||
        nodes > SIZE_MAX / layers || nodes * layers > SIZE_MAX / sections ||
        count != nodes * layers * sections || count > SIZE_MAX / (3 * sizeof(double)) ||
        !isfinite(rim_volume)) return -1;
    for (size_t i = 0; i < 3 * count; ++i) if (!isfinite(positions[i])) return -1;
    for (size_t i = 0; i < nodes; ++i) if (!isfinite(inner_x[i])) return -1;
    const size_t stride = nodes * layers * 3;
    double accumulated = 0.;
    for (size_t s = 0; s < sections; ++s) {
        const double *start = positions + s * stride;
        const double *next = positions + ((s + 1) % sections) * stride;
        for (size_t i = 0; i + 1 < nodes; ++i) {
            const double *a = start + 3*i, *b = next + 3*i, *c = b + 3, *d = a + 3;
            accumulated = a[0]*(b[2]*c[1] - b[1]*c[2]) + a[1]*(b[0]*c[2] - c[0]*b[2]) +
                          a[2]*(c[0]*b[1] - b[0]*c[1]) + accumulated +
                          a[0]*(c[2]*d[1] - c[1]*d[2]) + a[1]*(c[0]*d[2] - d[0]*c[2]) +
                          a[2]*(d[0]*c[1] - c[0]*d[1]);
        }
        /* Signed zeros in the two bead closures are part of the native order. */
        const double *a = start, *b = next, *c = start + 3*(nodes-1), *d = next + 3*(nodes-1);
        const double zero_b = b[0]*0., zero_c = c[0]*0.;
        accumulated = (b[2]*inner_x[0] - zero_b)*a[1] + (b[1]*0. - b[2]*0.)*a[0] +
                      (zero_b - b[1]*inner_x[0])*a[2] + accumulated +
                      (inner_x[nodes-1]*c[2] - zero_c)*d[1] + (c[1]*0. - c[2]*0.)*d[0] +
                      (zero_c - inner_x[nodes-1]*c[1])*d[2];
    }
    *out = accumulated * 0.16666666666666666 - rim_volume;
    return isfinite(*out) ? 0 : -1;
}

__declspec(dllexport) int rf2_qsa_patch_force_norms(const double *forces, size_t count, double out[2])
{
    if (!forces || !out || !count || count > SIZE_MAX / (3 * sizeof(double))) return -1;
    double sum = 0., maximum = 0.;
    for (size_t i = 0; i < count; ++i) {
        const double *f = forces + 3*i;
        const double norm = sqrt((f[0]*f[0] + f[1]*f[1]) + f[2]*f[2]);
        if (!isfinite(norm)) return -1;
        if (maximum <= norm) maximum = norm;
        sum += norm;
    }
    out[0] = sum;
    out[1] = maximum;
    return 0;
}
