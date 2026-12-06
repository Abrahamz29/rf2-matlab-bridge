#include "rf2_runtime_collision_pool.h"
#include <math.h>
#include <string.h>

#define CONTACT_INDEX 0x60
#define CONTACT_DEPTH 0xc0
#define CONTACT_NORMAL 0xc8
#define CONTACT_PLANE 0xe0
#define CONTACT_PRIMITIVE 0xe8

static int valid(const uint8_t *pool, size_t records,
    const uint16_t *active, const size_t *active_count)
{
    return pool && active && active_count && records >= 1 &&
        records <= RF2_RUNTIME_SEGMENTS && *active_count <= records;
}

static void set_index(uint8_t *pool, size_t slot, int16_t index)
{
    memcpy(pool + slot * RF2_CONTACT_POOL_RECORD_SIZE + CONTACT_INDEX, &index, sizeof(index));
}

static double unvisited_depth(void)
{
    const uint64_t bits = UINT64_C(0xc7efffffe0000000);
    double value;
    memcpy(&value, &bits, sizeof(value));
    return value;
}

int rf2_rt_collision_prune(uint8_t *pool, size_t records,
    uint16_t *active, size_t *active_count)
{
    if (!valid(pool, records, active, active_count)) return -1;
    uint8_t seen[RF2_RUNTIME_SEGMENTS] = {0};
    for (size_t i = 0; i < *active_count; ++i) {
        const uint16_t slot = active[i];
        if (slot >= records || seen[slot]) return -1;
        seen[slot] = 1;
        set_index(pool, slot, (int16_t)i);
    }
    const double reset = unvisited_depth();
    size_t i = 0, count = *active_count;
    while (i < count) {
        const uint16_t slot = active[i];
        uint8_t *depth_slot = pool + slot * RF2_CONTACT_POOL_RECORD_SIZE + CONTACT_DEPTH;
        double depth;
        memcpy(&depth, depth_slot, sizeof(depth));
        if (!isfinite(depth)) return -2;
        if (depth <= 0.0) {
            --count;
            if (i < count) {
                active[i] = active[count];
                set_index(pool, active[i], (int16_t)i);
            }
            set_index(pool, slot, -1);
        } else {
            memcpy(depth_slot, &reset, sizeof(reset));
            ++i;
        }
    }
    *active_count = count;
    return 0;
}

int rf2_rt_collision_admit(uint8_t *pool, size_t records,
    uint16_t *active, size_t *active_count, const rf2_segment_candidate *candidates,
    size_t count, uint64_t primitive_pointer)
{
    if (!valid(pool, records, active, active_count) || !candidates || count > records) return -1;
    const double reset = unvisited_depth();
    size_t entries = *active_count;
    for (size_t i = 0; i < count; ++i) {
        const rf2_segment_candidate *candidate = candidates + i;
        const uint16_t slot = candidate->pool_index;
        if (slot >= records || !isfinite(candidate->depth)) return -1;
        for (int k = 0; k < 3; ++k) {
            if (!isfinite(candidate->point[k]) || !isfinite(candidate->normal[k])) return -1;
        }
        uint8_t *row = pool + slot * RF2_CONTACT_POOL_RECORD_SIZE;
        int16_t index;
        memcpy(&index, row + CONTACT_INDEX, sizeof(index));
        double old;
        if (index == -1) {
            if (entries == records) return -1;
            set_index(pool, slot, (int16_t)entries);
            active[entries++] = slot;
            old = reset;
            memcpy(row + CONTACT_DEPTH, &old, sizeof(old));
        } else {
            if (index < 0 || (size_t)index >= entries || active[index] != slot) return -1;
            memcpy(&old, row + CONTACT_DEPTH, sizeof(old));
            if (!isfinite(old)) return -2;
        }
        if (old < candidate->depth) {
            const double *point = candidate->point, *normal = candidate->normal;
            const double plane = (point[1] * normal[1] + point[0] * normal[0]) + point[2] * normal[2];
            if (!isfinite(plane)) return -2;
            memcpy(row + CONTACT_DEPTH, &candidate->depth, sizeof(candidate->depth));
            memcpy(row + CONTACT_NORMAL, normal, sizeof(candidate->normal));
            memcpy(row + CONTACT_PLANE, &plane, sizeof(plane));
            memcpy(row + CONTACT_PRIMITIVE, &primitive_pointer, sizeof(primitive_pointer));
        }
    }
    *active_count = entries;
    return 0;
}
