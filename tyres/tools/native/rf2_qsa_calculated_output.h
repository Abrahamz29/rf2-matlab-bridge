#ifndef RF2_QSA_CALCULATED_OUTPUT_H
#define RF2_QSA_CALCULATED_OUTPUT_H

#include "rf2_qsa_reduction.h"
#include "rf2_tgm_codec.h"

#ifdef __cplusplus
extern "C" {
#endif

enum rf2_calculated_status {
    RF2_CALCULATED_OK = 0,
    RF2_CALCULATED_INVALID = 1,
    RF2_CALCULATED_INCOMPLETE = 2,
    RF2_CALCULATED_NONFINITE = 3,
    RF2_CALCULATED_OOM = 4,
    RF2_CALCULATED_DIAGNOSTIC = 5
};

typedef struct {
    unsigned steps;
    double residual, threshold;
} rf2_calculated_completion;

typedef struct {
    double condition[3];
    double baseline[9];
    const double *profile;
    size_t profile_words;
    struct rf2_qsa_ring_observation test[5];
    rf2_calculated_completion completion[5];
} rf2_calculated_point;

typedef struct {
    unsigned index;
    double deflection_step;
    double r[16];
    const float *d;
    size_t d_words;
    double load_volume[20];
    rf2_calculated_completion completion[10];
} rf2_calculated_patch;

typedef struct {
    double total_mass, ring_mass;
    double total_inertia[3], ring_inertia[3];
} rf2_calculated_properties;

/* Source constructor (unloaded reference) mesh, positions in XYZ order and
   one ring factor per profile. No historical TGM mass or inertia is used. */
int rf2_calculated_standard_properties(const double *positions, const double *masses,
                                       size_t count, const double *factors, size_t nodes,
                                       rf2_calculated_properties *out);

/* Assemble the little-endian LookupV2/PatchV1 transport from ordered completed
   structural and contact tests. Caller binds convergence data to its actual
   source checkpoints. Template is used only for the numeric QSA axes/layout.
   A singleton NaN payload is returned only with allow_singleton_diagnostic,
   then with DIAGNOSTIC status. Free any returned payload with codec free. */
int rf2_calculated_lookup(const char *text, size_t text_size,
                          const rf2_calculated_point *points, size_t point_count,
                          const rf2_calculated_patch *patches, size_t patch_count,
                          double total_mass, int allow_singleton_diagnostic,
                          rf2_tgm_payload *out);

#ifdef __cplusplus
}
#endif
#endif
