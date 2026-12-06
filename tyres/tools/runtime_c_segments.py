"""Resident R1 segment data and BVH refitting through the shared C core."""
from __future__ import annotations

import ctypes as ct
from itertools import chain
import struct

from tyres.reconstruction.runtime_collision_admission import CollisionCandidate
from tyres.reconstruction.runtime_triangle_bvh import BvhNode

D = ct.c_double
F = ct.c_float
U16 = ct.c_uint16
U32 = ct.c_uint32
I = ct.c_int
COUNT = 504


class Node(ct.Structure):
    _fields_ = [('low', F * 3), ('high', F * 3), ('leaf_count', U32), ('tail_word', U32)]


class Branch(ct.Structure):
    _fields_ = [('first', I), ('second', I), ('leaf_count', U32), ('tail_word', U32)]


class Triangle(ct.Structure):
    _fields_ = [('low', F * 3), ('high', F * 3), ('normal', D * 3),
                ('positive', D * 3), ('negative', D * 3), ('plane', D),
                ('edge_normal', (D * 3) * 3), ('edge_plane', D * 3), ('unit', D * 3)]


class Candidate(ct.Structure):
    _fields_ = [('depth', D), ('point', D * 3), ('normal', D * 3), ('pool_index', U16)]


class CSegments:
    source_files = ('rf2_runtime_segments.c', 'rf2_runtime_segments.h')

    def __init__(self, library, scene):
        validate = library.rf2_rt_segment_validate
        validate.argtypes = [ct.POINTER(D), ct.POINTER(U16)]
        validate.restype = I
        prepare = library.rf2_rt_segment_bvh_prepare
        prepare.argtypes = [ct.POINTER(Node), ct.c_size_t, ct.c_size_t, ct.POINTER(Branch)]
        prepare.restype = I
        self.produce = library.rf2_rt_segments
        self.produce.argtypes = [ct.POINTER(F), ct.POINTER(D), ct.POINTER(D),
            ct.POINTER(D), ct.POINTER(U16), D, D, ct.POINTER(D)]
        self.produce.restype = I
        self.refit = library.rf2_rt_segment_bvh_refit
        self.refit.argtypes = [ct.POINTER(Branch), ct.c_size_t, ct.POINTER(D),
            ct.c_size_t, ct.POINTER(Node)]
        self.refit.restype = I

        if (len(scene.angles) != 72 or any(len(pair) != 2 for pair in scene.angles)
                or len(scene.source_to_slot) != COUNT
                or any(type(slot) is not int or not 0 <= slot < COUNT for slot in scene.source_to_slot)):
            raise ValueError('Expected the R1 angle table and slot permutation')
        self.angles = (D * 144)(*chain.from_iterable(scene.angles))
        self.slots = (U16 * COUNT)(*scene.source_to_slot)
        if validate(self.angles, self.slots):
            raise ValueError('Invalid native segment table')
        self.node_count = len(scene.bvh_nodes)
        if not 1 <= self.node_count <= 1007:
            raise ValueError('Invalid native BVH node count')
        nodes = (Node * self.node_count)(*(Node(
            (F * 3)(*node.low), (F * 3)(*node.high), node.leaf_count, node.tail_word)
            for node in scene.bvh_nodes))
        self.branches = (Branch * self.node_count)()
        if prepare(nodes, self.node_count, COUNT, self.branches):
            raise ValueError('Invalid native BVH topology')
        self.endpoints = (D * (COUNT * 6))()
        self.nodes = (Node * self.node_count)()
        self.depth = scene.bristle_depth
        self.calls = 0

    def update(self, profiles, position, orientation, extension):
        if (len(profiles) != 7 or any(len(profile) != 4 for profile in profiles)
                or len(position) != 3 or len(orientation) != 9):
            raise ValueError('Expected seven float4 profiles and an R1 ring frame')
        if self.produce((F * 28)(*chain.from_iterable(profiles)), (D * 3)(*position),
                        (D * 9)(*orientation), self.angles, self.slots,
                        self.depth, extension, self.endpoints):
            raise ValueError('Native segment production rejected the frame')
        if self.refit(self.branches, self.node_count, self.endpoints, COUNT, self.nodes):
            raise ValueError('Native BVH refit rejected the endpoints')
        self.calls += 1

    def frame(self, profiles, position, orientation, extension):
        self.update(profiles, position, orientation, extension)
        segments = tuple((row[:3], row[3:]) for row in struct.iter_unpack('<6d', self.endpoints))
        tree = tuple(BvhNode(row[:3], row[3:6], row[6], row[7])
                     for row in struct.iter_unpack('<6fII', self.nodes))
        return segments, tree


class CSegmentCollision(CSegments):
    def __init__(self, library, scene):
        super().__init__(library, scene)
        prepare = library.rf2_rt_segment_triangle_prepare
        prepare.argtypes = [ct.POINTER(D), ct.POINTER(Triangle)]
        prepare.restype = I
        self.query = library.rf2_rt_segment_candidates
        self.query.argtypes = [ct.POINTER(Triangle), ct.POINTER(Branch), ct.POINTER(Node),
            ct.c_size_t, ct.POINTER(D), ct.POINTER(U16), ct.c_size_t,
            ct.POINTER(Candidate), ct.c_size_t, ct.POINTER(ct.c_size_t)]
        self.query.restype = I
        self.triangles = []
        for vertices, primitive in scene.triangles:
            if len(vertices) != 3 or any(len(vertex) != 3 for vertex in vertices):
                raise ValueError('Expected three XYZ vertices per collision triangle')
            triangle = Triangle()
            if prepare((D * 9)(*chain.from_iterable(vertices)), ct.byref(triangle)):
                raise ValueError('Native collision triangle preparation failed')
            self.triangles.append((triangle, primitive))
        if (len(scene.pool_ids) != COUNT
                or any(type(slot) is not int or not 0 <= slot < COUNT for slot in scene.pool_ids)):
            raise ValueError('Expected a bounded collision pool ID for each segment')
        self.pool_ids = (U16 * COUNT)(*scene.pool_ids)
        self.candidates = (Candidate * COUNT)()
        self.triangle_queries = 0

    def frame_candidates(self, profiles, position, orientation, extension):
        self.update(profiles, position, orientation, extension)
        produced, counts = [], []
        for count, primitive in self.triangle_candidates():
            counts.append(count)
            produced.extend(CollisionCandidate(row.pool_index, row.depth,
                tuple(row.point), tuple(row.normal), primitive) for row in self.candidates[:count])
        return produced, counts

    def triangle_candidates(self):
        """Yield counts and primitives for the candidates in the current buffer."""
        for triangle, primitive in self.triangles:
            count = ct.c_size_t()
            if self.query(ct.byref(triangle), self.branches, self.nodes, self.node_count,
                          self.endpoints, self.pool_ids, COUNT, self.candidates, COUNT, ct.byref(count)):
                raise ValueError('Native collision traversal rejected the frame')
            self.triangle_queries += 1
            yield count.value, primitive


class CCollisionPool(CSegmentCollision):
    source_files = (*CSegmentCollision.source_files,
                    'rf2_runtime_collision_pool.c', 'rf2_runtime_collision_pool.h')

    def __init__(self, library, scene):
        super().__init__(library, scene)
        self.pool_size = COUNT * 0x108
        self.pool_type = ct.c_uint8 * self.pool_size
        self.active_slots = (U16 * COUNT)()
        self.prune = library.rf2_rt_collision_prune
        self.admit = library.rf2_rt_collision_admit
        args = [ct.POINTER(ct.c_uint8), ct.c_size_t, ct.POINTER(U16), ct.POINTER(ct.c_size_t)]
        self.prune.argtypes = args
        self.prune.restype = I
        self.admit.argtypes = [*args, ct.POINTER(Candidate), ct.c_size_t, ct.c_uint64]
        self.admit.restype = I
        self.pool_updates = 0

    def frame_pool(self, profiles, position, orientation, extension, pool, active):
        if (len(pool) != self.pool_size or len(active) > COUNT
                or any(type(slot) is not int or not 0 <= slot < COUNT for slot in active)):
            raise ValueError('Expected the R1 contact pool and valid active slots')
        self.update(profiles, position, orientation, extension)
        state = self.pool_type.from_buffer_copy(pool)
        self.active_slots[:len(active)] = active
        count = ct.c_size_t(len(active))
        shared = (state, COUNT, self.active_slots, ct.byref(count))
        if self.prune(*shared):
            raise ValueError('Native contact pruning rejected the frame')
        counts = []
        for candidates, primitive in self.triangle_candidates():
            if self.admit(*shared, self.candidates, candidates, primitive):
                raise ValueError('Native contact admission rejected the frame')
            counts.append(candidates)
        self.pool_updates += 1
        return bytes(state), tuple(self.active_slots[:count.value]), counts
