"""Bindings for the resident raw R1 C collision frame."""

import ctypes as ct
from itertools import chain

from runtime_c_segments import COUNT, D, F, I, Node, U16


BP = ct.POINTER(ct.c_uint8)
UP = ct.POINTER(U16)
DP = ct.POINTER(D)
Q = ct.c_uint64
POOL_SIZE = COUNT * 0x108
HEADER_SIZE = 0x1408


class CollisionConfig(ct.Structure):
    _fields_ = [
        ("angles", DP), ("source_to_slot", UP), ("pool_ids", UP),
        ("topology", ct.POINTER(Node)), ("node_count", ct.c_size_t),
        ("triangle_vertices", DP), ("bristle_depth", D), ("triangle_primitives", Q * 2),
        ("candidate_begin", Q), ("candidate_capacity", Q), ("query_vector", Q * 3),
    ]


class CollisionResult(ct.Structure):
    _fields_ = [("candidate_counts", ct.c_size_t * 2), ("segment_count", ct.c_size_t)]


class CCollisionFrame:
    source_files = ("rf2_runtime_segments.c", "rf2_runtime_segments.h",
                    "rf2_runtime_collision_pool.c", "rf2_runtime_collision_pool.h",
                    "rf2_runtime_collision_frame.c", "rf2_runtime_collision_frame.h")

    def __init__(self, library, scene):
        create = library.rf2_rt_collision_frame_create
        create.argtypes = [ct.POINTER(CollisionConfig), ct.POINTER(ct.c_void_p)]
        create.restype = I
        self._advance = library.rf2_rt_collision_frame_advance
        self._advance.argtypes = [ct.c_void_p, ct.POINTER(F), DP, DP, D,
            BP, ct.c_size_t, BP, ct.c_size_t, UP, ct.POINTER(ct.c_size_t), ct.POINTER(CollisionResult)]
        self._advance.restype = I
        self._destroy = library.rf2_rt_collision_frame_destroy
        self._destroy.argtypes = [ct.c_void_p]
        self._destroy.restype = None

        if (len(scene.angles) != 72 or any(len(pair) != 2 for pair in scene.angles)
                or not 1 <= len(scene.bvh_nodes) <= 1007 or len(scene.triangles) != 2
                or any(len(values) != COUNT or any(type(i) is not int or not 0 <= i < COUNT for i in values)
                       for values in (scene.source_to_slot, scene.pool_ids))):
            raise ValueError("Bounded R1 collision topology, two triangles and two slot maps required")
        for vertices, _ in scene.triangles:
            if len(vertices) != 3 or any(len(row) != 3 for row in vertices):
                raise ValueError("Three XYZ vertices per R1 collision triangle required")
        addresses = (scene.candidate_vector_begin, scene.candidate_vector_capacity,
                     *scene.query_vector, *(primitive for _, primitive in scene.triangles))
        if len(scene.query_vector) != 3 or any(type(v) is not int or not 0 <= v < 2 ** 64 for v in addresses):
            raise ValueError("Exact unsigned address words required for the R1 collision scene")
        nodes = (Node * len(scene.bvh_nodes))(*(Node((F * 3)(*node.low), (F * 3)(*node.high),
                    node.leaf_count, node.tail_word) for node in scene.bvh_nodes))
        vertices = (D * 18)(*(value for triangle, _ in scene.triangles
                               for point in triangle for value in point))
        config = CollisionConfig((D * 144)(*chain.from_iterable(scene.angles)), (U16 * COUNT)(*scene.source_to_slot),
            (U16 * COUNT)(*scene.pool_ids), nodes, len(nodes), vertices, scene.bristle_depth,
            (Q * 2)(*(primitive for _, primitive in scene.triangles)), scene.candidate_vector_begin,
            scene.candidate_vector_capacity, (Q * 3)(*scene.query_vector))
        self.handle = ct.c_void_p()
        status = create(ct.byref(config), ct.byref(self.handle))
        if status:
            raise ValueError(f"Native collision frame setup failed ({status})")
        self.calls = 0

    def close(self):
        if getattr(self, "handle", None) and self.handle.value:
            self._destroy(self.handle)
            self.handle = ct.c_void_p()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()

    def advance(self, header, pool, active, *, profiles, position, orientation, rotation_squared):
        if (not self.handle.value or not isinstance(header, bytearray) or len(header) != HEADER_SIZE
                or len(pool) != POOL_SIZE or len(active) > COUNT
                or any(type(i) is not int or not 0 <= i < COUNT for i in active)
                or len(profiles) != 7 or any(len(row) != 4 for row in profiles)
                or len(position) != 3 or len(orientation) != 9):
            raise ValueError("Open native collision frame and complete R1 state required")
        output = CollisionResult()
        raw_header = (ct.c_uint8 * HEADER_SIZE).from_buffer(header)
        raw_pool = (ct.c_uint8 * POOL_SIZE).from_buffer_copy(pool)
        raw_active = (U16 * COUNT)(*active)
        count = ct.c_size_t(len(active))
        status = self._advance(self.handle, (F * 28)(*chain.from_iterable(profiles)), (D * 3)(*position),
            (D * 9)(*orientation), rotation_squared, raw_header, HEADER_SIZE, raw_pool, POOL_SIZE,
            raw_active, ct.byref(count), ct.byref(output))
        if status:
            raise ValueError(f"Native collision frame rejected the state ({status})")
        self.calls += 1
        return (bytes(raw_pool), tuple(raw_active[:count.value]),
                dict(candidate_counts=list(output.candidate_counts), segment_count=output.segment_count))
