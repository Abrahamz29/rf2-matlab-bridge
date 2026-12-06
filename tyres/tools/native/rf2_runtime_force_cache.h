#ifndef RF2_RUNTIME_FORCE_CACHE_H
#define RF2_RUNTIME_FORCE_CACHE_H

#include "rf2_runtime_core.h"

#ifdef __cplusplus
extern "C" {
#endif

#define RF2_FORCE_CACHE_POOL_STRIDE 0x108u
#define RF2_FORCE_CACHE_RECORD_STRIDE 0x60u
#define RF2_FORCE_CACHE_MAX_CAPACITY 512u
#define RF2_FORCE_CACHE_MAX_ACTIVE 504u

enum rf2_force_cache_status {
    RF2_FORCE_CACHE_OK = 0,
    RF2_FORCE_CACHE_INVALID = -1,
    RF2_FORCE_CACHE_GROWTH = -2,
    RF2_FORCE_CACHE_CHANNELS = -3,
    RF2_FORCE_CACHE_MATERIAL = -4
};

typedef struct {
    uint64_t address;
    uint32_t flags, material_id;
} rf2_force_cache_primitive;

typedef struct {
    const rf2_force_cache_primitive *primitives;
    size_t primitive_count;
    uint64_t material_base, default_rgba;
} rf2_force_cache_scene;

typedef struct {
    uint8_t *allocation;
    uint16_t *permutation;
    uint16_t capacity, active_count;
    uint8_t generation;
} rf2_force_cache;

typedef struct {
    uint16_t cache_index;
    uint8_t entered, new_entry;
} rf2_force_cache_contact;

/* Buffer lengths: allocation capacity*0x60, permutation capacity entries.
   Addresses only identify source entities. They are never dereferenced. */
RF2_RT_API int rf2_force_cache_begin(rf2_force_cache *cache);

/* Requires begin for the current phase. Only the raw contact +0x62 index
   and admitted cache bytes can change. Positive depth count is supplied
   by the caller's prepared geometry. Result may be NULL. */
RF2_RT_API int rf2_force_cache_admit(const rf2_force_cache_scene *scene,
     rf2_force_cache *cache, uint8_t record[RF2_FORCE_CACHE_POOL_STRIDE],
     uint8_t positive_depth_count, rf2_force_cache_contact *result);

/* Start one phase and admit the complete original active list in order.
   Pool has pool_count consecutive 0x108-byte records. The depth counts and
   optional output results are parallel to active (pool indices). On
   failure, the input buffers, cache metadata and output remain untouched. */
RF2_RT_API int rf2_force_cache_admit_active(const rf2_force_cache_scene *scene,
     rf2_force_cache *cache, uint8_t *pool, size_t pool_count, const uint16_t *active,
     const uint8_t *positive_depth_counts, size_t active_count,
     rf2_force_cache_contact *results);

/* Sweep after force replay, swapping permutation slots only. As measured
   in the native loop, generation testing uses the physical record ordinal,
   even when that ordinal's permutation slot names a different record. */
RF2_RT_API int rf2_force_cache_finalize(rf2_force_cache *cache);

#ifdef __cplusplus
}
#endif
#endif
