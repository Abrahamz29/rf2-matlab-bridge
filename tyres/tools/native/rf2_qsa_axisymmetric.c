#include "rf2_qsa_axisymmetric.h"

#include <limits.h>
#include <math.h>
#include <stddef.h>
#include <stdlib.h>
#include <string.h>

/* Reuse the ordered in-place cell kernel and its prepared reference offsets.
   The full-mesh wrapper would copy the entire force grid onto itself on every
   step. Its two global names also exist in the independent whole-mesh object. */
#define rf2_hex_force rf2_qsa_axis_hex_force
#define rf2_bulk_batch rf2_qsa_axis_bulk_batch
#include "rf2_bulk_batch.c"
#undef rf2_bulk_batch
#undef rf2_hex_force

typedef struct {
    double inactive_speed_squared;
    size_t contact_limit;
    double *hex_reference;
} axis_block;

static size_t index3(const rf2_axis_mesh *mesh, int sector, int layer, int node)
{
    if (sector == -1) sector = mesh->sections - 1;
    if (sector == mesh->sections) sector = 0;
    return 3 * (((size_t)sector * mesh->layers + layer) * mesh->profile_count + node);
}

static int valid_settings(const rf2_axis_mesh *mesh, const rf2_axis_settings *settings,
                          const rf2_axis_state *state)
{
    if (!mesh || !settings || !state || mesh->profile_count < 2 || mesh->layers < 2 ||
        mesh->sections < 3 || mesh->profile_count > INT_MAX / 3 / mesh->layers / mesh->sections ||
        !mesh->masses || !mesh->inner || !mesh->outer || !mesh->anchor_stiffness ||
        !mesh->plane_stiffness || !mesh->links || !mesh->cell_indices || !mesh->cell_reference ||
        !mesh->cell_scales || !mesh->cell_maps || !state->positions || !state->velocities ||
        !state->forces || !state->contact || !state->cell_records ||
        !isfinite(mesh->radial_cutoff) || !isfinite(mesh->neighbor_sine) ||
        !isfinite(mesh->neighbor_cosine) || !isfinite(settings->angular_speed) ||
        !isfinite(settings->inner_pressure) || !isfinite(settings->outer_pressure) ||
        !isfinite(state->plane_offset)) return 0;
    for (int c = 0; c < 3; ++c) {
        if (!isfinite(settings->normal[c]) || !isfinite(settings->selected_force[c]) ||
            !isfinite(settings->selected_torque[c])) return 0;
    }
    return 1;
}

static void initial_active_forces(const rf2_axis_mesh *mesh, const rf2_axis_settings *settings,
                                  rf2_axis_state *state)
{
    const int nodes = mesh->profile_count;
    const int outer_layer = mesh->layers - 1;
    double sums[4] = {0.0, 0.0, 0.0, 0.0}, inverse[4];
    for (int n = 0; n < nodes; ++n) {
        if (mesh->outer[2 * n + 1] >= mesh->radial_cutoff) continue;
        size_t j = index3(mesh, 0, outer_layer, n);
        double x = state->positions[j], y = state->positions[j + 1], z = state->positions[j + 2];
        double mass = mesh->masses[j / 3];
        sums[0] += (y * y + z * z) * mass;
        sums[1] += (x * x + z * z) * mass;
        sums[2] += (x * x + y * y) * mass;
        sums[3] += mass;
    }
    for (int i = 0; i < 4; ++i) inverse[i] = 1.0 / sums[i];
    double inv_sections = 1.0 / mesh->sections;
    for (int layer = 0; layer < mesh->layers; ++layer) {
        for (int n = 0; n < nodes; ++n) {
            size_t j = index3(mesh, 0, layer, n);
            double x = state->positions[j], y = state->positions[j + 1], z = state->positions[j + 2];
            double mass = mesh->masses[j / 3];
            double fx = 0.0, fz = 0.0;
            double fy = mass * settings->angular_speed * settings->angular_speed * y;
            if (layer == outer_layer && mesh->outer[2 * n + 1] < mesh->radial_cutoff) {
                double patch = inverse[3] * 1.0 * mass;
                double scale = inverse[3] * mass;
                fx = 0.0 * patch + scale * inv_sections * settings->selected_force[0];
                fy = fy + patch * 0.0 + scale * inv_sections * settings->selected_force[1];
                fz = patch * 0.0 + 0.0 + scale * inv_sections * settings->selected_force[2];
                if (0.0 < (y * y + z * z) * mass) {
                    double q = inv_sections * settings->selected_torque[0] * inverse[0] * mass;
                    fx += q * 0.0;
                    fy += q * -z;
                    fz += q * y;
                }
                if (0.0 < (x * x + z * z) * mass) {
                    double q = inverse[1] * inv_sections * settings->selected_torque[1] * mass;
                    fx += q * z;
                    fy += q * 0.0;
                    fz += q * -x;
                }
                if (0.0 < (x * x + y * y) * mass) {
                    double q = inverse[2] * inv_sections * settings->selected_torque[2] * mass;
                    fx += q * -y;
                    fy += q * x;
                    fz += q * 0.0;
                }
            }
            state->forces[j] = fx;
            state->forces[j + 1] = fy;
            state->forces[j + 2] = fz;
        }
    }
}

static int add_link(const rf2_axis_link *link, const double *p, const double *v,
                    double *f, size_t a, size_t b)
{
    double dx = p[b] - p[a], dy = p[b + 1] - p[a + 1], dz = p[b + 2] - p[a + 2];
    double length = sqrt(dy * dy + dx * dx + dz * dz);
    if (length == 0.0 || !isfinite(length)) return 0;
    double inv = 1.0 / length, normal[3] = {inv * dx, dy * inv, dz * inv};
    double extension = length - link->rest_length;
    int compression = extension < 0.0;
    double stiffness = compression ? link->compression_stiffness : link->tension_stiffness;
    double fraction = compression ? link->compression_fraction : link->tension_fraction;
    double elastic;
    if (link->bypass_transition || fraction == 0.0) {
        elastic = extension * stiffness;
    } else {
        double threshold = link->rest_length * fraction;
        double middle = (link->tension_stiffness - link->compression_stiffness) * link->blend +
                        link->compression_stiffness;
        int within = compression ? extension >= threshold : extension <= threshold;
        if (threshold == 0.0) return 0;
        elastic = within ? (((extension * 0.5) / threshold) * (stiffness - middle) + middle) * extension
                         : (stiffness + middle) * threshold * 0.5 + (extension - threshold) * stiffness;
    }
    for (int j = 0; j < 3; ++j) {
        f[a + j] = elastic * normal[j] + f[a + j];
        f[b + j] = f[b + j] - elastic * normal[j];
    }
    double rx = v[b] - v[a], ry = v[b + 1] - v[a + 1], rz = v[b + 2] - v[a + 2];
    double viscous = ((rx * normal[0] + ry * normal[1]) + rz * normal[2]) * link->damping;
    for (int j = 0; j < 3; ++j) {
        f[a + j] = viscous * normal[j] + f[a + j];
        f[b + j] = f[b + j] - viscous * normal[j];
    }
    return 1;
}

static int inner_links(const rf2_axis_mesh *mesh, rf2_axis_state *state)
{
    const int sector[8] = {1, 1, 0, -1, -1, -1, 0, 1};
    const int profile[8] = {0, 1, 1, 1, 0, -1, -1, -1};
    const int visitation[7] = {7, 0, 1, 2, 3, 4, 5};
    for (int node = 0; node < mesh->profile_count; ++node) {
        size_t a = index3(mesh, 0, 0, node);
        for (int k = 0; k < 7; ++k) {
            int direction = visitation[k], neighbor = node + profile[direction];
            if (neighbor < 0 || neighbor >= mesh->profile_count) continue;
            size_t b = index3(mesh, sector[direction], 0, neighbor);
            if (!add_link(&mesh->links[8 * node + direction], state->positions, state->velocities,
                          state->forces, a, b)) return -3;
        }
    }
    return 0;
}

static void pressure_quad(const double *p, double *f, const size_t ids[4], double pressure)
{
    const int targets[4][3] = {{0, 1, 2}, {0, 2, 3}, {0, 1, 3}, {1, 2, 3}};
    double ab[3], ac[3], ad[3], bc[3], bd[3];
    for (int c = 0; c < 3; ++c) {
        ab[c] = p[ids[1] + c] - p[ids[0] + c];
        ac[c] = p[ids[2] + c] - p[ids[0] + c];
        ad[c] = p[ids[3] + c] - p[ids[0] + c];
        bc[c] = p[ids[2] + c] - p[ids[1] + c];
        bd[c] = p[ids[3] + c] - p[ids[1] + c];
    }
    const double *u[4] = {ab, ac, ab, bc}, *v[4] = {ac, ad, ad, bd};
    double factor = pressure * 0.08333333333333333;
    for (int t = 0; t < 4; ++t) {
        const double *a = u[t], *b = v[t];
        double value[3] = {factor * (b[2] * a[1] - a[2] * b[1]),
                           factor * (a[2] * b[0] - b[2] * a[0]),
                           factor * (b[1] * a[0] - a[1] * b[0])};
        for (int vertex = 0; vertex < 3; ++vertex) {
            size_t start = ids[targets[t][vertex]];
            for (int c = 0; c < 3; ++c) f[start + c] = value[c] + f[start + c];
        }
    }
}

static void pressure_seam(const rf2_axis_mesh *mesh, const rf2_axis_settings *settings,
                          rf2_axis_state *state)
{
    for (int sector = -1; sector <= 0; ++sector) {
        for (int side = 0; side < 2; ++side) {
            int layer = side ? mesh->layers - 1 : 0;
            double pressure = side ? settings->outer_pressure : -settings->inner_pressure;
            for (int node = 0; node < mesh->profile_count - 1; ++node) {
                size_t ids[4] = {index3(mesh, sector, layer, node), index3(mesh, sector + 1, layer, node),
                                 index3(mesh, sector + 1, layer, node + 1), index3(mesh, sector, layer, node + 1)};
                pressure_quad(state->positions, state->forces, ids, pressure);
            }
        }
    }
}

static int anchor_and_plane(const rf2_axis_mesh *mesh, const rf2_axis_settings *settings,
                            rf2_axis_state *state)
{
    double *f = state->forces;
    const double *p = state->positions;
    for (int node = 0; node < mesh->profile_count; ++node) {
        double stiffness = mesh->anchor_stiffness[node];
        if (stiffness == 0.0) continue;
        for (int layer = 0; layer < mesh->layers; ++layer) {
            size_t j = index3(mesh, 0, layer, node);
            double a = (double)layer / (mesh->layers - 1);
            double x = (mesh->outer[2 * node] - mesh->inner[2 * node]) * a + mesh->inner[2 * node];
            double y = (mesh->outer[2 * node + 1] - mesh->inner[2 * node + 1]) * a + mesh->inner[2 * node + 1];
            f[j] = (x - p[j]) * stiffness + f[j];
            f[j + 1] = stiffness * (y - p[j + 1]) + f[j + 1];
            f[j + 2] = stiffness * (y * 0.0 - p[j + 2]) + f[j + 2];
        }
    }
    const double *normal = settings->normal;
    for (int node = 0; node < mesh->profile_count; ++node) {
        size_t j = index3(mesh, 0, mesh->layers - 1, node);
        double depth = state->plane_offset - ((p[j + 1] * normal[1] + p[j] * normal[0]) + p[j + 2] * normal[2]);
        if (!isfinite(depth)) return -4;
        state->contact[j / 3] = 0.0;
        if (depth <= 0.0) continue;
        double magnitude = depth * mesh->plane_stiffness[node];
        state->contact[j / 3] = magnitude;
        for (int c = 0; c < 3; ++c) f[j + c] = magnitude * normal[c] + f[j + c];
    }
    return 0;
}

static int assemble(const rf2_axis_mesh *mesh, const rf2_axis_settings *settings,
                    rf2_axis_state *state, int refresh, const double *hex_reference)
{
    initial_active_forces(mesh, settings, state);
    uint32_t cell_count = (uint32_t)(2 * (mesh->layers - 1) * (mesh->profile_count - 1));
    uint32_t node_count = (uint32_t)(mesh->profile_count * mesh->layers * mesh->sections);
    const rf2_bulk_job job = {
        node_count, mesh->cell_indices, state->positions, mesh->cell_reference, mesh->cell_scales,
        mesh->cell_maps, hex_reference, state->cell_records, state->forces, refresh
    };
    for (uint32_t cell = 0; cell < cell_count; ++cell) {
        if (rf2_bulk_cell(&job, cell)) return -2;
    }
    int status = inner_links(mesh, state);
    if (status) return status;
    pressure_seam(mesh, settings, state);
    return anchor_and_plane(mesh, settings, state);
}

static double maximum_speed_squared(const double *v, size_t count, double maximum)
{
    for (size_t i = 0; i < count; ++i, v += 3) {
        double squared = (v[0] * v[0] + v[1] * v[1]) + v[2] * v[2];
        if (maximum < squared) maximum = squared;
    }
    return maximum;
}

static int relax(const rf2_axis_mesh *mesh, const rf2_axis_settings *settings,
                 rf2_axis_state *state, size_t active, const axis_block *block)
{
    double damping = state->damping;
    if (settings->auto_damping) {
        double maximum = 0.0;
        size_t count = active * mesh->sections;
        if (block) {
            maximum = maximum_speed_squared(state->velocities, 2 * active, block->inactive_speed_squared);
            maximum = maximum_speed_squared(state->velocities + 3 * (count - active), active, maximum);
        } else {
            maximum = maximum_speed_squared(state->velocities, count, 0.0);
        }
        damping = 0.9995 - sqrt(maximum) * 0.01;
        if (damping < 0.99) damping = 0.99;
    }
    double ramp = state->ramp + 0.0002;
    if (ramp > 1.0) ramp = 1.0;
    double dt = (settings->step_factor * settings->time_scale) * ramp;
    for (size_t i = 0; i < active; ++i) {
        double mass = mesh->masses[i];
        if (!isfinite(mass) || mass <= 0.0) return -5;
        double factor = (1.0 / mass) * dt;
        for (int c = 0; c < 3; ++c) {
            size_t j = 3 * i + c;
            double force = state->forces[j];
            double velocity = damping * state->velocities[j] + (force + (force - state->previous_active[j]) * 0.1) * factor;
            double position = dt * velocity + state->positions[j];
            if (!isfinite(velocity) || !isfinite(position)) return -6;
            state->velocities[j] = velocity;
            state->positions[j] = position;
        }
    }
    state->damping = damping;
    state->ramp = ramp;
    state->effective_dt = dt;
    return 0;
}

static void synchronize_neighbors(const rf2_axis_mesh *mesh, rf2_axis_state *state, size_t active)
{
    double *arrays[2] = {state->positions, state->velocities};
    double sine = mesh->neighbor_sine, cosine = mesh->neighbor_cosine;
    for (size_t i = 0; i < active; ++i) {
        size_t plus = 3 * (active + i), minus = 3 * (active * (mesh->sections - 1) + i);
        for (int array = 0; array < 2; ++array) {
            double *values = arrays[array];
            double x = values[3 * i], y = values[3 * i + 1], z = values[3 * i + 2];
            values[plus] = x;
            values[plus + 1] = y * cosine - z * sine;
            values[plus + 2] = y * sine + z * cosine;
            values[minus] = x;
            values[minus + 1] = y * cosine + z * sine;
            values[minus + 2] = z * cosine - y * sine;
        }
    }
}

int rf2_axisymmetric_refresh_forces(const rf2_axis_mesh *mesh, const rf2_axis_settings *settings,
                                    rf2_axis_state *state)
{
    if (!valid_settings(mesh, settings, state)) return -1;
    return assemble(mesh, settings, state, 0, NULL);
}

static int step(const rf2_axis_mesh *mesh, const rf2_axis_settings *settings,
                rf2_axis_state *state, const axis_block *block)
{
    if (!valid_settings(mesh, settings, state) || !state->previous_active ||
        !isfinite(state->ramp) || state->ramp < 0.0 || state->ramp > 1.0 || !isfinite(state->damping) ||
        !isfinite(settings->step_factor) || settings->step_factor < 0.0 ||
        !isfinite(settings->time_scale) || settings->time_scale < 0.0) return -1;
    size_t active = (size_t)mesh->profile_count * mesh->layers;
    memcpy(state->previous_active, state->forces, 3 * active * sizeof(double));
    uint32_t counter = state->counter + 1u;
    int status = assemble(mesh, settings, state, (counter & 31u) == 0, block ? block->hex_reference : NULL);
    if (status) return status;
    status = relax(mesh, settings, state, active, block);
    if (status) return status;
    synchronize_neighbors(mesh, state, active);
    double measured = 0.0;
    size_t count = active * mesh->sections;
    size_t stop = block ? block->contact_limit : count;
    for (size_t i = 0; i < stop; ++i) measured += state->contact[i];
    if (stop < count) measured += 0.0;
    state->measured_load = measured;
    state->counter = counter;
    return 0;
}

int rf2_axisymmetric_step(const rf2_axis_mesh *mesh, const rf2_axis_settings *settings,
                          rf2_axis_state *state)
{
    return step(mesh, settings, state, NULL);
}

static int sample_metric(const rf2_axis_mesh *mesh, const rf2_axis_state *state,
                         double total_mass, rf2_axis_metric *metric)
{
    size_t active = (size_t)mesh->profile_count * mesh->layers;
    double sum = 0.0, maximum = 0.0;
    for (size_t i = 0; i < active; ++i) {
        const double *f = state->forces + 3 * i;
        double norm = sqrt((f[0] * f[0] + f[1] * f[1]) + f[2] * f[2]);
        if (!isfinite(norm)) return -7;
        if (maximum <= norm) maximum = norm;
        sum += norm;
    }
    double scaled = sum * mesh->sections;
    double mean = scaled / (double)(active * mesh->sections);
    double error = maximum + mean;
    double threshold = (total_mass + 8.0) * 1e-5;
    int completion_checked = (state->counter + 1u) % 1000u == 0u;
    int complete = completion_checked && error <= threshold;
    *metric = (rf2_axis_metric){sum, scaled, maximum, mean, error, threshold,
              error <= threshold ? 100.0 : sqrt(threshold / error) * 100.0, completion_checked, complete};
    return 0;
}

static void update_history(rf2_axis_history *history, double mean, double *ramp,
                           uint32_t rounded_stagnation)
{
    if (mean > 1000.0 && history->previous_mean < mean && history->previous_previous_mean < history->previous_mean) {
        *ramp = 0.5;
    }
    double ratio = history->reference_mean <= 0.0 ? 0.0 : mean / history->reference_mean;
    if (history->reference_mean <= 0.0 || ratio <= 0.995 || 1.005 <= ratio) {
        history->stagnant_samples = 0;
        history->reference_mean = mean;
    } else {
        ++history->stagnant_samples;
        uint32_t limit = rounded_stagnation + 25u;
        if (limit <= history->stagnant_samples && *ramp > 0.75) *ramp = 0.75;
    }
    history->previous_previous_mean = history->previous_mean;
    history->previous_mean = mean;
}

int rf2_axisymmetric_advance(const rf2_axis_mesh *mesh, const rf2_axis_settings *settings,
                             rf2_axis_state *state, rf2_axis_history *history,
                             unsigned steps, uint32_t rounded_stagnation, double total_mass,
                             rf2_axis_metric *metric)
{
    if (!state || !history || !metric || !steps || steps > 1000u - ((state->counter + 1u) % 1000u) ||
        rounded_stagnation > 1000u || !isfinite(total_mass) || total_mass < 0.0 ||
        !isfinite(history->previous_mean) || !isfinite(history->previous_previous_mean) ||
        !isfinite(history->reference_mean)) return -1;
    if (!valid_settings(mesh, settings, state)) return -1;
    const size_t active = (size_t)mesh->profile_count * mesh->layers;
    const size_t count = active * mesh->sections;
    axis_block block = {0.0, count, NULL};
    /* Until the next display expansion, only sectors 0, 1 and S-1 change.
       Re-read the untouched sectors on every advance, including after resume. */
    if (settings->auto_damping)
        block.inactive_speed_squared = maximum_speed_squared(state->velocities + 6 * active,
                                                             count - 3 * active, 0.0);
    /* Only sector-zero contacts can change. Skip a suffix of positive zeros
       while retaining every stored load and its original summation order. */
    while (block.contact_limit > active) {
        uint64_t bits;
        memcpy(&bits, &state->contact[block.contact_limit - 1], sizeof bits);
        if (bits) break;
        --block.contact_limit;
    }
    if (steps >= 16) {
        size_t cells = 2 * (size_t)(mesh->layers - 1) * (mesh->profile_count - 1);
        if (cells <= SIZE_MAX / (RF2_HEX_PREPARED_CELL * sizeof(double)))
            block.hex_reference = malloc(cells * RF2_HEX_PREPARED_CELL * sizeof(double));
        if (block.hex_reference)
            for (size_t i = 0; i < cells; ++i)
                rf2_hex_prepare(mesh->cell_reference + 24*i, mesh->cell_scales[i], state->cell_records + 230*i,
                                block.hex_reference + RF2_HEX_PREPARED_CELL*i);
    }
    int status = 0;
    for (unsigned i = 0; i < steps; ++i) {
        status = step(mesh, settings, state, &block);
        if (status) break;
        ++history->counter;
        int sampled = (history->counter & 3u) == 0u;
        if (sampled || i + 1 == steps) {
            status = sample_metric(mesh, state, total_mass, metric);
            if (status) break;
        }
        if (sampled) update_history(history, metric->mean, &state->ramp, rounded_stagnation);
    }
    free(block.hex_reference);
    return status;
}

int rf2_axisymmetric_expand_display(const rf2_axis_mesh *mesh, rf2_axis_state *state,
                                    const double *sine, const double *cosine)
{
    if (!mesh || !state || !sine || !cosine || !state->positions || !state->velocities ||
        mesh->profile_count < 2 || mesh->layers < 2 || mesh->sections < 3 ||
        mesh->profile_count > INT_MAX / 3 / mesh->layers / mesh->sections) return -1;
    size_t active = (size_t)mesh->profile_count * mesh->layers;
    double *arrays[2] = {state->positions, state->velocities};
    for (int sector = 1; sector < mesh->sections; ++sector) {
        double s = sine[sector], c = cosine[sector];
        if (!isfinite(s) || !isfinite(c)) return -1;
        for (size_t i = 0; i < active; ++i) {
            size_t dest = 3 * ((size_t)sector * active + i);
            for (int array = 0; array < 2; ++array) {
                double *values = arrays[array];
                double x = values[3 * i], y = values[3 * i + 1], z = values[3 * i + 2];
                values[dest] = x;
                values[dest + 1] = y * c - z * s;
                values[dest + 2] = z * c + y * s;
            }
        }
    }
    return 0;
}
