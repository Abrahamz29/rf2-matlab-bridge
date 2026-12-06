#ifndef _WIN32
#define _POSIX_C_SOURCE 200809L
#endif

#include "rf2_qsa_structural_schedule.h"

#include <math.h>
#include <string.h>

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#else
#include <time.h>
#endif

#define CASE_STEP_LIMIT 60000u

typedef struct {
    double seconds;
#ifdef _WIN32
    LARGE_INTEGER start, frequency;
#else
    struct timespec start;
#endif
} schedule_deadline;

static int start_deadline(schedule_deadline *timer, double seconds)
{
    timer->seconds = seconds;
    if (seconds == 0.0) return 1;
#ifdef _WIN32
    return QueryPerformanceFrequency(&timer->frequency) && timer->frequency.QuadPart > 0 &&
           QueryPerformanceCounter(&timer->start);
#else
    return clock_gettime(CLOCK_MONOTONIC, &timer->start) == 0;
#endif
}

static int deadline_reached(const schedule_deadline *timer)
{
    if (timer->seconds == 0.0) return 0;
#ifdef _WIN32
    LARGE_INTEGER now;
    if (!QueryPerformanceCounter(&now)) return -1;
    double elapsed = (double)(now.QuadPart - timer->start.QuadPart) /
                     (double)timer->frequency.QuadPart;
#else
    struct timespec now;
    if (clock_gettime(CLOCK_MONOTONIC, &now) != 0) return -1;
    double elapsed = (double)(now.tv_sec - timer->start.tv_sec) +
                     (double)(now.tv_nsec - timer->start.tv_nsec) * 1e-9;
#endif
    return elapsed >= timer->seconds;
}

static int valid_budget(uint32_t done, uint32_t extra, double seconds)
{
    return done < CASE_STEP_LIMIT && extra != 0 && extra <= CASE_STEP_LIMIT - done &&
           isfinite(seconds) && seconds >= 0.0;
}

static uint32_t chunk_size(uint32_t done, uint32_t limit, uint32_t boundary)
{
    uint32_t remaining = limit - done, to_boundary = boundary - done % boundary;
    return remaining < to_boundary ? remaining : to_boundary;
}

int rf2_qsa_schedule_axis(const rf2_axis_mesh *mesh, const rf2_axis_settings *settings,
                         rf2_axis_state *state, rf2_axis_history *history,
                         const double *sine, const double *cosine,
                         uint32_t display_counter, uint32_t max_steps,
                         uint32_t rounded_stagnation, double total_mass, double max_seconds,
                         rf2_qsa_axis_schedule *out)
{
    if (!state || !out || !sine || !cosine ||
        !valid_budget(state->counter + 1u, max_steps, max_seconds)) return -401;
    schedule_deadline timer;
    if (!start_deadline(&timer, max_seconds)) return -402;
    rf2_qsa_axis_schedule result = {0};
    result.steps = state->counter + 1u;
    result.display_counter = display_counter;
    uint32_t limit = result.steps + max_steps;
    while (result.steps < limit) {
        uint32_t chunk = chunk_size(result.steps, limit, 1000);
        int status = rf2_axisymmetric_advance(mesh, settings, state, history, chunk,
                                              rounded_stagnation, total_mass, &result.metric);
        if (status) return status;
        result.steps += chunk;
        if (result.metric.completion_checked) {
            ++result.boundaries;
            ++result.display_counter;
            int display_due = (result.display_counter & 7u) == 0u;
            if (result.metric.complete) {
                result.stop = RF2_QSA_SCHEDULE_CONVERGED;
                result.terminal_display_pending = display_due;
                break;
            }
            if (display_due) {
                status = rf2_axisymmetric_expand_display(mesh, state, sine, cosine);
                if (status) return status;
                ++result.display_expansions;
            }
            for (int getter = 0; getter < 2; ++getter) {
                status = rf2_axisymmetric_refresh_forces(mesh, settings, state);
                if (status) return status;
            }
        }
        int reached = deadline_reached(&timer);
        if (reached < 0) return -402;
        if (reached) {
            result.stop = RF2_QSA_SCHEDULE_DEADLINE;
            break;
        }
    }
    *out = result;
    return 0;
}

int rf2_qsa_schedule_workspace(rf2_patch_workspace *workspace, uint32_t max_steps,
                              double max_seconds, rf2_qsa_workspace_schedule *out)
{
    rf2_patch_view view;
    if (!out || rf2_patch_get_view(workspace, &view) ||
        view.status[0] < 0 || !valid_budget((uint32_t)view.status[0], max_steps, max_seconds)) return -401;
    if (view.error) return view.error;
    if (view.status[1]) return -304;
    schedule_deadline timer;
    if (!start_deadline(&timer, max_seconds)) return -402;
    rf2_qsa_workspace_schedule result = {0};
    result.steps = (uint32_t)view.status[0];
    uint32_t limit = result.steps + max_steps;
    while (result.steps < limit) {
        uint32_t chunk = chunk_size(result.steps, limit, 100);
        int status = rf2_patch_advance(workspace, (int)chunk);
        if (status) return status;
        status = rf2_patch_get_view(workspace, &view);
        if (status) return status;
        result.steps = (uint32_t)view.status[0];
        result.getter_calls += (uint32_t)view.status[3];
        result.refreshes += (uint32_t)view.status[5];
        result.last_metric_valid = view.status[2];
        if (result.last_metric_valid) {
            ++result.boundaries;
            result.boundary_complete = view.status[1];
            memcpy(result.boundary_metric, view.metric, sizeof result.boundary_metric);
            if (result.boundary_complete) {
                result.stop = RF2_QSA_SCHEDULE_CONVERGED;
                break;
            }
        }
        int reached = deadline_reached(&timer);
        if (reached < 0) return -402;
        if (reached) {
            result.stop = RF2_QSA_SCHEDULE_DEADLINE;
            break;
        }
    }
    *out = result;
    return 0;
}
