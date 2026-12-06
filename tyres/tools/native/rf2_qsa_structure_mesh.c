/* Isolated strict-x64 sidecar. Include the checked bulk implementation to use
   the very same tetrahedron numbering and corotational matrix constructor. */
#include "rf2_bulk_batch.c"
#include <limits.h>

enum { POSITIONS, MATERIAL, INDICES, REFERENCE, SCALES, MAPS, RECORDS, ENDS, BUFFER_COUNT };
typedef struct { void *data; size_t bytes; } rf2_mesh_buffer;

static int inverse_map(const double points[4][3], double *map)
{
    double matrix[4][7];
    for (int i = 0; i < 4; ++i) {
        for (int j = 0; j < 4; ++j) matrix[i][j] = i < 3 ? points[j][i] : 1.;
        for (int j = 0; j < 3; ++j) matrix[i][4+j] = (double)(i == j);
    }
    for (int k = 0; k < 4; ++k) {
        int pivot = k;
        for (int row = k+1; row < 4; ++row)
            if (fabs(matrix[pivot][k]) < fabs(matrix[row][k])) pivot = row;
        if (pivot != k) {
            for (int j = k; j < 7; ++j) {
                double tmp = matrix[k][j];
                matrix[k][j] = matrix[pivot][j];
                matrix[pivot][j] = tmp;
            }
        }
        if (matrix[k][k] == 0. || !isfinite(matrix[k][k])) return -3;
        double inv = 1. / matrix[k][k];
        for (int j = k+1; j < 7; ++j) matrix[k][j] *= inv;
        for (int row = 0; row < 4; ++row) {
            if (row == k) continue;
            double coefficient = matrix[row][k];
            for (int j = k+1; j < 7; ++j) matrix[row][j] -= matrix[k][j] * coefficient;
        }
    }
    for (int j = 0; j < 4; ++j)
        for (int k = 0; k < 3; ++k) map[3*j+k] = matrix[j][4+k];
    return 0;
}

/* Preserve qsa_bulk.initialize_hex addition order and its signed volume. */
static int tetrahedron(const double *hex, const int *corners, double young,
                       double nu, double scale, double *map, double *record)
{
    double local[4][3], edge[3][3];
    for (int j = 0; j < 3; ++j) {
        double centre = (hex[3*corners[3]+j] + (hex[3*corners[2]+j] +
                        (hex[3*corners[1]+j] + hex[3*corners[0]+j]))) * .25;
        for (int i = 0; i < 4; ++i) local[i][j] = (hex[3*corners[i]+j] - centre) * scale;
        for (int i = 0; i < 3; ++i) edge[i][j] = hex[3*corners[i+1]+j] - hex[3*corners[0]+j];
    }
    if (inverse_map(local, map) || rotation(hex, corners, map, record)) return -3;
    for (int i = 0; i < 4; ++i) {
        const double *u = local[3-i], *a = local[(2+i)%4], *b = local[(5-i)%4];
        double x=u[0], y=u[1], z=u[2], ax=a[0], ay=a[1], az=a[2], bx=b[0], by=b[1], bz=b[2];
        record[9+3*i]  = ((((y*az-ay*z)+by*z)-bz*y)+bz*ay)-by*az;
        record[10+3*i] = ((((ax*z-x*az)+bz*x)-bx*z)+bx*az)-ax*bz;
        record[11+3*i] = ((((x*ay-ax*y)+bx*y)-x*by)+ax*by)-bx*ay;
    }
    const double *a = edge[0], *b = edge[1], *c = edge[2];
    double volume = (c[1]*(a[2]*b[0]-b[2]*a[0]) + (a[1]*b[2]-a[2]*b[1])*c[0] +
                     c[2]*(b[1]*a[0]-a[1]*b[0])) * 6.;
    if (volume == 0. || !isfinite(volume)) return -4;
    double factor = -1. / volume;
    record[21] = ((young*nu)/((1.-nu*2.)*(nu+1.))) * factor;
    record[22] = (young/((nu+1.)*2.)) * factor;
    for (int i = 0; i < 23; ++i) if (!isfinite(record[i])) return -5;
    for (int i = 0; i < 12; ++i) if (!isfinite(map[i])) return -5;
    return 0;
}

/* A caller discards every output on error. Exact byte capacities and disjoint
   extent checks complete before any input is read or any output is written. */
__declspec(dllexport) int rf2_qsa_structure_mesh_v1(int n, int layers, int sections,
                                  const rf2_mesh_buffer *buffers, size_t count)
{
    if (!buffers || count != BUFFER_COUNT || n < 2 || layers < 2 || sections < 4 ||
        sections % 2 || n > INT_MAX/layers || n*layers > INT_MAX/sections) return -1;
    size_t nodes = (size_t)n * layers * sections;
    size_t cells = (size_t)(n-1) * (layers-1) * sections;
    if (cells > SIZE_MAX / (230*sizeof(double)) || nodes > SIZE_MAX / (3*sizeof(double))) return -1;
    size_t sizes[BUFFER_COUNT] = {nodes*3*sizeof(double), (size_t)(n-1)*3*sizeof(double),
        cells*8*sizeof(uint32_t), cells*24*sizeof(double), cells*sizeof(double),
        cells*120*sizeof(double), cells*230*sizeof(double), 8*sizeof(uint32_t)};
    uintptr_t begin[BUFFER_COUNT], end[BUFFER_COUNT];
    for (int i = 0; i < BUFFER_COUNT; ++i) {
        begin[i] = (uintptr_t)buffers[i].data;
        size_t align = i == INDICES || i == ENDS ? _Alignof(uint32_t) : _Alignof(double);
        if (!begin[i] || begin[i]%align || buffers[i].bytes != sizes[i] || begin[i] > UINTPTR_MAX-sizes[i]) return -1;
        end[i] = begin[i] + sizes[i];
        for (int j = 0; j < i; ++j)
            if (begin[i] < end[j] && begin[j] < end[i]) return -1;
    }
    const double *positions = buffers[POSITIONS].data, *material = buffers[MATERIAL].data;
    uint32_t *indices = buffers[INDICES].data, *ends = buffers[ENDS].data;
    double *ref = buffers[REFERENCE].data, *scales = buffers[SCALES].data;
    double *maps = buffers[MAPS].data, *records = buffers[RECORDS].data;
    for (size_t i = 0; i < 3*nodes; ++i) if (!isfinite(positions[i])) return -2;
    for (int i = 0; i < n-1; ++i) {
        const double *m = material + 3*(size_t)i;
        if (!isfinite(m[0]) || !isfinite(m[1]) || !isfinite(m[2]) ||
            !(m[0] > 0. && m[1] > -1. && m[1] < .5 && m[2] > 0.)) return -2;
    }
    size_t cell = 0;
    for (int group = 0; group < 8; ++group) {
        for (int s = (group>>2)&1; s < sections; s+=2) {
            for (int l = (group>>1)&1; l < layers-1; l+=2) {
                for (int p = group&1; p < n-1; p+=2) {
                    const double *m = material + 3*(size_t)p;
                    double *hex = ref + 24*cell;
                    scales[cell] = m[2];
                    for (int corner = 0; corner < 8; ++corner) {
                        size_t node = (((s+corner/4)%sections)*layers + l+(corner/2)%2)*n + p+corner%2;
                        indices[8*cell+corner] = (uint32_t)node;
                        for (int j = 0; j < 3; ++j) hex[3*corner+j] = positions[3*node+j];
                    }
                    for (int t = 0; t < 10; ++t) {
                        size_t index = 10*cell+t;
                        int rc = tetrahedron(hex, tet[t], m[0]*.5, m[1], m[2], maps+12*index, records+23*index);
                        if (rc) return rc;
                    }
                    ++cell;
                }
            }
        }
        ends[group] = (uint32_t)cell;
    }
    return cell == cells ? 0 : -1;
}
