#include "rf2_qsa_calculated_output.h"

#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

static int finite_array(const double *values, size_t count)
{
    for (size_t i = 0; i < count; ++i) if (!isfinite(values[i])) return 0;
    return 1;
}

static int equal_double(double a, double b)
{
    return memcmp(&a, &b, sizeof a) == 0;
}

static uint64_t bits64(double word)
{
    uint64_t bits;
    memcpy(&bits, &word, sizeof bits);
    return bits;
}

static void pack_double(uint8_t *out, double word)
{
    uint64_t bits = bits64(word);
    for (int byte = 0; byte < 8; ++byte) out[byte] = (uint8_t)(bits >> (8 * byte));
}

static void pack_float(uint8_t *out, float word)
{
    uint32_t bits;
    memcpy(&bits, &word, sizeof bits);
    for (int byte = 0; byte < 4; ++byte) out[byte] = (uint8_t)(bits >> (8 * byte));
}

int rf2_calculated_standard_properties(const double *positions, const double *masses,
                                       size_t count, const double *factors, size_t nodes,
                                       rf2_calculated_properties *out)
{
    if (!positions || !masses || !factors || !out || nodes < 2 || count < nodes ||
        count % nodes || count > SIZE_MAX / 3 || !finite_array(positions, count * 3) ||
        !finite_array(masses, count) || !finite_array(factors, nodes)) return RF2_CALCULATED_INVALID;
    for (size_t i = 0; i < nodes; ++i) if (factors[i] < 0.0) return RF2_CALCULATED_INVALID;
    rf2_calculated_properties value = {0};
    double sums[2][3] = {{0}};
    for (size_t i = 0; i < count; ++i) {
        double mass = masses[i], ring_weight = factors[i % nodes] * mass;
        if (mass < 0.0) return RF2_CALCULATED_INVALID;
        value.total_mass = value.total_mass + mass;
        value.ring_mass = value.ring_mass + ring_weight;
        for (size_t j = 0; j < 3; ++j) {
            sums[0][j] = sums[0][j] + mass * positions[3 * i + j];
            sums[1][j] = sums[1][j] + ring_weight * positions[3 * i + j];
        }
    }
    if (!isfinite(value.total_mass) || value.total_mass <= 0.0 ||
        !isfinite(value.ring_mass) || value.ring_mass <= 0.0) return RF2_CALCULATED_INVALID;
    double centers[2][3] = {{0}};
    double reciprocals[2] = {1.0 / value.total_mass, 1.0 / value.ring_mass};
    for (size_t i = 0; i < 2; ++i) {
        centers[i][0] = reciprocals[i] * sums[i][0];
        centers[i][1] = reciprocals[i] * sums[i][1];
        centers[i][2] = sums[i][2] * reciprocals[i];
    }
    for (size_t i = 0; i < count; ++i) {
        double weights[2] = {masses[i], factors[i % nodes] * masses[i]};
        double *const inertia[2] = {value.total_inertia, value.ring_inertia};
        for (size_t j = 0; j < 2; ++j) {
            double dy = positions[3 * i + 1] - centers[j][1];
            double dz = positions[3 * i + 2] - centers[j][2];
            dy = dy * dy;
            dz = dz * dz;
            double dx = positions[3 * i] - centers[j][0];
            dx = dx * dx;
            inertia[j][0] = (dy + dz) * weights[j] + inertia[j][0];
            inertia[j][2] = inertia[j][2] + (dx + dy) * weights[j];
            inertia[j][1] = inertia[j][1] + (dx + dz) * weights[j];
        }
    }
    if (!finite_array(value.total_inertia, 3) || !finite_array(value.ring_inertia, 3)) {
        return RF2_CALCULATED_NONFINITE;
    }
    *out = value;
    return RF2_CALCULATED_OK;
}

static int completed(const rf2_calculated_completion *value, unsigned block_size, double threshold)
{
    return value->steps > 0 && value->steps % block_size == 0 &&
           isfinite(value->residual) && value->residual >= 0.0 &&
           isfinite(threshold) && equal_double(value->threshold, threshold) && value->residual <= threshold;
}

static double patch_axis(const double *values, size_t count, double fraction)
{
    double location = (double)(count - 1) * fraction;
    size_t low = (size_t)location, high = low + 1 < count ? low + 1 : low;
    return (values[high] - values[low]) * (location - (double)low) + values[low];
}

static int check_patch(const rf2_calculated_patch *patch, unsigned index,
                       double *const axes[3], const size_t counts[3],
                       const double forces[2], size_t d_words, double step, double threshold)
{
    if (patch->index != index || !patch->d || patch->d_words != d_words ||
        !equal_double(patch->deflection_step, step) || !finite_array(patch->r, 16) ||
        !finite_array(patch->load_volume, 20)) return RF2_CALCULATED_INVALID;
    for (int k = 0; k < 10; ++k) {
        unsigned block = 100;
#ifdef RF2_QSA_SHORT_PATCH_ENCODER
        unsigned steps = patch->completion[k].steps;
        if (index && (steps == 20 || steps == 40)) block = steps;
#endif
        if (!completed(&patch->completion[k], block, threshold)) return RF2_CALCULATED_INCOMPLETE;
        if (patch->load_volume[2 * k] < 0.0 || patch->load_volume[2 * k + 1] <= 0.0) {
            return RF2_CALCULATED_INVALID;
        }
    }
    for (int a = 0; a < 3; ++a) {
        double fraction = 0.5;
        if (index >= 1 && index <= 6 && (int)((index - 1) / 2) == a) {
            fraction = index & 1u ? 0.25 : 0.75;
        }
        double value = patch_axis(axes[a], counts[a], fraction);
        if (a == 0) value = (value + 101325.0) - 101325.0;
        if (a == 2) value = sqrt(value) * sqrt(value);
        if (!equal_double(patch->r[2 + a], value)) return RF2_CALCULATED_INVALID;
    }
    double fx = 0.0, fz = 0.0;
    switch (index) {
    case 7: fx = -forces[0]; break;
    case 8: fx =  forces[0]; break;
    case 9: fz = -forces[1]; break;
    case 10: fz =  forces[1]; break;
    }
    /* Both zero signs describe zero applied load. Pack the original R words. */
    if (patch->r[7] != fx || patch->r[8] != fz) return RF2_CALCULATED_INVALID;
    double fit[4];
    if (rf2_qsa_fit_volume(patch->load_volume, fit, NULL) != RF2_QSA_REDUCTION_OK ||
        memcmp(fit, patch->r + 10, sizeof fit)) return RF2_CALCULATED_INVALID;
    for (size_t i = 0; i < d_words; ++i) if (!isfinite(patch->d[i])) return RF2_CALCULATED_NONFINITE;
    return RF2_CALCULATED_OK;
}

static int append_record(const rf2_calculated_point *point, const double axes[3], size_t nodes,
                         double mass, const double fit[49], int diagnostic_allowed, uint8_t *out)
{
    if (memcmp(point->condition, axes, 3 * sizeof(double)) || !point->profile ||
        point->profile_words != 4 * nodes || !finite_array(point->profile, point->profile_words) ||
        !finite_array(point->baseline, 9) || point->baseline[8] <= 0.0 ||
        !equal_double(point->baseline[3], point->test[0].center[0]) ||
        !equal_double(point->baseline[4], point->test[0].rotation[0])) return RF2_CALCULATED_INVALID;
    for (size_t k = 0; k < 5; ++k) {
        double threshold = (mass + 8.0) * (k < 3 ? 1e-5 : .001);
        if (!completed(&point->completion[k], k < 3 ? 1000 : 100, threshold)) {
            return RF2_CALCULATED_INCOMPLETE;
        }
    }
    struct rf2_qsa_structural_result structure;
    if (rf2_qsa_reduce_structure(mass, point->test, &structure) != RF2_QSA_REDUCTION_OK) {
        return RF2_CALCULATED_INVALID;
    }
    double volume[4];
    int status = rf2_qsa_blend_volume(fit, axes, point->baseline[8], volume);
    if (status != RF2_QSA_REDUCTION_OK) {
        if (status != RF2_QSA_REDUCTION_DIAGNOSTIC || !diagnostic_allowed) return RF2_CALCULATED_NONFINITE;
        for (size_t j = 1; j < 4; ++j) {
            if (bits64(volume[j]) != UINT64_C(0xfff8000000000000)) return RF2_CALCULATED_NONFINITE;
        }
    }
    for (size_t i = 0; i < 9; ++i) pack_double(out + 8 * i, point->baseline[i]);
    for (size_t i = 1; i < 4; ++i) pack_double(out + 8 * (8 + i), volume[i]);
    for (size_t i = 0; i < 12; ++i) pack_double(out + 8 * (12 + i), structure.packed_inverse[i]);
    for (size_t i = 0; i < 4 * nodes; ++i) pack_double(out + 8 * (24 + i), point->profile[i]);
    return status == RF2_QSA_REDUCTION_DIAGNOSTIC ? RF2_CALCULATED_DIAGNOSTIC : RF2_CALCULATED_OK;
}

int rf2_calculated_lookup(const char *text, size_t text_size,
                          const rf2_calculated_point *points, size_t point_count,
                          const rf2_calculated_patch *patches, size_t patch_count,
                          double total_mass, int allow_singleton_diagnostic,
                          rf2_tgm_payload *out)
{
    if (!points || !patches || !out || !isfinite(total_mass) || total_mass <= 0.0 ||
        (allow_singleton_diagnostic != 0 && allow_singleton_diagnostic != 1)) return RF2_CALCULATED_INVALID;
    if (patch_count != RF2_TGM_PATCH_CASES) return RF2_CALCULATED_INCOMPLETE;
    rf2_tgm_payload payload = {0};
    if (rf2_tgm_read_layout(text, text_size, &payload.layout) != RF2_TGM_OK) return RF2_CALCULATED_INVALID;
    const size_t *n = payload.layout.axis_counts;
    size_t nodes = payload.layout.node_count;
    size_t count = n[0] * n[1] * n[2]; /* Overflow bounded by codec layout. */
    if (point_count != count) return RF2_CALCULATED_INCOMPLETE;
    double step = patches[0].deflection_step;
    if (!isfinite(step) || step <= 0.0) return RF2_CALCULATED_INVALID;
    size_t d_words = nodes * 12 * 13, stride = (nodes + 6) * 32;
    int allow_diagnostic = allow_singleton_diagnostic && count == 1;
    double *axes[3] = {NULL, NULL, NULL};
    int result = RF2_CALCULATED_OK;
    for (size_t i = 0; i < 3; ++i) {
        axes[i] = malloc(n[i] * sizeof(double));
        if (!axes[i]) { result = RF2_CALCULATED_OOM; goto cleanup; }
    }
    double forces[2];
    if (rf2_tgm_read_patch_axes(text, text_size, &payload.layout, axes, forces) != RF2_TGM_OK) {
        result = RF2_CALCULATED_INVALID;
        goto cleanup;
    }
    if (axes[0][0] <= -101325.0 || axes[1][0] <= 0.0 || axes[2][0] < 0.0) {
        result = RF2_CALCULATED_INVALID;
        goto cleanup;
    }
    double fit[49];
    for (unsigned i = 0; i < RF2_TGM_PATCH_CASES; ++i) {
        result = check_patch(&patches[i], i, axes, n, forces, d_words, step, (total_mass + 8.0) * .001);
        if (result != RF2_CALCULATED_OK) goto cleanup;
        if (i < 7) {
            memcpy(fit + 7 * i, patches[i].r + 2, 3 * sizeof(double));
            memcpy(fit + 7 * i + 3, patches[i].r + 10, 4 * sizeof(double));
        }
    }
    payload.lookup_size = stride * count;
    payload.lookup = malloc(payload.lookup_size);
    if (!payload.lookup) { result = RF2_CALCULATED_OOM; goto cleanup; }
    size_t record = 0;
    for (size_t p = 0; p < n[0]; ++p) {
        for (size_t t = 0; t < n[1]; ++t) {
            for (size_t w = 0; w < n[2]; ++w) {
                double query[3] = {axes[0][p], axes[1][t], axes[2][w]};
                result = append_record(&points[record], query, nodes, total_mass, fit,
                                       allow_diagnostic, payload.lookup + stride * record);
                if (result != RF2_CALCULATED_OK && result != RF2_CALCULATED_DIAGNOSTIC) goto cleanup;
                ++record;
            }
        }
    }
    payload.deflection_step = step;
    for (size_t i = 0; i < RF2_TGM_PATCH_CASES; ++i) {
        rf2_tgm_patch_payload *out_patch = &payload.patches[i];
        out_patch->r_size = 128;
        out_patch->d_size = d_words * 4;
        out_patch->r = malloc(out_patch->r_size);
        out_patch->d = malloc(out_patch->d_size);
        if (!out_patch->r || !out_patch->d) { result = RF2_CALCULATED_OOM; goto cleanup; }
        for (size_t j = 0; j < 16; ++j) pack_double(out_patch->r + 8 * j, patches[i].r[j]);
        for (size_t j = 0; j < d_words; ++j) pack_float(out_patch->d + 4 * j, patches[i].d[j]);
    }
    *out = payload;
    payload = (rf2_tgm_payload){0};

cleanup:
    for (size_t i = 0; i < 3; ++i) free(axes[i]);
    rf2_tgm_payload_free(&payload);
    return result;
}
