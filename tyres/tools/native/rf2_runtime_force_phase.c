#include "rf2_runtime_force_phase.h"

#include <math.h>
#include <stdlib.h>
#include <string.h>

struct rf2_force_phase_workspace {
    rf2_force_phase_config config;
    rf2_contact_geometry_result geometry[RF2_FORCE_POOL_COUNT];
    rf2_force_phase_result results[2];
    unsigned published;
};

static void read_field(const uint8_t *raw, size_t offset, void *target, size_t size) {
    memcpy(target, raw + offset, size);
}

static double load_double(const uint8_t *raw, size_t offset) {
    double value;
    read_field(raw, offset, &value, sizeof value);
    return value;
}

static int fail(rf2_force_phase_error *error, int stage, int detail, int pool_index) {
    if (error) *error = (rf2_force_phase_error){stage, detail, pool_index};
    return -stage;
}

int rf2_rt_force_phase_create(const rf2_force_phase_config *config, rf2_force_phase_workspace **out) {
    if (!config || !out || !isfinite(config->dt) || config->dt <= 0. || !isfinite(config->runtime1260))
        return -1;
    for (size_t i = 0; i < 7; ++i) {
        if (!isfinite(config->original_thickness[i]) || rf2_rt_patch_load_validate(config->patch_tables[i]))
            return -1;
    }
    rf2_force_phase_workspace *workspace = calloc(1, sizeof *workspace);
    if (!workspace) return -2;
    workspace->config = *config;
    for (size_t i = 0; i < 7; ++i) {
        workspace->config.material[i].patch_table = workspace->config.patch_tables[i];
    }
    *out = workspace;
    return 0;
}

void rf2_rt_force_phase_destroy(rf2_force_phase_workspace *workspace) {
    free(workspace);
}

static int prepare_context(const rf2_force_phase_config *config, const uint8_t *header,
                           const rf2_force_pool_frame *frame, rf2_fc_context *context) {
    const double *omega = frame->angular_velocity;
    *context = (rf2_fc_context){0};
    context->dt = config->dt;
    memcpy(context->ring_center, frame->center, sizeof context->ring_center);
    memcpy(context->omega, omega, sizeof context->omega);
    memcpy(context->linear_velocity, frame->linear_velocity, sizeof context->linear_velocity);
    context->gauge_pressure = frame->absolute_pressure - 101325.;
    context->carcass_temperature = frame->carcass_temperature;
    context->rotation_squared = (omega[0] * omega[0] + omega[1] * omega[1]) + omega[2] * omega[2];
    context->runtime1260 = config->runtime1260;
    context->previous_f88 = frame->previous_f88;
    context->thermal_enabled = frame->thermal_enabled;
    context->wear_enabled = frame->wear_enabled;
    context->patch_controls = (rf2_patch_load_controls){
        load_double(header, 0x11b8), load_double(header, 0x11c0),
        load_double(header, 0x11c8), load_double(header, 0x11d0)
    };
    double delta[5] = {
        context->gauge_pressure - load_double(header, 0x11d8),
        context->carcass_temperature - load_double(header, 0x11f0),
        context->rotation_squared - load_double(header, 0x1208),
        load_double(header, 0x12e8), load_double(header, 0x12f0)
    };
    const size_t inverse_offsets[5] = {0x11e0, 0x11f8, 0x1210, 0x1220, 0x1230};
    for (size_t i = 0; i < 5; ++i) {
        double negative = load_double(header, inverse_offsets[i]);
        double positive = load_double(header, inverse_offsets[i] + 8);
        if (!isfinite(delta[i]) || !isfinite(negative) || !isfinite(positive)) return -1;
        int side = delta[i] >= 0.;
        float weight = (float)(delta[i] * (side ? positive : negative));
        if (!isfinite(weight)) return -1;
        float cap = i < 3 ? 2.f : 1.f;
        context->patch_indices[i] = 1 + 2 * (int)i + side;
        context->patch_weights[i] = weight < cap ? weight : cap;
    }
    return 0;
}

static int read_terrain(const rf2_force_phase_config *config, const uint8_t *record, rf2_fc_terrain *out) {
    uint64_t address, vertices[3];
    read_field(record, 0x08, &address, sizeof address);
    read_field(record, 0x18, vertices, sizeof vertices);
    for (size_t i = 0; i < 3; ++i) {
        if (vertices[i] != config->default_rgba) return -1;
        memcpy(out->vertex_rgba[i], config->vertex_rgba, sizeof config->vertex_rgba);
    }
    const rf2_force_terrain_material *material = NULL;
    for (size_t i = 0; i < 2; ++i) {
        if (config->terrain[i].address == address) material = &config->terrain[i];
    }
    if (!material) return -1;
    memcpy(out->terrain, material->fields, sizeof out->terrain);
    out->surface_index = material->surface_index;
    read_field(record, 0x30, out->origin_xz, sizeof out->origin_xz);
    read_field(record, 0x40, out->barycentric, sizeof out->barycentric);
    return 0;
}

static int validate_input(const rf2_force_phase_input *input, uint16_t *cache_count) {
    if (!input || !input->header || !input->pool || !input->cache_allocation || !input->cache_permutation ||
        (input->active_count && !input->active) || input->header_size != RF2_FORCE_HEADER ||
        input->pool_size != RF2_FORCE_POOL_COUNT * RF2_FORCE_POOL_RECORD ||
        input->active_count > RF2_FORCE_POOL_COUNT || input->cache_capacity == 0 ||
        input->cache_capacity > RF2_FORCE_CACHE_MAX_CAPACITY ||
        input->cache_allocation_size != input->cache_capacity * RF2_FORCE_CACHE_RECORD_STRIDE ||
        input->incoming_j1_scratch < 0 || input->incoming_j1_scratch > 2) return -1;
    uint32_t pool_count, active_count;
    uint16_t capacity;
    read_field(input->header, 0x700, &pool_count, sizeof pool_count);
    read_field(input->header, 0xd68, &active_count, sizeof active_count);
    read_field(input->header, 0xdd0, &capacity, sizeof capacity);
    read_field(input->header, 0xdd2, cache_count, sizeof *cache_count);
    if (pool_count != RF2_FORCE_POOL_COUNT || active_count != input->active_count ||
        capacity != input->cache_capacity || *cache_count > capacity) return -1;
    return 0;
}

int rf2_rt_force_phase_step(rf2_force_phase_workspace *workspace, const rf2_force_phase_input *input,
    const rf2_force_phase_result **out, rf2_force_phase_error *error) {
    uint16_t initial_cache_count;
    if (!workspace || !out || validate_input(input, &initial_cache_count))
        return fail(error, RF2_FORCE_VALIDATE, -1, -1);
    const rf2_force_phase_config *config = &workspace->config;
    rf2_force_pool_frame frame;
    rf2_fc_context context;
    if (rf2_rt_force_read_frame(input->header, &frame) || prepare_context(config, input->header, &frame, &context))
        return fail(error, RF2_FORCE_VALIDATE, -2, -1);

    unsigned idle = 1u - workspace->published;
    rf2_force_phase_result *result = &workspace->results[idle];
    memcpy(result->pool, input->pool, input->pool_size);
    memcpy(result->cache_permutation, input->cache_permutation, input->cache_capacity * sizeof(uint16_t));
    memcpy(result->cache_allocation, input->cache_allocation, input->cache_allocation_size);
    result->active_count = input->active_count;
    result->original_count = input->active_count;
    result->visited_count = 0;
    result->logged_count = 0;
    result->cache_capacity = (uint16_t)input->cache_capacity;
    result->outgoing_j1_scratch = input->incoming_j1_scratch;
    memcpy(result->force, frame.force, sizeof result->force);
    memcpy(result->torque_before_tail, frame.torque, sizeof result->torque_before_tail);
    rf2_force_cache cache = {result->cache_allocation, result->cache_permutation,
                            result->cache_capacity, initial_cache_count, 0};
    rf2_force_cache_scene cache_scene = {config->primitives, 2, config->material_base, config->default_rgba};
    int status = rf2_force_cache_begin(&cache);
    if (status) return fail(error, RF2_FORCE_CACHE, status, -1);

    /* Resolve terrain for the original list before swap-removals can reorder it. */
    for (size_t i = 0; i < input->active_count; ++i) {
        uint16_t index = input->active[i];
        if (index >= RF2_FORCE_POOL_COUNT) return fail(error, RF2_FORCE_GEOMETRY, -1, index);
        uint8_t *record = result->pool + index * RF2_FORCE_POOL_RECORD;
        rf2_contact_geometry_result *geometry = &workspace->geometry[index];
        status = rf2_rt_force_read_geometry(record, (uint16_t)i, &frame,
                                          config->geometry_pairs, config->original_thickness, geometry);
        if (status) return fail(error, RF2_FORCE_GEOMETRY, status, index);
        uint8_t depths = (uint8_t)geometry->positive_depth_count;
        status = rf2_force_cache_admit(&cache_scene, &cache, record, depths, &result->cache_decisions[i]);
        if (status) return fail(error, RF2_FORCE_CACHE, status, index);
        result->original[i] = index;
        result->active[i] = index;
        result->positive_depths[i] = depths;
    }

    rf2_force_tail_accumulator tail = {0};
    size_t i = 0;
    while (i < result->active_count) {
        uint16_t index = result->active[i];
        uint8_t *record = result->pool + index * RF2_FORCE_POOL_RECORD;
        const rf2_contact_geometry_result *geometry = &workspace->geometry[index];
        rf2_fc_state contact;
        status = rf2_rt_force_read_contact(record, (uint16_t)i, result->outgoing_j1_scratch, &contact);
        if (status) return fail(error, RF2_FORCE_READ_CONTACT, status, index);
        rf2_fc_terrain terrain = {0};
        if (contact.packed_states || geometry->positive_depth_count) {
            uint16_t cache_index;
            read_field(record, 0x62, &cache_index, sizeof cache_index);
            if (cache_index >= cache.capacity || read_terrain(config,
                    cache.allocation + cache_index * RF2_FORCE_CACHE_RECORD_STRIDE, &terrain))
                return fail(error, RF2_FORCE_TERRAIN, -1, index);
        }
        rf2_fc_output update;
        status = rf2_rt_force_contact(&config->shared, &config->material[record[0x66]], &context,
                                      &terrain, geometry, &contact, &update);
        if (status) return fail(error, RF2_FORCE_CONTACT, status, index);
        result->visited[result->visited_count++] = index;
        int has_log = 0;
        double log_coordinate = 0.;
        for (size_t j = 0; j < 2; ++j) {
            const rf2_fc_bristle_output *bristle = &update.bristles[j];
            if (bristle->has_dispatch) {
                for (size_t k = 0; k < 3; ++k) {
                    result->force[k] = bristle->dispatch.world_force[k] + result->force[k];
                    result->torque_before_tail[k] = bristle->dispatch.world_torque[k] + result->torque_before_tail[k];
                }
            }
            int include_torque = bristle->has_dispatch && bristle->dispatch.branch != RF2_BRISTLE_CLEAR;
            status = rf2_rt_force_tail_add(&tail, bristle->has_normal, bristle->diagnostic12d8,
                bristle->diagnostic12e0, bristle->history_count, include_torque,
                bristle->auxiliary_normal, geometry->normal, bristle->dispatch.state.anchor, frame.center);
            if (status) return fail(error, RF2_FORCE_ACCUMULATE, status, index);
            if (bristle->has_log) {
                has_log = 1;
                log_coordinate = bristle->log_coordinate;
            }
        }
        status = rf2_rt_force_write_contact(record, &update.state, has_log, log_coordinate);
        if (status) return fail(error, RF2_FORCE_WRITE_CONTACT, status, index);
        if (has_log) result->logged[result->logged_count++] = index;
        if (update.has_scratch) result->outgoing_j1_scratch = update.outgoing_j1_scratch;
        if (update.removed) {
            status = rf2_rt_force_remove_contact(result->pool, result->active, &result->active_count, i);
            if (status) return fail(error, RF2_FORCE_REMOVE, status, index);
        } else {
            ++i;
        }
    }
    status = rf2_force_cache_finalize(&cache);
    if (status) return fail(error, RF2_FORCE_CACHE, status, -1);
    result->cache_active_count = cache.active_count;
    result->cache_generation = cache.generation;
    const double *orientation = frame.orientation;
    double axis_a[3] = {orientation[0], orientation[3], orientation[6]};
    status = rf2_rt_force_tail_finish(&tail, orientation, frame.force, result->force,
                                     result->torque_before_tail, axis_a, &result->tail);
    if (status) return fail(error, RF2_FORCE_TAIL, status, -1);
    workspace->published = idle;
    *out = result;
    if (error) *error = (rf2_force_phase_error){0, 0, -1};
    return 0;
}
