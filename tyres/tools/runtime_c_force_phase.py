"""One native call for the ordered force phase over the complete R1 pool."""
import ctypes as ct
import hashlib
import json
from pathlib import Path
from weakref import finalize

from runtime_c_force_config import ForcePhaseConfig, prepare_force_config


POOL_COUNT = 504
POOL_SIZE = POOL_COUNT * 0x108
HEADER_SIZE = 0x1408
CACHE_CAPACITY = 512
CACHE_RECORD_SIZE = 0x60

D = ct.c_double
U8 = ct.c_uint8
U16 = ct.c_uint16
U32 = ct.c_uint32
I = ct.c_int
V3 = D * 3


class ForcePhaseInput(ct.Structure):
    _fields_ = [(name, ct.c_void_p) for name in ('header', 'pool', 'cache_allocation')] + [
        (name, ct.POINTER(U16)) for name in ('active', 'cache_permutation')] + [
        (name, ct.c_size_t) for name in (
            'header_size', 'pool_size', 'cache_allocation_size', 'active_count', 'cache_capacity')] + [
        ('incoming_j1_scratch', I)]


class ForceTail(ct.Structure):
    _fields_ = [('f88', U32), ('load', D), ('damped_load', D), ('axial_force', D), ('third_force', D),
                ('normal_torque', V3), ('axial_normal_torque', D), ('torque_after_tail', V3)]


class CacheDecision(ct.Structure):
    _fields_ = [('cache_index', U16), ('entered', U8), ('new_entry', U8)]


class ForcePhaseResult(ct.Structure):
    _fields_ = [(name, ct.c_size_t) for name in ('active_count', 'original_count', 'visited_count', 'logged_count')] + [
        ('cache_capacity', U16), ('cache_active_count', U16), ('cache_generation', U8),
        ('outgoing_j1_scratch', I), ('force', V3), ('torque_before_tail', V3), ('tail', ForceTail)] + [
        (name, U16 * POOL_COUNT) for name in ('active', 'original', 'visited', 'logged')] + [
        ('positive_depths', U8 * POOL_COUNT), ('cache_decisions', CacheDecision * POOL_COUNT),
        ('cache_permutation', U16 * CACHE_CAPACITY), ('cache_allocation', U8 * (CACHE_CAPACITY * CACHE_RECORD_SIZE)),
        ('pool', U8 * POOL_SIZE)]


class ForcePhaseError(ct.Structure):
    _fields_ = [(name, I) for name in ('stage', 'detail', 'pool_index')]


class CForcePhase:
    def __init__(self, dll):
        path = Path(dll).resolve(strict=True)
        manifest = json.loads(path.with_name('manifest.json').read_text(encoding='utf-8'))
        if manifest['artifacts'].get(path.name) != hashlib.sha256(path.read_bytes()).hexdigest():
            raise ValueError('Force phase DLL differs from its manifest')
        native = Path(__file__).parent / 'native'
        stages = ('phase', 'pool', 'cache', 'contact', 'tail')
        for stage in stages:
            for suffix in ('c', 'h'):
                name = f'rf2_runtime_force_{stage}.{suffix}'
                if manifest['sources'].get(name) != hashlib.sha256((native / name).read_bytes()).hexdigest():
                    raise ValueError(f'Native force phase build is stale: {name}')
        self.library = ct.CDLL(str(path))
        self.create = self.library.rf2_rt_force_phase_create
        self.create.argtypes = [ct.POINTER(ForcePhaseConfig), ct.POINTER(ct.c_void_p)]
        self.create.restype = I
        self.step = self.library.rf2_rt_force_phase_step
        self.step.argtypes = [ct.c_void_p, ct.POINTER(ForcePhaseInput),
                              ct.POINTER(ct.POINTER(ForcePhaseResult)), ct.POINTER(ForcePhaseError)]
        self.step.restype = I
        self.destroy = self.library.rf2_rt_force_phase_destroy
        self.destroy.argtypes = [ct.c_void_p]
        self.destroy.restype = None
        self.handle = None
        self.scene = None
        self.release = None
        self.frames = 0
        self.contacts = 0

    def bind_scene(self, scene, initial_header):
        config = prepare_force_config(scene, initial_header)
        handle = ct.c_void_p()
        code = self.create(ct.byref(config), ct.byref(handle))
        if code:
            raise ValueError(f'C force phase rejected source configuration: {code}')
        if self.release is not None:
            self.release()
        self.handle = handle
        self.scene = scene
        self.release = finalize(self, self.destroy, handle)

    def advance(self, scene, *, header, pool, active, permutation, cache_allocation,
                initial_removal_state1):
        header = bytes(header)
        if self.scene is not scene:
            self.bind_scene(scene, header)
        if not (len(header) == HEADER_SIZE and len(pool) == POOL_SIZE and
                len(cache_allocation) == len(permutation) * CACHE_RECORD_SIZE and
                len(active) <= POOL_COUNT and 1 <= len(permutation) <= CACHE_CAPACITY and
                all(type(index) is int and 0 <= index < POOL_COUNT for index in active) and
                all(type(index) is int and 0 <= index < len(permutation) for index in permutation)):
            raise ValueError('Complete force header, pool, active indices and cache required')
        active_indices = (U16 * len(active))(*active)
        cache_indices = (U16 * len(permutation))(*permutation)
        source = ForcePhaseInput(ct.cast(header, ct.c_void_p), ct.cast(pool, ct.c_void_p),
                                 ct.cast(cache_allocation, ct.c_void_p), active_indices, cache_indices,
                                 len(header), len(pool), len(cache_allocation), len(active), len(permutation),
                                 initial_removal_state1)
        pointer = ct.POINTER(ForcePhaseResult)()
        problem = ForcePhaseError()
        status = self.step(self.handle, ct.byref(source), ct.byref(pointer), ct.byref(problem))
        if status:
            raise ValueError(f'C force phase rejected stage {problem.stage}, detail {problem.detail}, '
                             f'pool index {problem.pool_index}')
        result = pointer.contents
        tail = result.tail
        self.frames += 1
        self.contacts += result.visited_count
        stages = []
        indices = {}
        for offset, index in enumerate(result.original[:result.original_count]):
            decision = result.cache_decisions[offset]
            row = dict(pool_index=index, entered=bool(decision.entered),
                       positive_depth_count=result.positive_depths[offset], cache_index=decision.cache_index)
            if decision.entered:
                row['new_entry'] = bool(decision.new_entry)
            stages.append(row)
            indices[index] = decision.cache_index
        cache = dict(capacity=result.cache_capacity, active_count=result.cache_active_count,
                     permutation=tuple(result.cache_permutation[:result.cache_capacity]),
                     allocation=bytes(result.cache_allocation)[:result.cache_capacity * CACHE_RECORD_SIZE],
                     contact_cache_indices=indices, stages=stages, generation=result.cache_generation)
        feedback = {'f88': tail.f88, '12d8': tail.load, '12e0': tail.damped_load,
                    '12e8': tail.axial_force, '12f0': tail.third_force}
        return dict(pool=bytes(result.pool), active=tuple(result.active[:result.active_count]), cache=cache,
                    force=tuple(result.force), torque=tuple(tail.torque_after_tail), feedback=feedback,
                    normal_torque=tuple(tail.normal_torque), torque_before_tail=tuple(result.torque_before_tail),
                    log_indices=tuple(result.logged[:result.logged_count]),
                    visited=tuple(result.visited[:result.visited_count]),
                    removal_scratch_state1=result.outgoing_j1_scratch)
