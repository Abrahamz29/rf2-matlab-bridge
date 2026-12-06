"""Prepare the pinned R1 direct-MEX series input, without executing tyre steps.

Consumes the existing model/programme/options JSON shape. Source preparation
uses the admitted R1 initializer and explicit R1 lookup boundary policy. The
R1 source model and material/lookup tables are prepared once. Each distinct
operating point receives its own initial configuration and pristine state.
"""
from __future__ import annotations

import argparse
import ctypes as ct
from dataclasses import dataclass, asdict
import base64
import hashlib
import json
import math
from pathlib import Path
import struct
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools'), str(ROOT / 'tyres/reconstruction')]
from runtime_c_force_config import ForcePhaseConfig, prepare_force_config
from runtime_c_primitives_adapter import Ring, Gas, Body, _pack
from runtime_c_sector_frame import Input as SectorInput, KEYS as SECTOR_KEYS
from runtime_c_segments import Node
from tyre_test_runtime import (_unknown, PROGRAMME_FIELDS,
                               OPTION_FIELDS, C_BACKENDS, SUPPORTED_R1_SHA256)
from runtime_r1_engine_v3 import prepare_tgm
from runtime_r1_engine_v4 import from_prepared
from tyres.reconstruction.lookup_query import _query_axes, query_lookup, R1_BOUNDARY_POLICY
from tyres.reconstruction.runtime_r1_scenario import R1OperatingPoint
from tyres.reconstruction.runtime_ttool_hub_controller import initial_hub_state

POOL_COUNT = 504
CACHE_CAPACITY = 512
HEADER_SIZE = 0x1408
POOL_SIZE = POOL_COUNT * 0x108
SIDE_SIZE = 72 * 0x60


class R1State(ct.Structure):
    _fields_ = [('ring', Ring), ('gas', Gas), ('damping_power', ct.c_double),
        ('step', ct.c_size_t), ('active_count', ct.c_size_t), ('cache_capacity', ct.c_uint16),
        ('removal_scratch', ct.c_int), ('written_logs', ct.c_uint8 * POOL_COUNT),
        ('active', ct.c_uint16 * POOL_COUNT), ('cache_permutation', ct.c_uint16 * CACHE_CAPACITY),
        ('header', ct.c_uint8 * HEADER_SIZE), ('pool', ct.c_uint8 * POOL_SIZE),
        ('left', ct.c_uint8 * SIDE_SIZE), ('right', ct.c_uint8 * SIDE_SIZE),
        ('cache_allocation', ct.c_uint8 * (CACHE_CAPACITY * 0x60))]


DTYPES = {'double': ('d', 8), 'single': ('f', 4), 'uint8': ('B', 1),
          'uint16': ('H', 2), 'uint32': ('I', 4), 'uint64': ('Q', 8)}


@dataclass(frozen=True)
class TypedArray:
    dtype: str
    shape: tuple[int, int]
    raw: bytes


def _typed(values, dtype, shape):
    values = tuple(values)
    code, size = DTYPES[dtype]
    if len(values) != math.prod(shape):
        raise ValueError('Typed array shape differs')
    raw = struct.pack('<' + str(len(values)) + code, *values)
    if len(raw) != math.prod(shape) * size:
        raise ValueError('Typed array byte length differs')
    return TypedArray(dtype, tuple(shape), raw)


def _raw(value):
    raw = bytes(value)
    return TypedArray('uint8', (1, len(raw)), raw)


def _vector(values, dtype='double'):
    values = tuple(values)
    return _typed(values, dtype, (1, len(values)))


def _scalar(value, dtype='double'):
    return _typed((value,), dtype, (1, 1))


def _integer(value, low, high, label):
    if type(value) not in (int, float) or not math.isfinite(value) or int(value) != value or not low <= value <= high:
        raise ValueError(f'{label} must be an integer in {low}..{high}')
    return int(value)


class LookupPreparation:
    """Initializer callback retaining one exact table; no native DLL needed."""
    def __init__(self):
        self.document = None
        self.fields = None

    def prepare_lookup(self, document, *, boundary_policy=R1_BOUNDARY_POLICY):
        if boundary_policy != R1_BOUNDARY_POLICY:
            raise ValueError('This MEX preparation admits only the explicit pinned R1 policy')
        axes, _ = _query_axes(document, boundary_policy)
        cells = []
        for i, axis in enumerate(axes):
            cells.append(_vector(axis.values))
        table = document['table']
        if any(len(row) != 52 or not all(math.isfinite(x) for x in row) for row in table):
            raise ValueError('Finite 52-lane source runtime table required')
        fields = dict(lookupAxes=cells,
            lookupBounds=_typed((x for axis in axes for x in
                (axis.low_scale, axis.low_min, axis.high_scale, axis.high_max)), 'single', (4, 3)),
            runtime52=_typed((x for row in table for x in row), 'single', (52, len(table))))
        if self.fields is None:
            self.fields, self.document = fields, document
        else:
            for key in ('lookupBounds', 'runtime52'):
                if self.fields[key].shape != fields[key].shape or self.fields[key].raw != fields[key].raw:
                    raise ValueError('Cases do not share the same source lookup')
            for i in range(3):
                if self.fields['lookupAxes'][i].raw != fields['lookupAxes'][i].raw:
                    raise ValueError('Cases do not share the same source axes')
        return lambda query: query_lookup(self.document, query, boundary_policy=R1_BOUNDARY_POLICY)


def _state(source):
    target = R1State()
    target.ring = _pack(Ring, source.ring)
    target.gas = Gas(source.gas.volume_m3, source.gas.amount_mol,
                     source.gas.temperature_k, source.gas.absolute_pressure_pa)
    target.damping_power, target.step = source.damping_power, source.step
    active = tuple(source.active)
    permutation = tuple(source.cache['permutation'])
    allocation = bytes(source.cache['allocation'])
    if (len(active) > POOL_COUNT or len(set(active)) != len(active)
            or any(type(i) is not int or not 0 <= i < POOL_COUNT for i in active)
            or not 1 <= len(permutation) <= CACHE_CAPACITY
            or set(permutation) != set(range(len(permutation)))
            or len(allocation) != len(permutation) * 0x60):
        raise ValueError('Invalid initialized R1 active/cache state')
    target.active_count, target.cache_capacity = len(active), len(permutation)
    target.active[:len(active)] = active
    target.cache_permutation[:len(permutation)] = permutation
    target.cache_allocation[:len(allocation)] = allocation
    target.removal_scratch = 0 if source.removal_scratch_state1 is None else source.removal_scratch_state1
    for index in source.written_log_indices:
        if type(index) is not int or not 0 <= index < POOL_COUNT:
            raise ValueError('Invalid initial log-history index')
        target.written_logs[index] = 1
    for key, value in (('header', source.header), ('pool', source.pool),
                        ('left', source.sides['left']), ('right', source.sides['right'])):
        if len(getattr(target, key)) != len(value):
            raise ValueError('Incomplete initialized R1 ' + key)
        getattr(target, key)[:] = value
    return target


def _static(scene, state, lookup):
    force = prepare_force_config(scene, state.header)
    if any(bool(material.patch_table) for material in force.material):
        raise ValueError('Exported Patch pointers must be NULL')
    sector = SectorInput()
    for i, material in enumerate(scene.materials):
        sector.material[i][:] = tuple(material[key] for key in SECTOR_KEYS)
    for i, pair in enumerate(scene.angles):
        sector.angle[i][:] = pair
    sector.dt, sector.gas_factor = scene.force.dt, scene.gas_factor
    return dict(schema=_scalar(1, 'uint32'), **lookup.fields,
        cpAxis=_typed((x for pair in scene.cp.axis for x in pair), 'double', (2, len(scene.cp.axis))),
        cpValues=_vector(scene.cp.values), cpBounds=_vector(scene.cp.boundary_policy),
        forceConfig=_raw(force), sectorConfig=_raw(sector),
        baseRingMass=_scalar(scene.base_ring_mass), sourceSha256=scene.force.model.sha256)


def _case(scene, state, steps, first_sample, goal, free, rotation):
    topology = (Node * len(scene.bvh_nodes))(*(Node((ct.c_float * 3)(*node.low),
        (ct.c_float * 3)(*node.high), node.leaf_count, node.tail_word) for node in scene.bvh_nodes))
    controlled = (_pack(Ring, initial_hub_state(scene.hub_initial, rotation_counter=rotation))
                  if goal > 0. or free else Ring())
    point = scene.scenario
    return dict(state=_raw(_state(state)),
        collisionAngles=_typed((x for pair in scene.angles for x in pair), 'double', (2, 72)),
        collisionSourceToSlot=_vector(scene.source_to_slot, 'uint16'),
        collisionPoolIds=_vector(scene.pool_ids, 'uint16'), collisionTopology=_raw(topology),
        collisionTriangles=_typed((x for vertices, _ in scene.triangles for vertex in vertices for x in vertex), 'double', (3, 6)),
        collisionPrimitives=_vector((primitive for _, primitive in scene.triangles), 'uint64'),
        candidateBegin=_scalar(scene.candidate_vector_begin, 'uint64'),
        candidateCapacity=_scalar(scene.candidate_vector_capacity, 'uint64'), queryVector=_vector(scene.query_vector, 'uint64'),
        bristleDepth=_scalar(scene.bristle_depth), hubInitial=_raw(_pack(Body, scene.hub_initial)),
        controlledHubInitial=_raw(controlled), stiffness=_vector(scene.ring_spring),
        damping=_vector(scene.ring_damper), externalAcceleration=_vector(scene.external_acceleration),
        controls=_vector((point.camber_deg, point.longitudinal_velocity_m_s, point.slip_ratio, point.nominal_radius_m, goal)),
        steps=_scalar(steps, 'uint32'), firstSample=_scalar(first_sample, 'uint32'), freeRolling=free)


def prepare(request, *, first_sample=1):
    """Return transport-ready model/cases and provenance; do not execute any steps."""
    started = perf_counter()
    _unknown(request, {'model', 'programme', 'options'}, 'request')
    options = request.get('options', {})
    _unknown(options, OPTION_FIELDS, 'options')
    if 'calculatedPolicy' in options or 'expectedCalculatedSha256' in options:
        raise ValueError('Direct MEX R1 gate does not admit calculatedPolicy yet')
    if options.get('backend', 'python_reference') not in ('python_reference', *C_BACKENDS, 'native_c_r1_series'):
        raise ValueError('Unsupported preparation backend selector')
    if not isinstance(request.get('model'), str) or not request['model']:
        raise ValueError('Existing pinned R1 model path required')
    path = Path(request['model']).resolve(strict=True)
    source_sha = hashlib.sha256(path.read_bytes()).hexdigest()
    if source_sha != SUPPORTED_R1_SHA256:
        raise ValueError('This first direct-MEX gate requires the exact pinned R1 source')
    programmes = request.get('programme', {})
    programmes = programmes if isinstance(programmes, list) else [programmes]
    if not programmes:
        raise ValueError('At least one programme required')
    first_sample = _integer(first_sample, 1, 1000000, 'firstSample')
    lookup = LookupPreparation()
    initialized = {}
    source = None
    model, cases, identities, resolved = None, [], [], []
    for programme in programmes:
        _unknown(programme, PROGRAMME_FIELDS, 'programme')
        steps = _integer(programme.get('steps', 16), first_sample, 1000000, 'steps')
        rotation = _integer(programme.get('hub_rotation_counter', 0), 0, 0xffffffff, 'hub_rotation_counter')
        goal = programme.get('goal_load_n', -1.)
        free = programme.get('free_rolling', False)
        if type(goal) not in (int, float) or not math.isfinite(goal) or not -1. <= goal <= 20000. or type(free) is not bool:
            raise ValueError('Finite goal -1..20000 and explicit Boolean free_rolling required')
        values = dict(deflection_m=.045, slip_ratio=.25)
        values.update({key: value for key, value in programme.items()
                       if key not in ('steps', 'goal_load_n', 'free_rolling', 'hub_rotation_counter')})
        scenario = R1OperatingPoint(**values)
        if (goal > 0. or free) and not scenario.rigid_ring_enabled:
            raise ValueError('Controlled hub requires rigid_ring_enabled')
        if scenario not in initialized:
            if source is None:
                source = prepare_tgm(path, lookup_factory=lookup.prepare_lookup)
            scene, state = from_prepared(source, scenario=scenario)
            if model is None:
                model = _static(scene, state, lookup)
            initialized[scenario] = scene, state
        scene, state = initialized[scenario]
        case = _case(scene, state, steps, first_sample, goal, free, rotation)
        cases.append(case)
        resolved.append(dict(**asdict(scene.scenario), steps=steps, goal_load_n=goal, free_rolling=free,
            hub_rotation_counter=rotation, firstSample=first_sample,
            mode='controlled_hub' if goal > 0. or free else 'prescribed_hub'))
        identities.append(dict(stateSha256=hashlib.sha256(case['state'].raw).hexdigest(),
            steps=steps, firstSample=first_sample, hubControlled=goal > 0. or free))
    report = dict(sourceSha256=source_sha, cases=len(cases), uniqueInitializations=len(initialized),
        reusedInitializations=len(cases)-len(initialized), sharedStaticBytesExact=True,
        sourcePreparations=1, firstSample=first_sample, stateBytes=ct.sizeof(R1State), forceConfigBytes=ct.sizeof(ForcePhaseConfig),
        sectorConfigBytes=ct.sizeof(SectorInput), nodeBytes=ct.sizeof(Node), preparedCases=identities,
        preparationSeconds=perf_counter()-started, nativeCaptureInputsUsed=False, solverStepsExecuted=0,
        lookupPolicy=R1_BOUNDARY_POLICY, calculatedPolicyAdmitted=False)
    return dict(model=model, cases=cases, requestProgramme=programmes, resolvedProgrammes=resolved), report


def _encode(value):
    if isinstance(value, TypedArray):
        encoded = base64.b64encode(value.raw).decode('ascii')
        assert base64.b64decode(encoded, validate=True) == value.raw
        return dict(dtype=value.dtype, shape=list(value.shape), data=encoded)
    if isinstance(value, dict):
        return {key: _encode(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_encode(item) for item in value]
    return value


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--first-sample', type=int, default=1)
    a = p.parse_args()
    report_path = a.output.with_suffix('.preparation.json')
    if a.output.exists() or report_path.exists():
        p.error('Choose fresh package and preparation report paths')
    request = json.loads(a.input.read_text(encoding='utf-8-sig'))
    payload, report = prepare(request, first_sample=a.first_sample)
    a.output.parent.mkdir(parents=True, exist_ok=True)
    encoded = _encode(payload)
    text = json.dumps(encoded, allow_nan=False, separators=(',', ':')) + '\n'
    a.output.write_text(text, encoding='utf-8')
    assert json.loads(a.output.read_text(encoding='utf-8')) == encoded
    report.update(packagePath=str(a.output.resolve()), packageSha256=hashlib.sha256(a.output.read_bytes()).hexdigest(),
        requestSha256=hashlib.sha256(a.input.read_bytes()).hexdigest(), exporterSha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        typedArrayRoundtripBitsExact=True, transport='base64 little-endian column-major typed arrays')
    report_path.write_text(json.dumps(report, indent=2, allow_nan=False)+'\n')
    print(json.dumps(report))


if __name__ == '__main__':
    main()
