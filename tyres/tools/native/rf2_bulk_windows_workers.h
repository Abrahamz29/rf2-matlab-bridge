/* Resident Windows worker team used by the Patch workspace translation unit.
   The caller owns an idle team or executes one complete pass at a time. */
#ifndef RF2_BULK_WINDOWS_WORKERS_H
#define RF2_BULK_WINDOWS_WORKERS_H
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#include <stdlib.h>
#include <string.h>

typedef struct {
    HANDLE wake, done, thread;
    rf2_bulk_workers *owner;
    uint32_t begin, end;
    int status;
} rf2_bulk_lane;

struct rf2_bulk_workers {
    rf2_bulk_job job;
    unsigned mxcsr, lanes, stopping;
    int unusable;
    uint8_t *topology_stamps;
    rf2_bulk_lane workers[RF2_PATCH_MAX_WORKER_LANES - 1];
};

static int rf2_bulk_range(const rf2_bulk_job *job, uint32_t begin, uint32_t end)
{
    for (uint32_t cell = begin; cell < end; ++cell) {
        int status = rf2_bulk_cell(job, cell);
        if (status) return status;
    }
    return 0;
}

static DWORD WINAPI rf2_bulk_worker_main(LPVOID context)
{
    rf2_bulk_lane *worker = context;
    rf2_bulk_workers *team = worker->owner;
    for (;;) {
        if (WaitForSingleObject(worker->wake, INFINITE) != WAIT_OBJECT_0) return 1;
        if (team->stopping) return 0;
        _mm_setcsr(team->mxcsr);
        worker->status = rf2_bulk_range(&team->job, worker->begin, worker->end);
        if (!SetEvent(worker->done)) return 1;
    }
}

static void rf2_bulk_workers_destroy(rf2_bulk_workers *team)
{
    if (!team) return;
    team->stopping = 1;
    for (unsigned lane = 0; lane + 1 < team->lanes; ++lane) {
        rf2_bulk_lane *worker = &team->workers[lane];
        if (worker->thread) SetEvent(worker->wake);
    }
    for (unsigned lane = 0; lane + 1 < team->lanes; ++lane) {
        rf2_bulk_lane *worker = &team->workers[lane];
        if (worker->thread) {
            WaitForSingleObject(worker->thread, INFINITE);
            CloseHandle(worker->thread);
        }
        if (worker->wake) CloseHandle(worker->wake);
        if (worker->done) CloseHandle(worker->done);
    }
    free(team->topology_stamps);
    free(team);
}

static int rf2_bulk_disjoint(uint8_t *seen, uint32_t node_count, uint32_t cell_count,
                             const uint32_t *indices, const uint32_t *ends)
{
    memset(seen, 0, (size_t)node_count);
    uint32_t begin = 0;
    int valid = 1;
    for (unsigned color = 0; color < 8; ++color) {
        const uint32_t end = ends[color];
        if (end < begin || end > cell_count) { valid = 0; break; }
        for (size_t i = (size_t)begin * 8; i < (size_t)end * 8; ++i) {
            const uint32_t vertex = indices[i];
            if (vertex >= node_count || seen[vertex] == color + 1) {
                valid = 0;
                break;
            }
            seen[vertex] = (uint8_t)(color + 1);
        }
        if (!valid) break;
        begin = end;
    }
    return valid && begin == cell_count;
}

static int rf2_bulk_workers_create(unsigned lanes, uint32_t capacity,
    uint32_t node_count, uint32_t cell_count, const uint32_t *indices, const uint32_t *ends,
    rf2_bulk_workers **out)
{
    *out = NULL;
    rf2_bulk_workers *team = calloc(1, sizeof *team);
    if (!team) return -302;
    team->topology_stamps = malloc((size_t)capacity);
    if (!team->topology_stamps) {
        rf2_bulk_workers_destroy(team);
        return -302;
    }
    if (!rf2_bulk_disjoint(team->topology_stamps, node_count, cell_count, indices, ends)) {
        rf2_bulk_workers_destroy(team);
        return -308;
    }
    team->lanes = lanes;
    for (unsigned lane = 0; lane + 1 < lanes; ++lane) {
        rf2_bulk_lane *worker = &team->workers[lane];
        worker->owner = team;
        worker->wake = CreateEventW(NULL, FALSE, FALSE, NULL);
        worker->done = CreateEventW(NULL, FALSE, FALSE, NULL);
        if (worker->wake && worker->done) {
            worker->thread = CreateThread(NULL, 0, rf2_bulk_worker_main, worker, 0, NULL);
        }
        if (!worker->thread) {
            rf2_bulk_workers_destroy(team);
            return -302;
        }
    }
    *out = team;
    return 0;
}

static int rf2_bulk_parallel(rf2_bulk_workers *team, const rf2_bulk_job *job,
                             const uint32_t *ends)
{
    const unsigned lanes = team->lanes;
    team->job = *job;
    team->mxcsr = _mm_getcsr();
    uint32_t begin = 0;
    for (unsigned color = 0; color < 8; ++color) {
        const uint32_t end = ends[color], count = end - begin;
        if (!count) continue;
        unsigned sent = 0;
        for (unsigned lane = 1; lane < lanes; ++lane) {
            rf2_bulk_lane *worker = &team->workers[lane - 1];
            worker->begin = begin + (uint32_t)(((uint64_t)count * lane) / lanes);
            worker->end = begin + (uint32_t)(((uint64_t)count * (lane + 1)) / lanes);
            if (!SetEvent(worker->wake)) break;
            ++sent;
        }
        int status = rf2_bulk_range(job, begin, begin + count / lanes);
        if (sent != lanes - 1) team->unusable = 1;
        for (unsigned lane = 0; lane < sent; ++lane) {
            const rf2_bulk_lane *worker = &team->workers[lane];
            HANDLE finished[] = {worker->done, worker->thread};
            if (WaitForMultipleObjects(2, finished, FALSE, INFINITE) != WAIT_OBJECT_0) {
                team->unusable = 1;
            }
        }
        if (team->unusable) return -307;
        if (status) return status;
        for (unsigned lane = 0; lane < sent; ++lane) {
            status = team->workers[lane].status;
            if (status) return status;
        }
        begin = end;
    }
    return 0;
}
#endif
