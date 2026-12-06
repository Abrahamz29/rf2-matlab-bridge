#ifndef RF2_RUNTIME_COLLISION_POOL_H
#define RF2_RUNTIME_COLLISION_POOL_H

#include "rf2_runtime_segments.h"

#ifdef __cplusplus
extern "C" {
#endif

#define RF2_CONTACT_POOL_RECORD_SIZE 0x108

/* The little-endian R1 pool and active slot array are caller-owned copies.
 * The slot array must have capacity for all records. On error the caller
 * discards both mutable buffers. Candidate order is preserved across calls. */
RF2_RT_API int rf2_rt_collision_prune(uint8_t *pool, size_t records,
    uint16_t *active, size_t *active_count);
RF2_RT_API int rf2_rt_collision_admit(uint8_t *pool, size_t records,
    uint16_t *active, size_t *active_count, const rf2_segment_candidate *candidates,
    size_t count, uint64_t primitive_pointer);

#ifdef __cplusplus
}
#endif
#endif
