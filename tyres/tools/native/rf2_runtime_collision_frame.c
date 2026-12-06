#include "rf2_runtime_collision_frame.h"

#include <math.h>
#include <stdlib.h>
#include <string.h>

enum {
    ACTIVE_COUNT_OFFSET = 0xd68,
    QUERY_VECTOR_OFFSET = 0xda0,
    CANDIDATE_VECTOR_OFFSET = 0xdb8,
    CANDIDATE_STRIDE = 0x40
};

struct rf2_collision_frame {
    double angles[144], depth;
    uint16_t source_to_slot[RF2_RUNTIME_SEGMENTS], pool_ids[RF2_RUNTIME_SEGMENTS];
    size_t node_count;
    rf2_segment_bvh_branch branches[RF2_RUNTIME_BVH_NODES];
    rf2_segment_triangle triangles[2];
    uint64_t primitive_addresses[2], candidate_begin, initial_candidate_capacity, query_vector[3];
    double endpoints[RF2_RUNTIME_SEGMENTS * 6];
    rf2_segment_bvh_node bounds[RF2_RUNTIME_BVH_NODES];
    rf2_segment_candidate candidates[RF2_RUNTIME_SEGMENTS];
    uint8_t pool[RF2_COLLISION_FRAME_POOL_SIZE];
    uint16_t active[RF2_RUNTIME_SEGMENTS];
};

static uint64_t read_u64(const uint8_t *p)
{
    uint64_t value = 0;
    for (unsigned i = 0; i < 8; ++i) value |= (uint64_t)p[i] << (8 * i);
    return value;
}

static void write_u64(uint8_t *p, uint64_t value)
{
    for (unsigned i = 0; i < 8; ++i) p[i] = (uint8_t)(value >> (8 * i));
}

static void write_u32(uint8_t *p, uint32_t value)
{
    for (unsigned i = 0; i < 4; ++i) p[i] = (uint8_t)(value >> (8 * i));
}

int rf2_rt_collision_frame_create(const rf2_collision_frame_config *config,
                                 rf2_collision_frame **out)
{
    if (!out) return RF2_COLLISION_FRAME_INVALID;
    *out = NULL;
    if (!config || !config->pool_ids || !config->topology || !config->triangle_vertices ||
        !isfinite(config->bristle_depth) || config->node_count < 1 ||
        config->node_count > RF2_RUNTIME_BVH_NODES ||
        config->candidate_capacity < config->candidate_begin ||
        config->candidate_begin > UINT64_MAX - RF2_RUNTIME_SEGMENTS * CANDIDATE_STRIDE ||
        rf2_rt_segment_validate(config->angles, config->source_to_slot)) {
        return RF2_COLLISION_FRAME_INVALID;
    }
    for (size_t i = 0; i < RF2_RUNTIME_SEGMENTS; ++i) {
        if (config->pool_ids[i] >= RF2_RUNTIME_SEGMENTS) return RF2_COLLISION_FRAME_INVALID;
    }
    rf2_collision_frame *frame = malloc(sizeof *frame);
    if (!frame) return RF2_COLLISION_FRAME_MEMORY;
    if (rf2_rt_segment_bvh_prepare(config->topology, config->node_count, RF2_RUNTIME_SEGMENTS,
                                  frame->branches) ||
        rf2_rt_segment_triangle_prepare(config->triangle_vertices, &frame->triangles[0]) ||
        rf2_rt_segment_triangle_prepare(config->triangle_vertices + 9, &frame->triangles[1])) {
        free(frame);
        return RF2_COLLISION_FRAME_INVALID;
    }
    frame->node_count = config->node_count;
    frame->depth = config->bristle_depth;
    frame->candidate_begin = config->candidate_begin;
    frame->initial_candidate_capacity = config->candidate_capacity;
    memcpy(frame->angles, config->angles, sizeof frame->angles);
    memcpy(frame->source_to_slot, config->source_to_slot, sizeof frame->source_to_slot);
    memcpy(frame->pool_ids, config->pool_ids, sizeof frame->pool_ids);
    memcpy(frame->primitive_addresses, config->triangle_primitives, sizeof frame->primitive_addresses);
    memcpy(frame->query_vector, config->query_vector, sizeof frame->query_vector);
    *out = frame;
    return RF2_COLLISION_FRAME_OK;
}

void rf2_rt_collision_frame_destroy(rf2_collision_frame *frame)
{
    free(frame);
}

int rf2_rt_collision_frame_advance(
    rf2_collision_frame *frame, const float profile[28], const double position[3],
    const double orientation[9], double rotation_squared,
    uint8_t *header, size_t header_size, uint8_t *pool, size_t pool_size,
    uint16_t active[RF2_RUNTIME_SEGMENTS], size_t *active_count,
    rf2_collision_frame_result *result)
{
    if (!frame || !header || header_size != RF2_COLLISION_FRAME_HEADER_SIZE ||
        !pool || pool_size != RF2_COLLISION_FRAME_POOL_SIZE || !active || !active_count ||
        *active_count > RF2_RUNTIME_SEGMENTS || !isfinite(rotation_squared) || rotation_squared < 0.0) {
        return RF2_COLLISION_FRAME_INVALID;
    }
    const double extension = sqrt(rotation_squared);
    if (rf2_rt_segments(profile, position, orientation, frame->angles, frame->source_to_slot,
                        frame->depth, extension, frame->endpoints)) return RF2_COLLISION_FRAME_SEGMENTS;
    if (rf2_rt_segment_bvh_refit(frame->branches, frame->node_count, frame->endpoints,
                                 RF2_RUNTIME_SEGMENTS, frame->bounds)) return RF2_COLLISION_FRAME_REFIT;

    size_t next_count = *active_count;
    memcpy(frame->pool, pool, sizeof frame->pool);
    memcpy(frame->active, active, next_count * sizeof frame->active[0]);
    if (rf2_rt_collision_prune(frame->pool, RF2_RUNTIME_SEGMENTS, frame->active, &next_count)) {
        return RF2_COLLISION_FRAME_PRUNE;
    }
    rf2_collision_frame_result frame_result = {{0, 0}, RF2_RUNTIME_SEGMENTS};
    for (size_t i = 0; i < 2; ++i) {
        size_t count = 0;
        if (rf2_rt_segment_candidates(&frame->triangles[i], frame->branches, frame->bounds,
                                      frame->node_count, frame->endpoints, frame->pool_ids,
                                      RF2_RUNTIME_SEGMENTS, frame->candidates, RF2_RUNTIME_SEGMENTS, &count)) {
            return RF2_COLLISION_FRAME_CANDIDATES;
        }
        if (rf2_rt_collision_admit(frame->pool, RF2_RUNTIME_SEGMENTS, frame->active,
                                   &next_count, frame->candidates, count, frame->primitive_addresses[i])) {
            return RF2_COLLISION_FRAME_ADMIT;
        }
        frame_result.candidate_counts[i] = count;
    }
    uint64_t begin = frame->candidate_begin;
    uint64_t used = frame_result.candidate_counts[1];
    uint64_t end = begin + used * CANDIDATE_STRIDE;
    uint64_t capacity = read_u64(header + CANDIDATE_VECTOR_OFFSET + 16);
    if (capacity < frame->initial_candidate_capacity) capacity = frame->initial_candidate_capacity;
    if (end > capacity) {
        uint64_t grown = 2 * ((capacity - begin) / CANDIDATE_STRIDE);
        if (grown < used) grown = used;
        if (grown > (UINT64_MAX - begin) / CANDIDATE_STRIDE) return RF2_COLLISION_FRAME_VECTOR;
        capacity = begin + grown * CANDIDATE_STRIDE;
    }

    memcpy(pool, frame->pool, sizeof frame->pool);
    memcpy(active, frame->active, next_count * sizeof frame->active[0]);
    *active_count = next_count;
    write_u32(header + ACTIVE_COUNT_OFFSET, (uint32_t)next_count);
    write_u64(header + CANDIDATE_VECTOR_OFFSET, begin);
    write_u64(header + CANDIDATE_VECTOR_OFFSET + 8, end);
    write_u64(header + CANDIDATE_VECTOR_OFFSET + 16, capacity);
    for (size_t i = 0; i < 3; ++i) write_u64(header + QUERY_VECTOR_OFFSET + i * 8, frame->query_vector[i]);
    if (result) *result = frame_result;
    return RF2_COLLISION_FRAME_OK;
}
