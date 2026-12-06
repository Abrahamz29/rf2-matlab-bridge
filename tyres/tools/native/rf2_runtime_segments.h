#ifndef RF2_RUNTIME_SEGMENTS_H
#define RF2_RUNTIME_SEGMENTS_H

#include "rf2_runtime_core.h"

#ifdef __cplusplus
extern "C" {
#endif

#define RF2_RUNTIME_SEGMENTS 504
#define RF2_RUNTIME_BVH_NODES 1007

typedef struct {
    float low[3], high[3];
    uint32_t leaf_count, tail_word;
} rf2_segment_bvh_node;

typedef struct {
    int first, second;
    uint32_t leaf_count, tail_word;
} rf2_segment_bvh_branch;

typedef struct {
    float low[3], high[3];
    double normal[3], positive[3], negative[3], plane;
    double edge_normal[3][3], edge_plane[3], unit[3];
} rf2_segment_triangle;

typedef struct {
    double depth, point[3], normal[3];
    uint16_t pool_index;
} rf2_segment_candidate;

RF2_RT_API int rf2_rt_segment_validate(const double angles[144], const uint16_t slots[504]);

/* xyz endpoints in native slot order, six doubles per slot. The immutable
 * angle table and permutation must first pass rf2_rt_segment_validate. */
RF2_RT_API int rf2_rt_segments(const float profile[28], const double position[3],
    const double orientation[9], const double angles[144], const uint16_t slots[504],
    double depth, double extension, double endpoints[3024]);

/* Validate the full tree once. The produced branches are immutable and can
 * be reused with any frame's complete endpoint array. */
RF2_RT_API int rf2_rt_segment_bvh_prepare(const rf2_segment_bvh_node *topology,
    size_t nodes, size_t segments, rf2_segment_bvh_branch *branches);
RF2_RT_API int rf2_rt_segment_bvh_refit(const rf2_segment_bvh_branch *branches,
    size_t nodes, const double *endpoints, size_t segments, rf2_segment_bvh_node *out);

RF2_RT_API int rf2_rt_segment_triangle_prepare(const double vertices[9],
    rf2_segment_triangle *triangle);
RF2_RT_API int rf2_rt_segment_candidates(const rf2_segment_triangle *triangle,
    const rf2_segment_bvh_branch *branches, const rf2_segment_bvh_node *bounds,
    size_t nodes, const double *endpoints, const uint16_t *pool_indices, size_t segments,
    rf2_segment_candidate *candidates, size_t capacity, size_t *written);

#ifdef __cplusplus
}
#endif
#endif
