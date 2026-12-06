#ifndef RF2_QSA_AXISYMMETRIC_H
#define RF2_QSA_AXISYMMETRIC_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    double rest_length;
    double tension_stiffness, compression_stiffness;
    double tension_fraction, compression_fraction, blend;
    double damping;
    int bypass_transition;
} rf2_axis_link;

typedef struct {
    int profile_count, layers, sections;
    /* One mass per allocated node and inner/outer XY pairs per profile. */
    const double *masses, *inner, *outer;
    const double *anchor_stiffness, *plane_stiffness;
    /* Eight directional slots per profile. Outside-profile slots are unused. */
    const rf2_axis_link *links;
    double radial_cutoff;
    double neighbor_sine, neighbor_cosine;
    /* Compact cells, ordered sector 0 then sector sections-1, and in each
       sector by layer and profile. Each cell has the same packed fields
       as rf2_bulk_batch. */
    const uint32_t *cell_indices;
    const double *cell_reference, *cell_scales, *cell_maps;
} rf2_axis_mesh;

typedef struct {
    double angular_speed, inner_pressure, outer_pressure, normal[3];
    double selected_force[3], selected_torque[3];
    double step_factor, time_scale;
    int auto_damping;
} rf2_axis_settings;

typedef struct {
    /* Mutable arrays are stored by section, layer, profile and then XYZ.
       previous_active requires 3*profile_count*layers entries. */
    double *positions, *velocities, *forces, *contact, *cell_records;
    double *previous_active;
    uint32_t counter;
    double ramp, damping, plane_offset;
    double effective_dt, measured_load;
} rf2_axis_state;

typedef struct {
    uint32_t counter, stagnant_samples;
    double previous_mean, previous_previous_mean, reference_mean;
} rf2_axis_history;

typedef struct {
    double active_sum, scaled_sum, maximum, mean, error, threshold, progress;
    int completion_checked, complete;
} rf2_axis_metric;

/* Fixed pressure, width=-1 and zero Patch X/Z feedback/load targets. This
   covers the axisymmetric structural Case0–2 arithmetic. Arrays must stay
   distinct and be valid for all declared nodes or compact cell records.
   Returns zero on success or a negative status. Errors may mutate state. */
int rf2_axisymmetric_step(const rf2_axis_mesh *mesh, const rf2_axis_settings *settings,
                          rf2_axis_state *state);

/* Same initial force pipeline with no rotation refresh, relaxation or step
   counter advance. For cases requiring force-only observer calls. */
int rf2_axisymmetric_refresh_forces(const rf2_axis_mesh *mesh, const rf2_axis_settings *settings,
                                    rf2_axis_state *state);

/* Advance up to the upcoming 1000-step native Case0–2 completion boundary.
   rounded_stagnation is the caller's established CVTSD2SI result for
   max(0, 1-step_factor)*1000. Maintain history across tests independently of
   the local step counter; inspect completion_checked before accepting a test.
   Call force-only getters/display at their separately defined boundaries. */
int rf2_axisymmetric_advance(const rf2_axis_mesh *mesh, const rf2_axis_settings *settings,
                             rf2_axis_state *state, rf2_axis_history *history,
                             unsigned steps, uint32_t rounded_stagnation, double total_mass,
                             rf2_axis_metric *metric);

/* Apply the separately scheduled display update. Sine and cosine each have
   one value per sector in display order. Forces and rotations are untouched. */
int rf2_axisymmetric_expand_display(const rf2_axis_mesh *mesh, rf2_axis_state *state,
                                    const double *sine, const double *cosine);

#ifdef __cplusplus
}
#endif
#endif
