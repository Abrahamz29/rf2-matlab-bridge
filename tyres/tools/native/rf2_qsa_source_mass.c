/* Accumulate the signed reference masses and volumes in the source initializer's
   exact cell, tetrahedron and node order. The caller supplies its tetrahedral table. */
#include <limits.h>
#include <math.h>
#include <stdint.h>
#include <stddef.h>

typedef struct {
    void *data;
    size_t bytes;
} rf2_mass_buffer;

enum { TETRAHEDRA, COORDINATES, DENSITIES, MASSES, VOLUMES, BUFFER_COUNT };

__declspec(dllexport) int rf2_qsa_source_mass_v1(int sectors, int layers, int nodes,
                                                 const rf2_mass_buffer *buffers, size_t buffer_count)
{
    if (!buffers || buffer_count != BUFFER_COUNT || sectors < 3 || layers < 2 || nodes < 2 ||
        (size_t)sectors > SIZE_MAX / (size_t)layers / (size_t)nodes)
        return 1;
    size_t count = (size_t)sectors * (size_t)layers * (size_t)nodes;
    if (count > INT_MAX / 3 || count > SIZE_MAX / (3 * sizeof(double))) return 1;
    size_t lengths[BUFFER_COUNT] = {40 * sizeof(uint32_t), 3 * count * sizeof(double),
        (size_t)(nodes - 1) * sizeof(double), count * sizeof(double), count * sizeof(double)};
    for (size_t i = 0; i < BUFFER_COUNT; ++i)
        if (!buffers[i].data || buffers[i].bytes != lengths[i]) return 1;

    const uint32_t *tetra = buffers[TETRAHEDRA].data;
    const double *xyz = buffers[COORDINATES].data, *density = buffers[DENSITIES].data;
    double *mass = buffers[MASSES].data, *volume = buffers[VOLUMES].data;
    for (int i = 0; i < 40; ++i) if (tetra[i] > 7) return 2;
    for (size_t i = 0; i < 3 * count; ++i) if (!isfinite(xyz[i])) return 2;
    for (int i = 0; i < nodes - 1; ++i) if (!isfinite(density[i])) return 2;
    for (size_t i = 0; i < count; ++i) {
        mass[i] = 1.1754943508222875e-38;
        volume[i] = 0.;
    }

    for (int s = 0; s < sectors; ++s) {
        int next = (s + 1) % sectors;
        for (int l = 0; l < layers - 1; ++l) {
            for (int p = 0; p < nodes - 1; ++p) {
                int left = (s * layers + l) * nodes + p;
                int right = (next * layers + l) * nodes + p;
                int ids[8] = {left, left+1, left+nodes, left+nodes+1,
                              right, right+1, right+nodes, right+nodes+1};
                for (int t = 0; t < 10; ++t) {
                    const uint32_t *local = tetra + 4*t;
                    const double *a = xyz + 3*ids[local[0]], *b = xyz + 3*ids[local[1]];
                    const double *c = xyz + 3*ids[local[2]], *d = xyz + 3*ids[local[3]];
                    double ax = b[0]-a[0], ay = b[1]-a[1], az = b[2]-a[2];
                    double bx = c[0]-a[0], by = c[1]-a[1], bz = c[2]-a[2];
                    double cx = d[0]-a[0], cy = d[1]-a[1], cz = d[2]-a[2];
                    double dv = (cy*(az*bx-bz*ax) + (ay*bz-az*by)*cx + cz*(ax*by-ay*bx))
                                * 0.020833333333333332;
                    double dm = dv * density[p];
                    for (int i = 0; i < 4; ++i) {
                        int id = ids[local[i]];
                        mass[id] = dm + mass[id];
                        volume[id] = dv + volume[id];
                    }
                }
            }
        }
    }
    for (size_t i = 0; i < count; ++i)
        if (!isfinite(mass[i]) || !isfinite(volume[i])) return 3;
    return 0;
}
