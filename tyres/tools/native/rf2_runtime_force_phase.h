#ifndef RF2_RUNTIME_FORCE_PHASE_H
#define RF2_RUNTIME_FORCE_PHASE_H

#include "rf2_runtime_force_cache.h"
#include "rf2_runtime_force_pool.h"
#include "rf2_runtime_force_tail.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    uint64_t address;
    float fields[6]; /* 10,14,18,1c,20,28 */
    int surface_index;
} rf2_force_terrain_material;

typedef struct {
    rf2_fc_shared shared;
    rf2_fc_material material[7]; /* patch_table pointers are assigned by create */
    float patch_tables[7][1716];
    double original_thickness[7], geometry_pairs[72][3][2];
    double dt, runtime1260;
    rf2_force_cache_primitive primitives[2];
    uint64_t material_base, default_rgba;
    rf2_force_terrain_material terrain[2];
    uint8_t vertex_rgba[4];
} rf2_force_phase_config;

typedef struct {
    const uint8_t *header, *pool, *cache_allocation;
    const uint16_t *active, *cache_permutation;
    size_t header_size, pool_size, cache_allocation_size, active_count, cache_capacity;
    int incoming_j1_scratch;
} rf2_force_phase_input;

typedef struct {
    size_t active_count, original_count, visited_count, logged_count;
    uint16_t cache_capacity, cache_active_count;
    uint8_t cache_generation;
    int outgoing_j1_scratch;
    double force[3], torque_before_tail[3];
    rf2_force_tail_result tail;
    uint16_t active[RF2_FORCE_POOL_COUNT], original[RF2_FORCE_POOL_COUNT];
    uint16_t visited[RF2_FORCE_POOL_COUNT], logged[RF2_FORCE_POOL_COUNT];
    uint8_t positive_depths[RF2_FORCE_POOL_COUNT];
    rf2_force_cache_contact cache_decisions[RF2_FORCE_POOL_COUNT];
    uint16_t cache_permutation[RF2_FORCE_CACHE_MAX_CAPACITY];
    uint8_t cache_allocation[RF2_FORCE_CACHE_MAX_CAPACITY * RF2_FORCE_CACHE_RECORD_STRIDE];
    uint8_t pool[RF2_FORCE_POOL_COUNT * RF2_FORCE_POOL_RECORD];
} rf2_force_phase_result;

enum rf2_force_phase_stage {
    RF2_FORCE_VALIDATE = 1, RF2_FORCE_GEOMETRY, RF2_FORCE_CACHE,
    RF2_FORCE_READ_CONTACT, RF2_FORCE_TERRAIN, RF2_FORCE_CONTACT,
    RF2_FORCE_ACCUMULATE, RF2_FORCE_WRITE_CONTACT, RF2_FORCE_REMOVE, RF2_FORCE_TAIL
};

typedef struct {
    int stage, detail, pool_index;
} rf2_force_phase_error;

typedef struct rf2_force_phase_workspace rf2_force_phase_workspace;

/* Copy source-derived static data once. The caller may release config after create. */
RF2_RT_API int rf2_rt_force_phase_create(const rf2_force_phase_config *, rf2_force_phase_workspace **out);
RF2_RT_API void rf2_rt_force_phase_destroy(rf2_force_phase_workspace *);

/* One contact-force call for the complete active list. The result remains valid
   until the next successful step or destroy; failure preserves the last result.
   A caller may use previously returned buffers as inputs to a later step. */
RF2_RT_API int rf2_rt_force_phase_step(rf2_force_phase_workspace *, const rf2_force_phase_input *,
    const rf2_force_phase_result **out, rf2_force_phase_error *error);

#ifdef __cplusplus
}
#endif
#endif
