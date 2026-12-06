#include "rf2_runtime_force_cache.h"

#include <string.h>

enum {
    POOL_ACTIVE_SLOT = 0x60,
    POOL_CACHE_INDEX = 0x62,
    POOL_PACKED_STATES = 0x67,
    POOL_PRIMITIVE = 0xe8,
    CACHE_PRIMITIVE = 0,
    CACHE_MATERIAL = 8,
    CACHE_GENERATION = 0x10,
    CACHE_RGBA = 0x18,
    MATERIAL_STRIDE = 0xf0
};

static uint16_t read_u16(const uint8_t *p)
{
    return (uint16_t)((uint16_t)p[0] | ((uint16_t)p[1] << 8));
}

static uint64_t read_u64(const uint8_t *p)
{
    uint64_t value = 0;
    for (unsigned i = 0; i < 8; ++i) value |= (uint64_t)p[i] << (8 * i);
    return value;
}

static void write_u16(uint8_t *p, uint16_t value)
{
    p[0] = (uint8_t)value;
    p[1] = (uint8_t)(value >> 8);
}

static void write_u64(uint8_t *p, uint64_t value)
{
    for (unsigned i = 0; i < 8; ++i) p[i] = (uint8_t)(value >> (8 * i));
}

static int cache_shape(const rf2_force_cache *cache)
{
    return cache && cache->allocation && cache->permutation && cache->capacity != 0 &&
           cache->capacity <= RF2_FORCE_CACHE_MAX_CAPACITY && cache->active_count <= cache->capacity;
}

static int cache_order(const rf2_force_cache *cache)
{
    if (!cache_shape(cache)) return 0;
    uint8_t seen[RF2_FORCE_CACHE_MAX_CAPACITY] = {0};
    for (size_t i = 0; i < cache->capacity; ++i) {
        uint16_t slot = cache->permutation[i];
        if (slot >= cache->capacity || seen[slot]) return 0;
        seen[slot] = 1;
    }
    return 1;
}

static int scene_shape(const rf2_force_cache_scene *scene)
{
    return scene && (scene->primitive_count == 0 || scene->primitives) &&
           scene->material_base >= UINT64_C(0x10000) &&
           scene->default_rgba >= UINT64_C(0x10000);
}

static uint8_t *cache_record(const rf2_force_cache *cache, uint16_t index)
{
    return cache->allocation + (size_t)index * RF2_FORCE_CACHE_RECORD_STRIDE;
}

static const rf2_force_cache_primitive *find_primitive(const rf2_force_cache_scene *scene,
                                                      uint64_t address)
{
    for (size_t i = 0; i < scene->primitive_count; ++i) {
        if (scene->primitives[i].address == address) return &scene->primitives[i];
    }
    return NULL;
}

int rf2_force_cache_begin(rf2_force_cache *cache)
{
    if (!cache_order(cache)) return RF2_FORCE_CACHE_INVALID;
    cache->generation = (uint8_t)(cache_record(cache, cache->permutation[0])[CACHE_GENERATION] + 1u);
    return RF2_FORCE_CACHE_OK;
}

static int admit(const rf2_force_cache_scene *scene, rf2_force_cache *cache,
                 const uint8_t record[RF2_FORCE_CACHE_POOL_STRIDE],
                 uint8_t positive_depth_count, rf2_force_cache_contact *result)
{
    uint16_t stored = read_u16(record + POOL_CACHE_INDEX);
    uint64_t address = read_u64(record + POOL_PRIMITIVE);
    const rf2_force_cache_primitive *primitive = find_primitive(scene, address);
    if (stored >= cache->capacity || !primitive || positive_depth_count > 3) {
        return RF2_FORCE_CACHE_INVALID;
    }
    rf2_force_cache_contact value = {stored, 0, 0};
    if (record[POOL_PACKED_STATES] == 0 && positive_depth_count == 0) {
        *result = value;
        return RF2_FORCE_CACHE_OK;
    }
    value.entered = 1;
    if (read_u64(cache_record(cache, stored) + CACHE_PRIMITIVE) != address) {
        size_t ordinal = 0;
        for (; ordinal < cache->active_count; ++ordinal) {
            uint16_t index = cache->permutation[ordinal];
            if (index >= cache->capacity) return RF2_FORCE_CACHE_INVALID;
            if (read_u64(cache_record(cache, index) + CACHE_PRIMITIVE) == address) {
                value.cache_index = index;
                break;
            }
        }
        if (ordinal == cache->active_count) {
            if (ordinal == cache->capacity) return RF2_FORCE_CACHE_GROWTH;
            if (primitive->flags & 0x10u) return RF2_FORCE_CACHE_CHANNELS;
            if (primitive->material_id >= 256u) return RF2_FORCE_CACHE_MATERIAL;
            uint64_t material_offset = (uint64_t)primitive->material_id * MATERIAL_STRIDE;
            if (scene->material_base > UINT64_MAX - material_offset) return RF2_FORCE_CACHE_MATERIAL;
            value.cache_index = cache->permutation[ordinal];
            if (value.cache_index >= cache->capacity) return RF2_FORCE_CACHE_INVALID;
            uint8_t *new_record = cache_record(cache, value.cache_index);
            write_u64(new_record + CACHE_PRIMITIVE, address);
            write_u64(new_record + CACHE_MATERIAL, scene->material_base + material_offset);
            for (size_t i = 0; i < 3; ++i) write_u64(new_record + CACHE_RGBA + 8 * i, scene->default_rgba);
            ++cache->active_count;
            value.new_entry = 1;
        }
    }
    cache_record(cache, value.cache_index)[CACHE_GENERATION] = cache->generation;
    *result = value;
    return RF2_FORCE_CACHE_OK;
}

int rf2_force_cache_admit(const rf2_force_cache_scene *scene, rf2_force_cache *cache,
                          uint8_t record[RF2_FORCE_CACHE_POOL_STRIDE],
                          uint8_t positive_depth_count, rf2_force_cache_contact *result)
{
    if (!scene_shape(scene) || !cache_shape(cache) || !record) return RF2_FORCE_CACHE_INVALID;
    rf2_force_cache_contact value;
    int status = admit(scene, cache, record, positive_depth_count, &value);
    if (status) return status;
    if (value.entered) write_u16(record + POOL_CACHE_INDEX, value.cache_index);
    if (result) *result = value;
    return RF2_FORCE_CACHE_OK;
}

int rf2_force_cache_admit_active(const rf2_force_cache_scene *scene, rf2_force_cache *cache,
                                uint8_t *pool, size_t pool_count, const uint16_t *active,
                                const uint8_t *positive_depth_counts, size_t active_count,
                                rf2_force_cache_contact *results)
{
    if (!scene_shape(scene) || !cache_shape(cache) || pool_count > RF2_FORCE_CACHE_MAX_ACTIVE ||
        active_count > pool_count || (active_count && (!pool || !active || !positive_depth_counts))) {
        return RF2_FORCE_CACHE_INVALID;
    }
    rf2_force_cache working = *cache;
    int status = rf2_force_cache_begin(&working);
    if (status || active_count == 0) {
        if (!status) cache->generation = working.generation;
        return status;
    }
    uint8_t records[RF2_FORCE_CACHE_MAX_CAPACITY * RF2_FORCE_CACHE_RECORD_STRIDE];
    rf2_force_cache_contact values[RF2_FORCE_CACHE_MAX_ACTIVE];
    uint8_t seen[RF2_FORCE_CACHE_MAX_ACTIVE] = {0};
    const size_t bytes = (size_t)cache->capacity * RF2_FORCE_CACHE_RECORD_STRIDE;
    memcpy(records, cache->allocation, bytes);
    working.allocation = records;
    for (size_t i = 0; i < active_count; ++i) {
        uint16_t index = active[i];
        if (index >= pool_count || seen[index]) return RF2_FORCE_CACHE_INVALID;
        seen[index] = 1;
        const uint8_t *record = pool + (size_t)index * RF2_FORCE_CACHE_POOL_STRIDE;
        if (read_u16(record + POOL_ACTIVE_SLOT) != i) return RF2_FORCE_CACHE_INVALID;
        status = admit(scene, &working, record, positive_depth_counts[i], &values[i]);
        if (status) return status;
    }
    memcpy(cache->allocation, records, bytes);
    cache->active_count = working.active_count;
    cache->generation = working.generation;
    for (size_t i = 0; i < active_count; ++i) {
        if (values[i].entered) {
            uint8_t *record = pool + (size_t)active[i] * RF2_FORCE_CACHE_POOL_STRIDE;
            write_u16(record + POOL_CACHE_INDEX, values[i].cache_index);
        }
    }
    if (results) memcpy(results, values, active_count * sizeof values[0]);
    return RF2_FORCE_CACHE_OK;
}

int rf2_force_cache_finalize(rf2_force_cache *cache)
{
    if (!cache_order(cache)) return RF2_FORCE_CACHE_INVALID;
    uint16_t ordinal = 0;
    while (ordinal < cache->active_count) {
        if (cache_record(cache, ordinal)[CACHE_GENERATION] == cache->generation) {
            ++ordinal;
        } else {
            uint16_t last = --cache->active_count;
            uint16_t saved = cache->permutation[ordinal];
            cache->permutation[ordinal] = cache->permutation[last];
            cache->permutation[last] = saved;
        }
    }
    return RF2_FORCE_CACHE_OK;
}
