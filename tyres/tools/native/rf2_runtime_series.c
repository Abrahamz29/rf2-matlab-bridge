#include "rf2_runtime_series.h"

#include <math.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#else
#include <time.h>
#endif

struct rf2_r1_runtime {
    rf2_r1_model_config model;
    rf2_force_phase_workspace *force;
    rf2_collision_frame *collision;
    rf2_step_finish_config finish;
    rf2_sector_input sector_input;
    rf2_step_prepared prepared;
    rf2_sector_output sector;
    rf2_step_finish_result finished;
    rf2_r1_state carried;
    uint8_t collision_pool[RF2_SECTOR_POOL];
    uint16_t active[RF2_FORCE_POOL_COUNT];
    double initial_thickness[RF2_FORCE_POOL_COUNT];
};

static double now_seconds(void) {
#ifdef _WIN32
    LARGE_INTEGER count, frequency;
    QueryPerformanceCounter(&count);
    QueryPerformanceFrequency(&frequency);
    return (double)count.QuadPart / (double)frequency.QuadPart;
#else
    struct timespec time;
    timespec_get(&time, TIME_UTC);
    return (double)time.tv_sec + (double)time.tv_nsec * 1.0e-9;
#endif
}

static double load_double(const uint8_t *raw, size_t offset) {
    double value;
    memcpy(&value, raw + offset, sizeof value);
    return value;
}

static int fail(rf2_r1_error *error, size_t step, int stage, int detail, int pool_index) {
    if (error) *error = (rf2_r1_error){0, step, stage, detail, pool_index};
    return -stage;
}

int rf2_rt_r1_create(const rf2_r1_model_config *config, rf2_r1_runtime **out) {
    if (!config || !out || !config->force || !config->sector ||
        !isfinite(config->base_ring_mass) || config->base_ring_mass <= 0. ||
        config->force->dt != config->sector->dt || !isfinite(config->sector->gas_factor) ||
        rf2_rt_lookup_validate(config->lookup)) return -1;
    double cp;
    if (rf2_rt_heat_capacity_query(config->cp, 298.15, &cp)) return -1;
    rf2_r1_runtime *runtime = calloc(1, sizeof *runtime);
    if (!runtime) return -2;
    int status = rf2_rt_force_phase_create(config->force, &runtime->force);
    if (status) {
        free(runtime);
        return status;
    }
    runtime->model = *config;
    runtime->sector_input = *config->sector;
    runtime->finish.lookup = config->lookup;
    runtime->finish.cp = config->cp;
    runtime->finish.dt = config->force->dt;
    runtime->finish.gas_factor = config->sector->gas_factor;
    *out = runtime;
    return 0;
}

void rf2_rt_r1_destroy(rf2_r1_runtime *runtime) {
    if (!runtime) return;
    rf2_rt_collision_frame_destroy(runtime->collision);
    rf2_rt_force_phase_destroy(runtime->force);
    free(runtime);
}

int rf2_rt_r1_bind_case(rf2_r1_runtime *runtime, const rf2_r1_case_config *config) {
    if (!runtime || !config || !config->initial) return -1;
    double thickness[RF2_FORCE_POOL_COUNT];
    for (size_t i = 0; i < RF2_FORCE_POOL_COUNT; ++i) {
        thickness[i] = load_double(config->initial->pool, i * RF2_FORCE_POOL_RECORD + 0x30);
        if (!isfinite(thickness[i])) return -1;
    }
    rf2_collision_frame *collision;
    int status = rf2_rt_collision_frame_create(&config->collision, &collision);
    if (status) return status;
    rf2_rt_collision_frame_destroy(runtime->collision);
    runtime->collision = collision;
    memcpy(runtime->initial_thickness, thickness, sizeof thickness);
    memcpy(runtime->finish.stiffness, config->stiffness, sizeof runtime->finish.stiffness);
    memcpy(runtime->finish.damping, config->damping, sizeof runtime->finish.damping);
    memcpy(runtime->finish.external_acceleration, config->external_acceleration,
           sizeof runtime->finish.external_acceleration);
    return 0;
}

static void collect_sample(const rf2_r1_runtime *runtime, const rf2_r1_state *state,
                           const rf2_force_phase_result *force, const rf2_rt_body *hub, rf2_r1_sample *out) {
    const rf2_step_finish_result *finished = &runtime->finished;
    rf2_r1_sample sample = {0};
    memcpy(sample.force, force->force, sizeof sample.force);
    memcpy(sample.torque, force->tail.torque_after_tail, sizeof sample.torque);
    if (finished->has_hub) {
        memcpy(sample.hub_force, finished->coupling.body.force, sizeof sample.hub_force);
        memcpy(sample.hub_torque, finished->coupling.body.torque, sizeof sample.hub_torque);
    }
    if (hub) {
        memcpy(sample.hub_position, hub->position, sizeof sample.hub_position);
        memcpy(sample.hub_angular_velocity, hub->angular_velocity, sizeof sample.hub_angular_velocity);
    }
    memcpy(sample.ring_position, state->ring.position, sizeof sample.ring_position);
    memcpy(sample.ring_velocity, state->ring.velocity, sizeof sample.ring_velocity);
    memcpy(sample.ring_angular_velocity, state->ring.angular_velocity, sizeof sample.ring_angular_velocity);
    sample.active_count = state->active_count;
    sample.absolute_pressure = state->gas.absolute_pressure;
    sample.gas_temperature = state->gas.temperature;
    sample.gas_volume = state->gas.volume;
    double weighted = load_double(state->header, 0x450);
    for (size_t i = 1; i < 8; ++i) weighted = weighted + load_double(state->header, 0x450 + i * 0x60);
    sample.carcass_temperature = weighted * load_double(state->header, 0x3f0);
    for (size_t i = 0; i < RF2_FORCE_POOL_COUNT; ++i) {
        double thickness = load_double(state->pool, i * RF2_FORCE_POOL_RECORD + 0x30);
        double wear = runtime->initial_thickness[i] - thickness;
        if (wear > sample.max_accumulated_wear) sample.max_accumulated_wear = wear;
    }
    *out = sample;
}

static int step(rf2_r1_runtime *runtime, rf2_r1_state *state, const rf2_rt_body *hub,
                const rf2_force_phase_result **force_out, rf2_r1_error *error) {
    if (!runtime || !state || !runtime->collision || state->step >= 1000000 ||
        state->active_count > RF2_FORCE_POOL_COUNT || !state->cache_capacity ||
        state->cache_capacity > RF2_FORCE_CACHE_MAX_CAPACITY)
        return fail(error, state ? state->step + 1 : 0, RF2_R1_VALIDATE, -1, -1);
    size_t number = state->step + 1;
    rf2_step_prepared *prepared = &runtime->prepared;
    int status = rf2_rt_step_prepare(runtime->model.lookup, runtime->model.base_ring_mass, &state->ring,
                                    &state->gas, state->header, sizeof state->header, prepared);
    if (status) return fail(error, number, RF2_R1_PREPARE, status, -1);

    size_t active_count = state->active_count;
    memcpy(runtime->collision_pool, state->pool, sizeof state->pool);
    memcpy(runtime->active, state->active, active_count * sizeof state->active[0]);
    status = rf2_rt_collision_frame_advance(runtime->collision, prepared->runtime52 + 24,
        prepared->ring.position, prepared->ring.orientation, prepared->rotation_squared,
        prepared->header, sizeof prepared->header, runtime->collision_pool, sizeof runtime->collision_pool,
        runtime->active, &active_count, NULL);
    if (status) return fail(error, number, RF2_R1_COLLISION, status, -1);

    rf2_sector_input *sector_input = &runtime->sector_input;
    sector_input->gas_temperature = state->gas.temperature;
    sector_input->gas_amount = state->gas.amount;
    status = rf2_rt_heat_capacity_query(runtime->model.cp, state->gas.temperature, &sector_input->gas_cp);
    if (status) return fail(error, number, RF2_R1_SECTOR, status, -1);
    rf2_sector_output *sector = &runtime->sector;
    status = rf2_rt_sector_frame(sector_input, prepared->header, runtime->collision_pool,
                                 state->left, state->right, state->header, sector);
    if (status) return fail(error, number, RF2_R1_SECTOR, status, -1);

    const rf2_force_phase_result *force;
    rf2_force_phase_error force_error;
    rf2_force_phase_input force_input = {sector->header, sector->pool, state->cache_allocation,
        runtime->active, state->cache_permutation, sizeof sector->header, sizeof sector->pool,
        state->cache_capacity * RF2_FORCE_CACHE_RECORD_STRIDE, active_count, state->cache_capacity, 0};
    status = rf2_rt_force_phase_step(runtime->force, &force_input, &force, &force_error);
    if (status) return fail(error, number, RF2_R1_CONTACT_FORCE, status, force_error.pool_index);
    rf2_step_finish_input finish = {sector->header, sizeof sector->header, force,
        prepared->ring, state->gas, hub, prepared->carcass_temperature, prepared->rotation_squared,
        sector->gas_temperature, state->damping_power};
    rf2_step_finish_result *finished = &runtime->finished;
    status = rf2_rt_step_finish(&runtime->finish, &finish, finished);
    if (status) return fail(error, number, RF2_R1_FINISH, status, -1);

    state->ring = finished->ring;
    state->gas = finished->gas;
    state->damping_power = finished->coupling.damping_power;
    state->step = number;
    state->active_count = force->active_count;
    state->removal_scratch = force->outgoing_j1_scratch;
    memcpy(state->header, finished->header, sizeof state->header);
    memcpy(state->pool, force->pool, sizeof state->pool);
    memcpy(state->left, sector->left, sizeof state->left);
    memcpy(state->right, sector->right, sizeof state->right);
    memcpy(state->active, force->active, state->active_count * sizeof state->active[0]);
    memcpy(state->cache_allocation, force->cache_allocation, force_input.cache_allocation_size);
    memcpy(state->cache_permutation, force->cache_permutation, state->cache_capacity * sizeof state->cache_permutation[0]);
    for (size_t i = 0; i < force->logged_count; ++i) state->written_logs[force->logged[i]] = 1;
    *force_out = force;
    return 0;
}

int rf2_rt_r1_step(rf2_r1_runtime *runtime, rf2_r1_state *state, const rf2_rt_body *hub,
                   rf2_r1_sample *sample, rf2_r1_error *error) {
    const rf2_force_phase_result *force;
    int status = step(runtime, state, hub, &force, error);
    if (status) return status;
    if (sample) collect_sample(runtime, state, force, hub, sample);
    if (error) *error = (rf2_r1_error){0, state->step, 0, 0, -1};
    return 0;
}

static void add_sample(rf2_r1_statistics *statistics, const rf2_r1_sample *sample) {
    for (size_t i = 0; i < 3; ++i) {
        statistics->mean_force[i] += sample->force[i];
        statistics->mean_torque[i] += sample->torque[i];
        statistics->mean_hub_force[i] += sample->hub_force[i];
        statistics->mean_hub_torque[i] += sample->hub_torque[i];
    }
    ++statistics->sample_count;
}

static int run_case(rf2_r1_runtime *runtime, const rf2_r1_case_config *config,
                    rf2_r1_case_result *result, rf2_r1_error *error) {
    double setup_start = now_seconds();
    if (!config->initial || config->initial->step || !config->steps || config->steps > 1000000 ||
        !config->first_sample || config->first_sample > config->steps ||
        (config->free_rolling != 0 && config->free_rolling != 1) ||
        !isfinite(config->goal_load) || config->goal_load < -1. || config->goal_load > 20000.)
        return fail(error, 0, RF2_R1_VALIDATE, -1, -1);
    rf2_r1_statistics statistics = {.steps = config->steps,
        .hub_controlled = config->goal_load > 0. || config->free_rolling};
    if (statistics.hub_controlled && config->initial->header[0x13d2] != 1)
        return fail(error, 0, RF2_R1_VALIDATE, -2, -1);
    int status = rf2_rt_r1_bind_case(runtime, config);
    if (status) return fail(error, 0, RF2_R1_COLLISION, status, -1);
    rf2_hub_motion motion;
    status = rf2_rt_hub_motion_prepare(&config->hub_initial, runtime->finish.dt, config->camber_deg,
        config->longitudinal_velocity, config->slip_ratio, config->nominal_radius, &motion);
    if (status) return fail(error, 0, RF2_R1_HUB_MOTION, status, -1);
    rf2_rt_ring controlled = config->controlled_hub_initial;
    rf2_r1_state *state = &runtime->carried;
    *state = *config->initial;
    statistics.setup_seconds = now_seconds() - setup_start;

    for (size_t number = 1; number <= config->steps; ++number) {
        double start = now_seconds();
        rf2_rt_body hub;
        status = statistics.hub_controlled ? rf2_rt_hub_control_input(&controlled, &hub)
                                         : rf2_rt_hub_motion_query(&motion, number, &hub);
        if (status) return fail(error, number, RF2_R1_HUB_MOTION, status, -1);
        const rf2_force_phase_result *force;
        status = step(runtime, state, &hub, &force, error);
        if (status) return status;
        if (statistics.hub_controlled) {
            status = rf2_rt_hub_control_step(&controlled, &runtime->finished.coupling.body,
                             runtime->finish.dt, config->goal_load, config->free_rolling, &controlled);
            if (status) return fail(error, number, RF2_R1_HUB_CONTROL, status, -1);
        }
        double collection_start = now_seconds();
        statistics.physics_seconds += collection_start - start;
        if (result->trajectory) {
            rf2_r1_sample *sample = &result->trajectory[number - 1];
            collect_sample(runtime, state, force, &hub, sample);
            if (number >= config->first_sample) add_sample(&statistics, sample);
        } else if (number >= config->first_sample) {
            const rf2_step_finish_result *finished = &runtime->finished;
            for (size_t i = 0; i < 3; ++i) {
                statistics.mean_force[i] += force->force[i];
                statistics.mean_torque[i] += force->tail.torque_after_tail[i];
                statistics.mean_hub_force[i] += finished->coupling.body.force[i];
                statistics.mean_hub_torque[i] += finished->coupling.body.torque[i];
            }
            ++statistics.sample_count;
        }
        statistics.collection_seconds += now_seconds() - collection_start;
    }
    for (size_t i = 0; i < 3; ++i) {
        statistics.mean_force[i] /= (double)statistics.sample_count;
        statistics.mean_torque[i] /= (double)statistics.sample_count;
        statistics.mean_hub_force[i] /= (double)statistics.sample_count;
        statistics.mean_hub_torque[i] /= (double)statistics.sample_count;
    }
    if (statistics.hub_controlled) statistics.controlled_hub_final = controlled;
    if (result->final_state) *result->final_state = *state;
    result->statistics = statistics;
    return 0;
}

int rf2_rt_r1_series(rf2_r1_runtime *runtime, const rf2_r1_case_config *cases, size_t count,
                     rf2_r1_case_result *results, rf2_r1_error *error) {
    if (!runtime || !cases || !count || !results) return fail(error, 0, RF2_R1_VALIDATE, -1, -1);
    for (size_t i = 0; i < count; ++i) {
        int status = run_case(runtime, &cases[i], &results[i], error);
        if (status) {
            if (error) error->case_index = i;
            return status;
        }
    }
    if (error) *error = (rf2_r1_error){0, 0, 0, 0, -1};
    return 0;
}
