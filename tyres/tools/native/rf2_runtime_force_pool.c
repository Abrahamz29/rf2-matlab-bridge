#include "rf2_runtime_force_pool.h"

#include <math.h>
#include <string.h>

static double load_double(const uint8_t *record, size_t offset) {
    double value;
    memcpy(&value, record + offset, sizeof value);
    return value;
}

static uint16_t load_word(const uint8_t *record, size_t offset) {
    uint16_t value;
    memcpy(&value, record + offset, sizeof value);
    return value;
}

static void store_word(uint8_t *record, size_t offset, uint16_t value) {
    memcpy(record + offset, &value, sizeof value);
}

static void store_double(uint8_t *record, size_t offset, double value) {
    memcpy(record + offset, &value, sizeof value);
}

static int finite_vector(const double *values, size_t count) {
    for (size_t i = 0; i < count; ++i) {
        if (!isfinite(values[i])) return 0;
    }
    return 1;
}

int rf2_rt_force_read_frame(const uint8_t header[RF2_FORCE_HEADER], rf2_force_pool_frame *out) {
    if (!header || !out) return -1;
    rf2_force_pool_frame frame = {0};
    memcpy(frame.orientation, header + 0xea0, sizeof frame.orientation);
    memcpy(frame.center, header + 0xe50, sizeof frame.center);
    memcpy(frame.linear_velocity, header + 0xe38, sizeof frame.linear_velocity);
    memcpy(frame.angular_velocity, header + 0xef0, sizeof frame.angular_velocity);
    memcpy(frame.force, header + 0xe20, sizeof frame.force);
    memcpy(frame.torque, header + 0xf38, sizeof frame.torque);
    frame.absolute_pressure = load_double(header, 0x12c8);
    frame.carcass_temperature = load_double(header, 0x12d0);
    memcpy(frame.runtime52, header + 0x1020, sizeof frame.runtime52);
    memcpy(&frame.previous_f88, header + 0xf88, sizeof frame.previous_f88);
    frame.thermal_enabled = header[0x13d0];
    frame.wear_enabled = header[0x13d1];
    if (!finite_vector(frame.orientation, 9) || !finite_vector(frame.center, 3) ||
        !finite_vector(frame.linear_velocity, 3) || !finite_vector(frame.angular_velocity, 3) ||
        !finite_vector(frame.force, 3) || !finite_vector(frame.torque, 3) ||
        !isfinite(frame.absolute_pressure) || !isfinite(frame.carcass_temperature) ||
        frame.thermal_enabled > 1 || frame.wear_enabled > 1) return -1;
    for (size_t i = 0; i < 52; ++i) {
        if (!isfinite(frame.runtime52[i])) return -1;
    }
    *out = frame;
    return 0;
}

int rf2_rt_force_read_geometry(const uint8_t record[RF2_FORCE_POOL_RECORD],
    uint16_t active_slot, const rf2_force_pool_frame *frame, const double geometry_pairs[72][3][2],
    const double original_thickness[7], rf2_contact_geometry_result *out) {
    if (!record || !frame || !geometry_pairs || !original_thickness || !out ||
        active_slot >= RF2_FORCE_POOL_COUNT || load_word(record, 0x60) != active_slot) return -1;
    uint16_t cell = load_word(record, 0x64);
    uint8_t material = record[0x66];
    if (cell >= 72 || material >= 7) return -1;
    rf2_contact_geometry_input geometry = {0};
    for (size_t i = 0; i < 3; ++i) {
        geometry.axis_a[i] = frame->orientation[i * 3];
        geometry.axis_b[i] = frame->orientation[i * 3 + 1];
        geometry.axis_c[i] = frame->orientation[i * 3 + 2];
    }
    memcpy(geometry.ring_center, frame->center, sizeof geometry.ring_center);
    memcpy(geometry.normal, record + 0xc8, sizeof geometry.normal);
    geometry.plane_constant = load_double(record, 0xe0);
    memcpy(geometry.geometry_pairs, geometry_pairs[cell], sizeof geometry.geometry_pairs);
    for (size_t i = 0; i < 4; ++i) geometry.profile[i] = frame->runtime52[24 + 4 * material + i];
    geometry.material_thickness = original_thickness[material];
    geometry.remaining_thickness = load_double(record, 0x30);
    return rf2_rt_contact_geometry(&geometry, out);
}

static int finite_contact(const rf2_fc_state *state) {
    if (!finite_vector(state->depth.temperatures, 5) || !finite_vector(state->depth.coefficients, 4) ||
        !isfinite(state->depth.thickness) || !isfinite(state->depth.reciprocal) ||
        !isfinite(state->remaining_time) || !isfinite(state->wear_grip) ||
        !isfinite(state->degradation_coordinate)) return 0;
    for (size_t j = 0; j < 2; ++j) {
        const rf2_bristle_state *bristle = &state->states[j];
        if (bristle->code != ((state->packed_states >> (2 * j)) & 3) ||
            !finite_vector(bristle->anchor, 3) || !finite_vector(bristle->history_velocity, 2) ||
            !isfinite(bristle->micro_history)) return 0;
    }
    return 1;
}

int rf2_rt_force_read_contact(const uint8_t record[RF2_FORCE_POOL_RECORD], uint16_t active_slot,
    int incoming_j1_scratch, rf2_fc_state *out) {
    if (!record || !out || active_slot >= RF2_FORCE_POOL_COUNT || load_word(record, 0x60) != active_slot ||
        incoming_j1_scratch < 0 || incoming_j1_scratch > 2) return -1;
    rf2_fc_state state = {0};
    state.active_index = active_slot;
    state.incoming_j1_scratch = incoming_j1_scratch;
    memcpy(state.depth.temperatures, record, sizeof state.depth.temperatures);
    state.remaining_time = load_double(record, 0x28);
    state.depth.thickness = load_double(record, 0x30);
    state.depth.reciprocal = load_double(record, 0x38);
    memcpy(state.depth.coefficients, record + 0x40, sizeof state.depth.coefficients);
    state.packed_states = record[0x67];
    state.degradation_coordinate = load_double(record, 0xf0);
    state.wear_grip = load_double(record, 0xf8);
    for (size_t j = 0; j < 2; ++j) {
        rf2_bristle_state *bristle = &state.states[j];
        bristle->code = (state.packed_states >> (2 * j)) & 3;
        memcpy(bristle->anchor, record + 0x68 + j * 0x18, sizeof bristle->anchor);
        bristle->history_velocity[0] = load_double(record, 0x98 + j * 8);
        bristle->history_velocity[1] = load_double(record, 0xa8 + j * 8);
        memcpy(&bristle->micro_history, record + 0xb8 + j * 4, sizeof bristle->micro_history);
    }
    if (!finite_contact(&state)) return -1;
    *out = state;
    return 0;
}

int rf2_rt_force_write_contact(uint8_t record[RF2_FORCE_POOL_RECORD], const rf2_fc_state *state,
    int has_log, double log_coordinate) {
    if (!record || !state || !finite_contact(state) || (has_log && !isfinite(log_coordinate))) return -1;
    memcpy(record, state->depth.temperatures, sizeof state->depth.temperatures);
    store_double(record, 0x28, state->remaining_time);
    store_double(record, 0x30, state->depth.thickness);
    store_double(record, 0x38, state->depth.reciprocal);
    memcpy(record + 0x40, state->depth.coefficients, sizeof state->depth.coefficients);
    record[0x67] = state->packed_states;
    store_double(record, 0xf8, state->wear_grip);
    for (size_t j = 0; j < 2; ++j) {
        const rf2_bristle_state *bristle = &state->states[j];
        memcpy(record + 0x68 + j * 0x18, bristle->anchor, sizeof bristle->anchor);
        store_double(record, 0x98 + j * 8, bristle->history_velocity[0]);
        store_double(record, 0xa8 + j * 8, bristle->history_velocity[1]);
        memcpy(record + 0xb8 + j * 4, &bristle->micro_history, sizeof bristle->micro_history);
    }
    if (has_log) store_double(record, 0x100, log_coordinate);
    return 0;
}

int rf2_rt_force_remove_contact(uint8_t pool[RF2_FORCE_POOL_COUNT * RF2_FORCE_POOL_RECORD],
    uint16_t *active, size_t *active_count, size_t slot) {
    if (!pool || !active || !active_count || slot >= *active_count || *active_count > RF2_FORCE_POOL_COUNT)
        return -1;
    size_t last = *active_count - 1;
    uint16_t removed = active[slot], moved = active[last];
    if (removed >= RF2_FORCE_POOL_COUNT || moved >= RF2_FORCE_POOL_COUNT) return -1;
    uint8_t *removed_record = pool + removed * RF2_FORCE_POOL_RECORD;
    uint8_t *moved_record = pool + moved * RF2_FORCE_POOL_RECORD;
    if (load_word(removed_record, 0x60) != slot || load_word(moved_record, 0x60) != last) return -1;
    active[slot] = moved;
    store_word(moved_record, 0x60, (uint16_t)slot);
    store_word(removed_record, 0x60, UINT16_MAX);
    *active_count = last;
    return 0;
}
