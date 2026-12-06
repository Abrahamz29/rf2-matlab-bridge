#ifndef RF2_TGM_CODEC_H
#define RF2_TGM_CODEC_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define RF2_TGM_PATCH_CASES 11

typedef enum {
    RF2_TGM_OK = 0,
    RF2_TGM_INVALID_ARGUMENT,
    RF2_TGM_MISSING_PAYLOAD,
    RF2_TGM_UNSUPPORTED_VERSION,
    RF2_TGM_INVALID_FORMAT,
    RF2_TGM_INVALID_SHAPE,
    RF2_TGM_CHECKSUM_MISMATCH,
    RF2_TGM_OUT_OF_MEMORY
} rf2_tgm_status;

typedef struct {
    size_t node_count;
    /* GaugePressure, CarcassTemperature, RotationSquared. */
    size_t axis_counts[3];
} rf2_tgm_layout;

typedef struct {
    uint8_t *r;
    size_t r_size;
    uint8_t *d;
    size_t d_size;
} rf2_tgm_patch_payload;

typedef struct {
    rf2_tgm_layout layout;
    uint8_t *lookup;
    size_t lookup_size;
    double deflection_step;
    /* MID, LGP, HGP, LCT, HCT, LRS, HRS, NFX, PFX, NFZ, PFZ. */
    rf2_tgm_patch_payload patches[RF2_TGM_PATCH_CASES];
} rf2_tgm_payload;

typedef struct {
    double coordinate_scales[2];
    double inertia_multipliers[3];
    int has_inertia_override;
    double inertia_override[3];
    double source_ring_inertia[3];
    double source_total_inertia[3];
} rf2_tgm_lookup_scales;

const char *rf2_tgm_status_message(rf2_tgm_status status);
const char *rf2_tgm_patch_name(size_t case_index);

/* Text is length-delimited. A trailing NUL is not part of text_size. */
rf2_tgm_status rf2_tgm_read_layout(const char *text, size_t text_size,
                                  rf2_tgm_layout *out);

/* Caller allocates axis_counts[i] doubles at values[i]. Each axis is finite
   and strictly increasing in file order. Singletons are allowed. Discard
   partial output if a malformed declaration or layout mismatch is reported. */
rf2_tgm_status rf2_tgm_read_axes(const char *text, size_t text_size,
                                const rf2_tgm_layout *layout, double *const values[3]);

/* Also read the finite nonnegative lateral/longitudinal Patch test magnitudes
   from QuasiStaticAnalysis. An absent key uses the native 2500 N default. */
rf2_tgm_status rf2_tgm_read_patch_axes(const char *text, size_t text_size,
                                      const rf2_tgm_layout *layout, double *const values[3],
                                      double patch_forces[2]);

/* Read one Geometry=(X,Y,thickness) per Node section in file order into
   geometry[3 * node_count] and the explicit RealtimeCamberLimit in degrees. */
rf2_tgm_status rf2_tgm_read_profile(const char *text, size_t text_size, size_t node_count,
                                   double *geometry, double *camber_limit_degrees);

/* Require explicit Realtime SizeMultiplier and MassInertiaMultiplier. The
   optional TemporaryRingMassInertia enables its three inertia overrides
   only when all three are positive, matching the source runtime. */
rf2_tgm_status rf2_tgm_read_lookup_scales(const char *text, size_t text_size,
                                         rf2_tgm_lookup_scales *out);

/* Read verifies declared layout, stream shapes and checksums. On success out
   owns its little-endian buffers. Pass an empty out or free it before reuse.
   A missing PatchV1 section is allowed. Physical validity is a caller check. */
rf2_tgm_status rf2_tgm_read_payload(const char *text, size_t text_size,
                                   rf2_tgm_payload *out);
void rf2_tgm_payload_free(rf2_tgm_payload *payload);

/* Writes v1.103 layout. Replaces legacy and modern payload sections while
   preserving other text and the input line-ending convention. On success
   *out owns a trailing-NUL copy, with *out_size excluding that terminator.
   The caller must ensure the QSA axis values correspond to the payload. */
rf2_tgm_status rf2_tgm_replace_payload(const char *text, size_t text_size,
                                      const rf2_tgm_payload *payload,
                                      char **out, size_t *out_size);
void rf2_tgm_text_free(char *text);

#ifdef __cplusplus
}
#endif
#endif
