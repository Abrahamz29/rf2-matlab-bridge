#ifndef RF2_QSA_REDUCTION_H
#define RF2_QSA_REDUCTION_H

#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif

enum rf2_qsa_reduction_status {
    RF2_QSA_REDUCTION_OK = 0,
    RF2_QSA_REDUCTION_INVALID = 1,
    RF2_QSA_REDUCTION_SINGULAR = 2,
    RF2_QSA_REDUCTION_RANGE = 3,
    RF2_QSA_REDUCTION_DIAGNOSTIC = 4
};

struct rf2_qsa_ring_observation {
    double center[3];
    double rotation[3];
};

struct rf2_qsa_structural_result {
    double compliance[36];
    double inverse[36];
    double packed_inverse[12];
};

/* Observations: baseline, Fx, Mx, Fy, My. Matrices use native row order.
 * The result is written only on success. */
int rf2_qsa_reduce_structure(double mass,
                            const struct rf2_qsa_ring_observation observations[5],
                            struct rf2_qsa_structural_result *out);

/* Ten interleaved load-N/volume-m³ pairs. The return is the selected native
 * cubic or its quadratic fallback. Optional fallback flag is 0 or 1. */
int rf2_qsa_fit_volume(const double samples[20], double coefficients[4],
                       int *used_fallback);

/* Seven packed cases [pressure, K, rotation coordinate, c0..c3] in
 * MID/LGP/HGP/LCT/HCT/LRS/HRS order. Nonfinite native blend results are
 * returned with DIAGNOSTIC and must be excluded from a runtime table. */
int rf2_qsa_blend_volume(const double cases[49], const double query[3],
                        double unloaded_volume, double header[4]);

/* One profile station; input indexed [test][circumferential sample][x/y],
 * output indexed [depth][circumferential sample]. Both arrays are row-major. */
int rf2_qsa_reduce_patch_d(const double samples[260], double step, float out[156]);

/* Finish one PatchV1 case from ten converged test records. Native row-major
 * arrays: original_profile_xy[nodes][2], raw[10][nodes][13][4],
 * headers[2][16] (first and last), volume_samples[10][2].
 * Work buffers: areas[nodes], processed[10][nodes][13][4]. No array overlap.
 * Outputs: patch_r[16], patch_d[nodes][12][13]. Consume only on success. */
int rf2_qsa_reduce_patch_case(int nodes, int sections, const double *original_profile_xy,
                             const double *raw, const double headers[32],
                             const double volume_samples[20], double step,
                             double *areas, double *processed,
                             double patch_r[16], float *patch_d);

#ifdef __cplusplus
}
#endif

#endif
