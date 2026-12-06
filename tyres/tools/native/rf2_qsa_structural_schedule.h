#ifndef RF2_QSA_STRUCTURAL_SCHEDULE_H
#define RF2_QSA_STRUCTURAL_SCHEDULE_H

#include "rf2_qsa_axisymmetric.h"
#include "rf2_qsa_patch_workspace.h"

#ifdef __cplusplus
extern "C" {
#endif

enum rf2_qsa_schedule_stop {
    RF2_QSA_SCHEDULE_STEP_LIMIT = 0,
    RF2_QSA_SCHEDULE_DEADLINE = 1,
    RF2_QSA_SCHEDULE_CONVERGED = 2
};

typedef struct {
    uint32_t steps, boundaries, display_counter, display_expansions;
    int stop, terminal_display_pending;
    rf2_axis_metric metric;
} rf2_qsa_axis_schedule;

typedef struct {
    uint32_t steps, boundaries, getter_calls, refreshes;
    int stop, last_metric_valid, boundary_complete;
    double boundary_metric[5];
} rf2_qsa_workspace_schedule;

/* Preserve the absolute 1000-step completion/display boundaries. A terminal
   display due after convergence is deferred so the caller can first observe
   the original integration buffer, then call expand_display once.
   Nonterminal display boundaries are followed by two force-only getters.
   max_steps is an additional budget within the 60k per-test ceiling.
   max_seconds = 0 disables the deadline; it is checked between blocks.
   Return 0 on success; negative status may leave mutated solver state. */
RF2_PATCH_API int rf2_qsa_schedule_axis(
    const rf2_axis_mesh *, const rf2_axis_settings *, rf2_axis_state *,
    rf2_axis_history *, const double *display_sine, const double *display_cosine,
    uint32_t display_counter, uint32_t max_steps, uint32_t rounded_stagnation,
    double total_mass, double max_seconds, rf2_qsa_axis_schedule *out);

/* Full-3D structural cases share the resident workspace with Patch tests.
   This controller keeps its configured getter policy and 100-step boundary.
   The last boundary metric is retained even when the last chunk ends early.
   Steps in the output are cumulative for the current test. */
RF2_PATCH_API int rf2_qsa_schedule_workspace(rf2_patch_workspace *, uint32_t max_steps,
                                            double max_seconds, rf2_qsa_workspace_schedule *out);

#ifdef __cplusplus
}
#endif
#endif
