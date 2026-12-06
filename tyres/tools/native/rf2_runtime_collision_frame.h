#ifndef RF2_RUNTIME_COLLISION_FRAME_H
#define RF2_RUNTIME_COLLISION_FRAME_H

#include "rf2_runtime_collision_pool.h"

#ifdef __cplusplus
extern "C" {
#endif

#define RF2_COLLISION_FRAME_HEADER_SIZE 0x1408u
#define RF2_COLLISION_FRAME_POOL_SIZE (RF2_RUNTIME_SEGMENTS * RF2_CONTACT_POOL_RECORD_SIZE)

typedef struct rf2_collision_frame rf2_collision_frame;

typedef struct {
    const double *angles;
    const uint16_t *source_to_slot, *pool_ids;
    const rf2_segment_bvh_node *topology;
    size_t node_count;
    const double *triangle_vertices;
    double bristle_depth;
    uint64_t triangle_primitives[2], candidate_begin, candidate_capacity, query_vector[3];
} rf2_collision_frame_config;

typedef struct {
    size_t candidate_counts[2], segment_count;
} rf2_collision_frame_result;

enum rf2_collision_frame_status {
    RF2_COLLISION_FRAME_OK = 0,
    RF2_COLLISION_FRAME_INVALID = -1,
    RF2_COLLISION_FRAME_MEMORY = -2,
    RF2_COLLISION_FRAME_SEGMENTS = -3,
    RF2_COLLISION_FRAME_REFIT = -4,
    RF2_COLLISION_FRAME_PRUNE = -5,
    RF2_COLLISION_FRAME_CANDIDATES = -6,
    RF2_COLLISION_FRAME_ADMIT = -7,
    RF2_COLLISION_FRAME_VECTOR = -8
};

/* Copy 144 angle doubles, two 504-lane maps, the declared topology, and
 * two nine-double XYZ triangles. Pointer-valued metadata are opaque words.
 * The workspace owns all copies and scratch arrays. */
RF2_RT_API int rf2_rt_collision_frame_create(const rf2_collision_frame_config *config,
                                            rf2_collision_frame **out);
RF2_RT_API void rf2_rt_collision_frame_destroy(rf2_collision_frame *frame);

/* Prune, then query and admit the two triangles in setup order. Active has
 * capacity for all 504 contact IDs. On error all caller buffers and counts
 * remain unchanged. Single-threaded use of a workspace. Result may be NULL. */
RF2_RT_API int rf2_rt_collision_frame_advance(
    rf2_collision_frame *frame, const float profile[28], const double position[3],
    const double orientation[9], double rotation_squared,
    uint8_t *header, size_t header_size, uint8_t *pool, size_t pool_size,
    uint16_t active[RF2_RUNTIME_SEGMENTS], size_t *active_count,
    rf2_collision_frame_result *result);

#ifdef __cplusplus
}
#endif
#endif
