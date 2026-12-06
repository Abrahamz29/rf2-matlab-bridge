/* Optional fixed-control static residual sidecar. All functions acting on
   this private workspace must come from this same DLL. Its original C
   constructor validates/copies the records and prepares the material arrays.
   The caller uses a fresh handle exclusively for static probes, then destroys
   it. Only a separate, ordinary workspace can certify a proposed state. */
#include "rf2_qsa_patch_workspace.c"

RF2_PATCH_API int rf2_patch_static_force(rf2_patch_workspace *w, int node_count,
                                        const double *positions, const double loads[10])
{
    if (!w || w->error || w->current.steps != 0 || node_count != w->count ||
        !positions || !loads) return -301;
    const size_t size = (size_t)node_count * 3;
    if (patch_owned(w, positions, size * sizeof(double)) ||
        patch_owned(w, loads, 10 * sizeof(double)) ||
        !patch_finite(positions, size) || !patch_finite(loads, 10)) return -301;
    const rf2_patch_config *c = &w->config;
    /* Tangential continuation changes only these two prescribed force
       components. All pressure/mesh/material settings belong to the handle. */
    for (int i = 0; i < 10; ++i)
        if (i != 2 && i != 3 && loads[i] != c->loads[i]) return -301;
    double reciprocals[8];
    memset(w->next_v, 0, size * sizeof(double));
    w->error = rf2_qsa_fast_force_impl(c->N, c->L, c->S, positions, w->next_v,
        c->m, c->g, c->cutoff, c->edge, c->fraction, loads, c->cell_count,
        c->indices, c->reference, c->scales, w->records, c->maps, c->ends,
        c->links, c->anchor_targets, c->anchor_k, c->plane_k, c->normal,
        c->plane_offset, c->inner_pressure, c->outer_pressure, 1, w->old,
        w->contact, reciprocals, w->prepared, w->workers);
    return w->error;
}
