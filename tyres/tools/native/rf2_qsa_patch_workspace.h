/* Persistent fixed-control QSA Patch workspace. No MATLAB dependency.
   This is the same admitted fixed-pressure/current-coordinate Patch model as
   the legacy block, not a general QSA initialization or structural solver. */
#ifndef RF2_QSA_PATCH_WORKSPACE_H
#define RF2_QSA_PATCH_WORKSPACE_H
#include <stdint.h>
#ifdef _WIN32
#define RF2_PATCH_API __declspec(dllexport)
#else
#define RF2_PATCH_API
#endif
#ifdef __cplusplus
extern "C" {
#endif

typedef struct rf2_patch_workspace rf2_patch_workspace;
#define RF2_PATCH_MAX_WORKER_LANES 64u

/* All pointer arrays are borrowed, read-only and must remain alive and
   unchanged until a successful reset or destroy. Sizes: m=N*L*S, g/anchor_k/plane_k=N,
   indices=8*cells, reference=24*cells, scales=cells, maps=120*cells,
   ends=8, links=32*N, anchor_targets=3*N*L*S. Native color/insertion
   ordering and fixed-control feedback/width preparation remain caller duties.
   Different workspaces may share these immutable arrays, never mutable state. */
typedef struct {
 int N,L,S;
 const double *m,*g;
 double cutoff;
 uint32_t edge;
 double fraction,loads[10];
 uint32_t cell_count;
 const uint32_t *indices;
 const double *reference,*scales,*maps;
 const uint32_t *ends;
 const double *links,*anchor_targets,*anchor_k,*plane_k;
 double normal[3],plane_offset,inner_pressure,outer_pressure;
 double step_factor,time_scale,threshold;
 int stagnant_limit,getters_per_block;
} rf2_patch_config;

typedef struct {
 int steps;
 uint32_t step_counter,history_counter,stagnant_samples;
 double previous_mean,previous_previous_mean,reference_mean,ramp,damping;
} rf2_patch_initial;

/* Views borrow resident buffers. Valid until the next advance/reset/destroy;
   callers must copy only if retaining an output/checkpoint. metric/status
   match legacy outputs for the most recent advance, including zero metric
   when that call did not cross a 100-step boundary. */
typedef struct {
 int count;
 uint32_t cell_count;
 const double *positions,*velocities,*forces,*contact,*records;
 double control[2],history[5],metric[5];
 int status[6];
 int error;
} rf2_patch_view;

/* create copies initial dynamics/contact and 230*cells rotation/material
   records once. Returns 0 or -301 invalid input / -302 allocation failure.
   Output is NULL on failure. Buffers supplied here can then be released. */
RF2_PATCH_API int rf2_patch_create(const rf2_patch_config*,
 const rf2_patch_initial*,const double *p,const double *v,const double *f,
 const double *contact,const double *records,rf2_patch_workspace **out);
/* The maximum worker count supported by this binary. */
RF2_PATCH_API unsigned rf2_patch_max_worker_count(void);
/* Select execution lanes including the caller (default 1, serial).
   The caller must own an idle workspace. Windows supports worker lanes.
   A nonserial configuration requires disjoint vertex writes within each color.
   -308 invalid/unsupported lanes or topology, -302 worker initialization
   failure. A failed request retains the existing workspace and worker team. */
RF2_PATCH_API int rf2_patch_set_worker_count(rf2_patch_workspace*,unsigned lanes);
/* Reinitialize a test while retaining all originally allocated capacities.
   New node/cell counts must fit the original allocation. New immutable
   config buffers replace the old borrowed buffers only on success. All input
   buffers must be disjoint from the workspace's owned memory (including views).
   Reset restores the canonical buffer layout, recomputes prepared bulk data,
   and clears error/completion/metrics/status, also after a poisoned test.
   Existing healthy workers remain resident. -301 invalid input, -305
   capacity/alias incompatibility, -307 worker synchronization failure,
   -308 overlapping parallel topology. A failed reset retains the previous
   state. Reconfigure the worker count before retrying after -307. */
RF2_PATCH_API int rf2_patch_reset(rf2_patch_workspace*,const rf2_patch_config*,
 const rf2_patch_initial*,const double *p,const double *v,const double *f,
 const double *contact,const double *records);
/* advance accepts 1..100 steps; solver boundaries remain absolute steps%100.
   No heap allocation or bulk copy occurs here. A kernel error poisons the
   workspace: only view/reset/worker configuration/destroy remain available.
   Failed parallel cells may leave partial writes inside the failed color.
   -303 invalid request, -304 already converged, otherwise kernel error. */
RF2_PATCH_API int rf2_patch_advance(rf2_patch_workspace*,int max_steps);
RF2_PATCH_API int rf2_patch_get_view(const rf2_patch_workspace*,rf2_patch_view*);
RF2_PATCH_API void rf2_patch_destroy(rf2_patch_workspace*);

#ifdef __cplusplus
}
#endif
#endif
