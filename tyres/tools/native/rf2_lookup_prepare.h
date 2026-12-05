#ifndef RF2_LOOKUP_PREPARE_H
#define RF2_LOOKUP_PREPARE_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

struct rf2_lookup_sample {
    size_t index;
    double fraction;
};

struct rf2_lookup_scales {
    double size[2];
    double inertia[3];
    int override_enabled;
    double inertia_override[3];
    double source_ring_inertia[3];
    double source_total_inertia[3];
};

/* Original TGM profile (axial, radial, thickness), camber limit in degrees.
 * Returns 0 on success, -1 invalid input, -2 unsupported profile, -3 allocation failure. */
int rf2_lookup_profile_samples(const double *geometry, size_t nodes, double camber_degrees,
                               struct rf2_lookup_sample samples[7]);

/* Compact LookupV2 little-endian records to row-major Runtime52. Output is
 * usable only on success. Returns 0, -1 invalid shape, -2 nonfinite result. */
int rf2_lookup_prepare(const uint8_t *lookup, size_t length, size_t nodes, size_t points,
                       const struct rf2_lookup_sample samples[7],
                       const struct rf2_lookup_scales *scales, float *runtime52);

#ifdef __cplusplus
}
#endif

#endif
