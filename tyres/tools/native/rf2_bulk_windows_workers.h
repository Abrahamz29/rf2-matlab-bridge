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
#include <stdatomic.h>

/* Each lane has one producer and one consumer. A short wait can finish
   entirely in user space. A thread commits to an event wait with a CAS;
   its peer signals exactly once if it observes that committed state. */
enum { RF2_IDLE, RF2_PARKED, RF2_READY, RF2_JOINING };
#define RF2_SPINS 512

typedef struct {
    HANDLE wake, done, thread;
    rf2_bulk_workers *owner;
    uint32_t begin, end;
    int status;
    atomic_uint phase;
    unsigned char padding[64];
} rf2_bulk_lane;

struct rf2_bulk_workers {
    rf2_bulk_job job;
    unsigned mxcsr, lanes, stopping;
    int unusable;
    uint8_t *topology_stamps;
    const void *section_job;
    int (*section_range)(const void *, uint32_t, uint32_t);
    rf2_bulk_lane workers[RF2_PATCH_MAX_WORKER_LANES - 1];
};

#if defined(__GNUC__) && defined(__x86_64__) && !defined(RF2_BULK_DISABLE_AVX2)
#include <immintrin.h>
#define RF2_BULK_AVX2 __attribute__((target("avx2,no-fma")))
typedef double rf2_four_cells __attribute__((vector_size(32)));

static inline RF2_BULK_AVX2 rf2_four_cells rf2_load_cell_field(const double *field, size_t stride)
{
    return _mm256_setr_pd(field[0], field[stride], field[2 * stride], field[3 * stride]);
}

/* The four SIMD lanes are disjoint cells of one verified color. Each lane
   visits all ten tetrahedra in scalar order. Rotation refresh uses the scalar
   kernel because it also updates the cell's rotation records. */
static RF2_BULK_AVX2 int rf2_bulk_four(const rf2_bulk_job *job, uint32_t first)
{
    const uint32_t *indices = job->indices + (size_t)first * 8;
    rf2_four_cells position[8][3], force[8][3];
    for (int vertex = 0; vertex < 8; ++vertex) {
        const uint32_t *ix = indices + vertex;
        for (int axis = 0; axis < 3; ++axis) {
            position[vertex][axis] = _mm256_setr_pd(
                job->positions[3 * ix[0] + axis], job->positions[3 * ix[8] + axis],
                job->positions[3 * ix[16] + axis], job->positions[3 * ix[24] + axis]);
            force[vertex][axis] = _mm256_setr_pd(
                job->out[3 * ix[0] + axis], job->out[3 * ix[8] + axis],
                job->out[3 * ix[16] + axis], job->out[3 * ix[24] + axis]);
        }
    }

    for (int tetra = 0; tetra < 10; ++tetra) {
        const double *record = job->records + (size_t)first * 230 + 23 * tetra;
        const double *prepared = job->prepared + (size_t)first * RF2_HEX_PREPARED_CELL
                                 + tetra * RF2_HEX_PREPARED_TET;
        const int *vertices = tet[tetra];
        rf2_four_cells center[3], rotation[9], gradient[4][3], displacement[4][3], strain[3][3];
        for (int a = 0; a < 3; ++a) {
            center[a] = ((position[vertices[0]][a] + position[vertices[1]][a])
                        + position[vertices[2]][a] + position[vertices[3]][a]) * .25;
            for (int b = 0; b < 3; ++b)
                rotation[3*a+b] = rf2_load_cell_field(record + 3*a+b, 230);
        }
        for (int i = 0; i < 4; ++i) {
            const int v = vertices[i];
            rf2_four_cells x = position[v][0] - center[0], y = position[v][1] - center[1];
            rf2_four_cells z = position[v][2] - center[2];
            for (int a = 0; a < 3; ++a) {
                gradient[i][a] = rf2_load_cell_field(record + 9 + 3*i+a, 230);
                rf2_four_cells offset = rf2_load_cell_field(prepared + 3*i+a, RF2_HEX_PREPARED_CELL);
                displacement[i][a] = (rotation[a]*x + rotation[3+a]*y + rotation[6+a]*z) - offset;
            }
        }
        for (int a = 0; a < 3; ++a) {
            for (int b = 0; b < 3; ++b) {
                rf2_four_cells value = displacement[0][a] * gradient[0][b];
                for (int i = 1; i < 4; ++i) value += gradient[i][b] * displacement[i][a];
                strain[a][b] = value;
            }
        }

        rf2_four_cells mu = rf2_load_cell_field(record + 22, 230);
        rf2_four_cells twice_mu = rf2_load_cell_field(prepared + 12, RF2_HEX_PREPARED_CELL);
        rf2_four_cells trace = ((strain[1][1] + strain[0][0]) + strain[2][2])
                               * rf2_load_cell_field(record + 21, 230);
        rf2_four_cells xx = twice_mu*strain[0][0]+trace, yy = twice_mu*strain[1][1]+trace;
        rf2_four_cells zz = twice_mu*strain[2][2]+trace, xy = mu*(strain[1][0]+strain[0][1]);
        rf2_four_cells yz = mu*(strain[2][1]+strain[1][2]), xz = mu*(strain[0][2]+strain[2][0]);
        for (int i = 0; i < 4; ++i) {
            const int v = vertices[i];
            rf2_four_cells gx = gradient[i][0], gy = gradient[i][1], gz = gradient[i][2];
            rf2_four_cells x = gy*xy + gx*xx + gz*xz, y = xy*gx + yy*gy + yz*gz;
            rf2_four_cells z = yz*gy + zz*gz + xz*gx;
            rf2_four_cells fx = i < 2 ? y*rotation[1] + x*rotation[0] : x*rotation[0] + y*rotation[1];
            rf2_four_cells fz = i < 2 ? y*rotation[7] + x*rotation[6] : x*rotation[6] + y*rotation[7];
            force[v][0] = (fx + z*rotation[2]) + force[v][0];
            force[v][1] = (x*rotation[3] + y*rotation[4] + z*rotation[5]) + force[v][1];
            force[v][2] = (fz + z*rotation[8]) + force[v][2];
        }
    }

    /* Match rf2_bulk_cell on failure: publish each completed cell only after
       checking every component of that cell. */
    for (int lane = 0; lane < 4; ++lane) {
        for (int v = 0; v < 8; ++v)
            for (int axis = 0; axis < 3; ++axis)
                if (!isfinite(force[v][axis][lane])) return -9;
        for (int v = 0; v < 8; ++v)
            for (int axis = 0; axis < 3; ++axis)
                job->out[3 * indices[8*lane+v] + axis] = force[v][axis][lane];
    }
    return 0;
}
#endif

static int rf2_bulk_range(const rf2_bulk_job *job, uint32_t begin, uint32_t end)
{
#ifdef RF2_BULK_AVX2
    /* GCC's x86 CPU dispatcher also checks OSXSAVE and the XMM/YMM XCR0 bits.
       Build with -DRF2_BULK_DISABLE_AVX2 to exercise the baseline on AVX2 hosts. */
    if (!job->refresh && job->prepared && __builtin_cpu_supports("avx2")) {
        for (; end - begin >= 4; begin += 4) {
            int error = rf2_bulk_four(job, begin);
            if (error) return error;
        }
    }
#endif
    for (uint32_t cell = begin; cell < end; ++cell) {
        int status = rf2_bulk_cell(job, cell);
        if (status) return status;
    }
    return 0;
}

static int rf2_worker_range(rf2_bulk_workers *team, uint32_t begin, uint32_t end)
{
    if (team->section_range) return team->section_range(team->section_job, begin, end);
    return rf2_bulk_range(&team->job, begin, end);
}

static int rf2_lane_start(rf2_bulk_lane *worker)
{
    unsigned prior = atomic_exchange(&worker->phase, RF2_READY);
    return prior != RF2_PARKED || SetEvent(worker->wake);
}

static int rf2_lane_join(rf2_bulk_lane *worker)
{
    for (unsigned i = 0; i < RF2_SPINS; ++i) {
        if (atomic_load(&worker->phase) != RF2_READY) return 1;
        YieldProcessor();
    }
    unsigned expected = RF2_READY;
    if (!atomic_compare_exchange_strong(&worker->phase, &expected, RF2_JOINING)) return 1;
    HANDLE finished[] = {worker->done, worker->thread};
    return WaitForMultipleObjects(2, finished, FALSE, INFINITE) == WAIT_OBJECT_0;
}

static DWORD WINAPI rf2_bulk_worker_main(LPVOID context)
{
    rf2_bulk_lane *worker = context;
    rf2_bulk_workers *team = worker->owner;
    for (;;) {
        for (unsigned i = 0; i < RF2_SPINS; ++i) {
            if (atomic_load(&worker->phase) != RF2_IDLE) break;
            YieldProcessor();
        }
        unsigned expected = RF2_IDLE;
        if (atomic_compare_exchange_strong(&worker->phase, &expected, RF2_PARKED) &&
            WaitForSingleObject(worker->wake, INFINITE) != WAIT_OBJECT_0) return 1;
        if (team->stopping) return 0;
        _mm_setcsr(team->mxcsr);
        worker->status = rf2_worker_range(team, worker->begin, worker->end);
        if (atomic_exchange(&worker->phase, RF2_IDLE) == RF2_JOINING &&
            !SetEvent(worker->done)) return 1;
    }
}

static void rf2_bulk_workers_destroy(rf2_bulk_workers *team)
{
    if (!team) return;
    team->stopping = 1;
    for (unsigned lane = 0; lane + 1 < team->lanes; ++lane) {
        rf2_bulk_lane *worker = &team->workers[lane];
        if (worker->thread) {
            atomic_store(&worker->phase, RF2_READY);
            SetEvent(worker->wake);
        }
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
        atomic_init(&worker->phase, RF2_IDLE);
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

static int rf2_worker_dispatch(rf2_bulk_workers *team, uint32_t begin, uint32_t count)
{
    const unsigned lanes = team->lanes;
    unsigned sent = 0;
    for (unsigned lane = 1; lane < lanes; ++lane) {
        rf2_bulk_lane *worker = &team->workers[lane - 1];
        worker->begin = begin + (uint32_t)(((uint64_t)count * lane) / lanes);
        worker->end = begin + (uint32_t)(((uint64_t)count * (lane + 1)) / lanes);
        if (!rf2_lane_start(worker)) break;
        ++sent;
    }
    int status = rf2_worker_range(team, begin, begin + count / lanes);
    if (sent != lanes - 1) team->unusable = 1;
    for (unsigned lane = 0; lane < sent; ++lane) {
        if (!rf2_lane_join(&team->workers[lane])) team->unusable = 1;
    }
    if (team->unusable) return -307;
    if (status) return status;
    for (unsigned lane = 0; lane < sent; ++lane) {
        status = team->workers[lane].status;
        if (status) return status;
    }
    return 0;
}

static int rf2_bulk_parallel(rf2_bulk_workers *team, const rf2_bulk_job *job,
                             const uint32_t *ends)
{
    team->section_range = NULL;
    team->job = *job;
    team->mxcsr = _mm_getcsr();
    uint32_t begin = 0;
    for (unsigned color = 0; color < 8; ++color) {
        const uint32_t end = ends[color], count = end - begin;
        if (!count) continue;
        int status = rf2_worker_dispatch(team, begin, count);
        if (status) return status;
        begin = end;
    }
    return 0;
}
#endif
