#include "rf2_runtime_segments.h"
#include <math.h>

int rf2_rt_segment_validate(const double angles[144], const uint16_t slots[504])
{
    if (!angles || !slots) return -1;
    unsigned char seen[RF2_RUNTIME_SEGMENTS] = {0};
    for (int i = 0; i < 144; ++i) {
        if (!isfinite(angles[i])) return -1;
    }
    for (int i = 0; i < RF2_RUNTIME_SEGMENTS; ++i) {
        if (slots[i] >= RF2_RUNTIME_SEGMENTS || seen[slots[i]]) return -1;
        seen[slots[i]] = 1;
    }
    return 0;
}

int rf2_rt_segments(const float profile[28], const double position[3],
    const double orientation[9], const double angles[144], const uint16_t slots[504],
    double depth, double extension, double endpoints[3024])
{
    if (!profile || !position || !orientation || !angles || !slots || !endpoints ||
        !isfinite(depth) || !isfinite(extension)) return -1;
    const double scale = (extension * extension) * 1e-7 + 1.033;
    if (!isfinite(scale)) return -2;
    double values[7][4];
    for (int i = 0; i < 7; ++i) {
        const double x = profile[4 * i], r = profile[4 * i + 1];
        values[i][0] = x - (double)profile[4 * i + 2] * depth;
        values[i][1] = r - (double)profile[4 * i + 3] * depth;
        values[i][2] = x * scale;
        values[i][3] = r * scale;
    }
    for (int angle = 0; angle < 72; ++angle) {
        const double a = angles[angle * 2], b = angles[angle * 2 + 1];
        double radial[3];
        for (int k = 0; k < 3; ++k) {
            radial[k] = a * orientation[3 * k + 1] + b * orientation[3 * k + 2];
        }
        for (int p = 0; p < 7; ++p) {
            const uint16_t slot = slots[angle * 7 + p];
            if (slot >= RF2_RUNTIME_SEGMENTS) return -1;
            double *point = endpoints + 6 * slot;
            for (int k = 0; k < 3; ++k) {
                const double axial = orientation[3 * k];
                point[k] = (values[p][0] * axial + position[k]) + radial[k] * values[p][1];
                const double end_axial = values[p][2] * axial;
                const double end_radial = radial[k] * values[p][3];
                if (p == 6 && k == 2) {
                    point[3 + k] = end_radial + (position[k] + end_axial);
                } else if (p == 6 && k == 1) {
                    point[3 + k] = end_radial + (end_axial + position[k]);
                } else {
                    point[3 + k] = (end_axial + position[k]) + end_radial;
                }
                if (!isfinite(point[k]) || !isfinite(point[3 + k])) return -2;
            }
        }
    }
    return 0;
}

static int counts_valid(size_t nodes, size_t segments)
{
    return nodes >= 1 && nodes <= RF2_RUNTIME_BVH_NODES &&
        segments >= 1 && segments <= RF2_RUNTIME_SEGMENTS;
}

int rf2_rt_segment_bvh_prepare(const rf2_segment_bvh_node *topology,
    size_t nodes, size_t segments, rf2_segment_bvh_branch *branches)
{
    if (!topology || !branches || !counts_valid(nodes, segments)) return -1;
    unsigned char links[RF2_RUNTIME_BVH_NODES] = {0};
    unsigned char slots[RF2_RUNTIME_SEGMENTS] = {0};
    links[0] = 1;
    size_t covered = 0;
    for (size_t i = 0; i < nodes; ++i) {
        if (!links[i]) return -1;
        const uint32_t count = topology[i].leaf_count;
        const uint32_t tail = topology[i].tail_word;
        rf2_segment_bvh_branch next = {-1, -1, count, tail};
        if (count != 0) {
            if (count > 3 || tail >= segments || count > segments - tail) return -1;
            for (uint32_t slot = tail; slot < tail + count; ++slot) {
                if (slots[slot]) return -1;
                slots[slot] = 1;
                ++covered;
            }
        } else {
            const size_t second = i + tail / 32;
            if (tail < 64 || tail % 32 || second >= nodes ||
                links[i + 1] || links[second]) return -1;
            links[i + 1] = 1;
            links[second] = 1;
            next.first = (int)i + 1;
            next.second = (int)second;
        }
        branches[i] = next;
    }
    return covered == segments ? 0 : -1;
}

int rf2_rt_segment_bvh_refit(const rf2_segment_bvh_branch *branches,
    size_t nodes, const double *endpoints, size_t segments, rf2_segment_bvh_node *out)
{
    if (!branches || !endpoints || !out || !counts_valid(nodes, segments)) return -1;
    for (size_t i = nodes; i-- > 0;) {
        const rf2_segment_bvh_branch *branch = branches + i;
        if (branch->leaf_count) {
            const size_t start = branch->tail_word;
            if (start >= segments || branch->leaf_count > segments - start) return -1;
            const double *points = endpoints + 6 * start;
            const uint32_t npoints = 2 * branch->leaf_count;
            for (int k = 0; k < 3; ++k) {
                double lo = points[k], hi = points[k];
                if (!isfinite(lo)) return -2;
                for (uint32_t p = 1; p < npoints; ++p) {
                    const double value = points[p * 3 + k];
                    if (!isfinite(value)) return -2;
                    if (value < lo) lo = value;
                    if (value > hi) hi = value;
                }
                out[i].low[k] = (float)lo;
                out[i].high[k] = (float)hi;
                if (!isfinite(out[i].low[k]) || !isfinite(out[i].high[k])) return -2;
            }
        } else {
            if (branch->first <= (int)i || branch->second <= branch->first ||
                branch->second >= (int)nodes) return -1;
            const rf2_segment_bvh_node *a = out + branch->first, *b = out + branch->second;
            for (int k = 0; k < 3; ++k) {
                out[i].low[k] = b->low[k] < a->low[k] ? b->low[k] : a->low[k];
                out[i].high[k] = b->high[k] > a->high[k] ? b->high[k] : a->high[k];
            }
        }
        out[i].leaf_count = branch->leaf_count;
        out[i].tail_word = branch->tail_word;
    }
    return 0;
}

static double dot_yxz(const double a[3], const double b[3])
{
    return (a[1] * b[1] + a[0] * b[0]) + a[2] * b[2];
}

int rf2_rt_segment_triangle_prepare(const double vertices[9],
    rf2_segment_triangle *triangle)
{
    if (!vertices || !triangle) return -1;
    for (int i = 0; i < 9; ++i) {
        if (!isfinite(vertices[i])) return -1;
    }
    const double *a = vertices, *b = vertices + 3, *c = vertices + 6;
    double e[3], f[3], g[3];
    for (int i = 0; i < 3; ++i) {
        e[i] = b[i] - a[i];
        f[i] = c[i] - a[i];
        g[i] = c[i] - b[i];
        const double lower_ab = b[i] < a[i] ? b[i] : a[i];
        const double upper_ab = b[i] > a[i] ? b[i] : a[i];
        triangle->low[i] = (float)(c[i] < lower_ab ? c[i] : lower_ab);
        triangle->high[i] = (float)(c[i] > upper_ab ? c[i] : upper_ab);
        if (!isfinite(triangle->low[i]) || !isfinite(triangle->high[i])) return -2;
    }
    double *n = triangle->normal;
    n[0] = f[1] * e[2] - f[2] * e[1];
    n[1] = f[2] * e[0] - f[0] * e[2];
    n[2] = f[0] * e[1] - f[1] * e[0];
    const double square = dot_yxz(n, n);
    if (!isfinite(square) || square == 0.0) return -1;
    const double inverse = 1.0 / sqrt(square);
    triangle->plane = dot_yxz(n, a);
    for (int i = 0; i < 3; ++i) {
        triangle->positive[i] = n[i] > 0.0 ? n[i] : 0.0;
        triangle->negative[i] = n[i] > 0.0 ? 0.0 : n[i];
        triangle->unit[i] = n[i] * inverse;
    }
    double (*q)[3] = triangle->edge_normal;
    q[0][0] = e[1] * n[2] - e[2] * n[1];
    q[0][1] = e[2] * n[0] - e[0] * n[2];
    q[0][2] = e[0] * n[1] - e[1] * n[0];
    q[1][0] = f[2] * n[1] - f[1] * n[2];
    q[1][1] = f[0] * n[2] - f[2] * n[0];
    q[1][2] = f[1] * n[0] - f[0] * n[1];
    q[2][0] = g[1] * n[2] - n[1] * g[2];
    q[2][1] = n[0] * g[2] - g[0] * n[2];
    q[2][2] = g[0] * n[1] - g[1] * n[0];
    triangle->edge_plane[0] = dot_yxz(q[0], a);
    triangle->edge_plane[1] = dot_yxz(q[1], a);
    triangle->edge_plane[2] = dot_yxz(q[2], b);
    if (!isfinite(triangle->plane)) return -2;
    for (int i = 0; i < 3; ++i) {
        if (!isfinite(triangle->edge_plane[i]) || !isfinite(triangle->unit[i])) return -2;
    }
    return 0;
}

static int triangle_intersects_node(const rf2_segment_triangle *triangle,
    const rf2_segment_bvh_node *bounds)
{
    for (int axis = 0; axis < 3; ++axis) {
        if (bounds->low[axis] > triangle->high[axis] ||
            bounds->high[axis] < triangle->low[axis]) return 0;
    }
    if (bounds->leaf_count) return 1;
    const float *lo = bounds->low, *hi = bounds->high;
    const double *p = triangle->positive, *n = triangle->negative;
    const double low = (((((lo[1] * p[1] + lo[0] * p[0]) + lo[2] * p[2])
        + hi[0] * n[0]) + hi[1] * n[1]) + hi[2] * n[2]);
    const double high = (((((lo[1] * n[1] + lo[0] * n[0]) + lo[2] * n[2])
        + hi[0] * p[0]) + hi[1] * p[1]) + hi[2] * p[2]);
    if (!isfinite(low) || !isfinite(high)) return -2;
    return low <= triangle->plane && high >= triangle->plane;
}

static int test_triangle_segment(const rf2_segment_triangle *triangle,
    const double start[3], const double end[3], rf2_segment_candidate *result)
{
    const double *n = triangle->normal;
    const double edot = (end[0] * n[0] + end[1] * n[1]) + end[2] * n[2];
    if (edot > triangle->plane) return 0;
    const double sdot = dot_yxz(start, n);
    if (sdot < triangle->plane) return 0;
    if (!isfinite(sdot) || !isfinite(edot) || sdot == edot) return -2;
    const double t = (sdot - triangle->plane) / (sdot - edot);
    const double point[3] = {(end[0] - start[0]) * t + start[0],
        start[1] + (end[1] - start[1]) * t, start[2] + (end[2] - start[2]) * t};
    for (int i = 0; i < 3; ++i) {
        const double edge = dot_yxz(triangle->edge_normal[i], point) - triangle->edge_plane[i];
        if (!isfinite(edge)) return -2;
        if (edge < 0.0) return 0;
    }
    const double *u = triangle->unit;
    result->depth = ((point[1] - end[1]) * u[1] + u[0] * (point[0] - end[0]))
        + (point[2] - end[2]) * u[2];
    if (!isfinite(result->depth)) return -2;
    for (int i = 0; i < 3; ++i) {
        result->point[i] = point[i];
        result->normal[i] = u[i];
    }
    return 1;
}

int rf2_rt_segment_candidates(const rf2_segment_triangle *triangle,
    const rf2_segment_bvh_branch *branches, const rf2_segment_bvh_node *bounds,
    size_t nodes, const double *endpoints, const uint16_t *pool_indices, size_t segments,
    rf2_segment_candidate *candidates, size_t capacity, size_t *written)
{
    if (!triangle || !branches || !bounds || !endpoints || !pool_indices || !candidates ||
        !written || !counts_valid(nodes, segments)) return -1;
    int stack[RF2_RUNTIME_BVH_NODES] = {0};
    size_t pending = 1, count = 0;
    while (pending) {
        const int node = stack[--pending];
        const rf2_segment_bvh_branch *branch = branches + node;
        const int intersects = triangle_intersects_node(triangle, bounds + node);
        if (intersects < 0) return intersects;
        if (!intersects) continue;
        if (branch->leaf_count) {
            const size_t lo = branch->tail_word;
            if (lo >= segments || branch->leaf_count > segments - lo) return -1;
            for (size_t slot = lo; slot < lo + branch->leaf_count; ++slot) {
                const double *xyz = endpoints + 6 * slot;
                rf2_segment_candidate candidate = {0};
                const int hit = test_triangle_segment(triangle, xyz, xyz + 3, &candidate);
                if (hit < 0) return hit;
                if (hit) {
                    if (count == capacity) return -1;
                    candidate.pool_index = pool_indices[slot];
                    candidates[count++] = candidate;
                }
            }
        } else {
            if (branch->first <= node || branch->second <= branch->first ||
                branch->second >= (int)nodes || pending + 2 > RF2_RUNTIME_BVH_NODES) return -1;
            stack[pending++] = branch->second;
            stack[pending++] = branch->first;
        }
    }
    *written = count;
    return 0;
}
