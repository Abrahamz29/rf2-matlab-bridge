"""Standalone R1 tyre runtime from an initialized static scene.

`advance` never opens a capture or reads native phase output. The setup loader
pins the original TGM and a flat terrain fixture once; unresolved reader
descriptors and pointer identities are declared setup inputs.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
import json
import math
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]
from analyze_r1_linked_wear_motion import load
from compare_r1_initial_segments import _field
from compare_r1_initial_ring_constants import source_constants
from compare_r1_source_initial_ring import source_initial_state
from replay_r1_initial_contact_pool import build as initial_pool, build_sides, initial_cache
from replay_r1_linked_motion_sector import _materials, _cell_location, _double
from runtime_r1_force_kernel import StaticForceScene, advance as force_advance, SSE
from tyres.reconstruction.native_sse import load_rsqrtss
from tyres.reconstruction.runtime_caller_prepare import prepare_collision_ring
from tyres.reconstruction.runtime_collision_prune import prune_collision_contacts
from tyres.reconstruction.runtime_collision_admission import CollisionCandidate, admit_prepared_candidates
from tyres.reconstruction.runtime_force_feedback import force_feedback
from tyres.reconstruction.runtime_gas_pressure import PreparedGasCp, update_gas_pressure
from tyres.reconstruction.runtime_heat_wear import DepthState
from tyres.reconstruction.runtime_initial_segments import initial_angle_pairs
from tyres.reconstruction.runtime_r1_initial_control_layout import (
    neutral_header, observed_control_lanes,
    initial_sector_weighted_temperature)
from tyres.reconstruction.runtime_r1_scenario import R1OperatingPoint
from tyres.reconstruction.runtime_ring_coupling import CoupledBody, ring_body_coupling
from tyres.reconstruction.runtime_ring_frame import ring_frame_step
from tyres.reconstruction.runtime_r1_source_scene import initial_contact_tree
from tyres.reconstruction.runtime_patch_axis_controls import patch_axis_controls
from tyres.reconstruction.runtime_sector_mass import sector_removed_mass
from tyres.reconstruction.runtime_sector_thermal import update_sector_thermal
from tyres.reconstruction.runtime_segment_bvh_refit import refit_segment_bvh
from tyres.reconstruction.runtime_segment_producer import produce_segments
from tyres.reconstruction.runtime_source_gas_cp import source_gas_cp_records
from tyres.reconstruction.runtime_source_gas_factor import source_gas_factor
from tyres.reconstruction.runtime_thermal_schedule import thermal_sector_schedule
from tyres.reconstruction.runtime_triangle_bvh import candidates_from_bvh
from tyres.reconstruction.lookup_runtime import evaluate_cubic
from tyres.reconstruction.gas_state import initialize_gas
from tyres.reconstruction.tgm_input import load_tgm
from verify_runtime_angle_table import TWO_PI_VA, INV_72_VA, pe_double
from capture_initial_segment_bvh import ANALYSIS_SHA
import hashlib


@dataclass(frozen=True)
class Scene:
    scenario: R1OperatingPoint
    force: StaticForceScene
    rsqrtss: object
    log_speed_table: tuple
    lookup: object
    triangles: tuple
    bvh_nodes: tuple
    source_to_slot: tuple[int, ...]
    pool_ids: tuple[int, ...]
    angles: tuple
    bristle_depth: float
    materials: tuple
    cp: PreparedGasCp
    gas_factor: float
    ring_spring: tuple
    ring_damper: tuple
    base_ring_mass: float
    initial_header: bytes
    candidate_vector_begin: int
    candidate_vector_capacity: int
    query_vector: tuple[int, int, int]
    external_acceleration: tuple
    hub_initial: CoupledBody
    scene_source: str


@dataclass(frozen=True)
class State:
    step: int
    header: bytes
    pool: bytes
    sides: dict[str, bytes]
    active: tuple[int, ...]
    cache: dict
    ring: object
    gas: object
    damping_power: float
    removal_scratch_state1: int | None
    written_log_indices: frozenset[int]


def _pack_ring(header: bytearray, ring) -> None:
    from replay_r1_linked_force_from_pool import _pack_ring as pack
    pack(header, ring)


def from_capture_setup(folder: Path, *, scenario: R1OperatingPoint | None = None
                       ) -> tuple[Scene, State]:
    """One-time fixture binding; source state is built from TGM and scenario."""
    folder = Path(folder)
    scenario = R1OperatingPoint() if scenario is None else scenario
    if not isinstance(scenario, R1OperatingPoint):
        raise TypeError('Explicit R1 operating point required')
    force = StaticForceScene.from_capture_setup(folder,
                                               terrain=scenario.terrain)
    manifest = json.loads((folder / 'manifest.json').read_text())
    before = json.loads((folder / 'before.json').read_text())
    model = force.model
    tgm = Path(before['target_tgm'])
    from tyres.reconstruction.runtime_table import samples_from_geometry, build_runtime_table
    from tyres.reconstruction.lookup_query import (AXIS_ORDER, query_lookup,
                                                   R1_BOUNDARY_POLICY)
    from tgm_container_schema import inspect
    from tyres.reconstruction.tgm_input import strict_numbers
    schema = inspect(tgm)
    geometry = [tuple(node.geometry[:2]) for node in model.nodes]
    camber = _field(model, 'QuasiStaticAnalysis', 'RealtimeCamberLimit', 1)[0]
    samples = samples_from_geometry(geometry, (camber * math.pi) / 180)
    size = _field(model, 'Realtime', 'SizeMultiplier', 2)
    inertia = _field(model, 'Realtime', 'MassInertiaMultiplier', 4)
    overrides = [a for group in model.sections if group.name == 'Realtime'
                 for a in group.assignments if a.key == 'TemporaryRingMassInertia']
    if len(overrides) > 1:
        raise ValueError('Duplicate TemporaryRingMassInertia')
    options = dict(coordinate_scales=size, inertia_multipliers=inertia[1:])
    if overrides:
        override = strict_numbers(overrides[0].raw_value, 4)
        if all(v > 0 for v in override[1:]):
            options.update(inertia_override=override[1:],
                           source_inertia=_field(model, 'QuasiStaticAnalysis',
                                                 'RingInertiaStandard', 3),
                           source_header012=_field(model, 'QuasiStaticAnalysis',
                                                   'TotalInertiaStandard', 3))
    table = build_runtime_table(schema['lookup']['records'], samples, **options)
    lookup_doc = dict(schema_version=1, status='partial_reconstruction',
                      source_sha256=model.sha256, axes=model.axes,
                      axis_order=AXIS_ORDER, table=table)
    def lookup(query):
        return query_lookup(lookup_doc, query,
                            boundary_policy=R1_BOUNDARY_POLICY)
    if manifest['late']['triangle_count'] != len(scenario.terrain.triangles):
        raise ValueError('Declared terrain triangle count differs from setup')
    triangles = []
    for ordinal, vertices in enumerate(scenario.terrain.triangles):
        sub = folder / 'late' / f'{ordinal:03d}'
        meta = json.loads((sub / 'triangle_input-ranges.json').read_text())
        primitive = int(meta['primitive'], 16)
        if primitive not in force.primitives:
            raise ValueError('Declared terrain primitive identity mismatch')
        triangles.append((vertices, primitive))
    pe = (ROOT / 'tyres/output/reconstruction/modmode-runtime/modmode.analysis.pe').read_bytes()
    if hashlib.sha256(pe).hexdigest() != ANALYSIS_SHA:
        raise ValueError('Pinned angle-table analysis PE changed')
    angles = initial_angle_pairs(pe_double(pe, TWO_PI_VA), pe_double(pe, INV_72_VA))
    initial_lookup = lookup((scenario.gauge_pressure_pa,
                             scenario.gas_temperature_k, 0.0))
    bristle_depth = _field(model, 'Realtime', 'BristleLength', 1)[0]
    initial_tree = initial_contact_tree(initial_lookup['node7'],
                                        bristle_depth, angles)
    nodes = initial_tree['nodes']
    source_to_slot = initial_tree['source_to_slot']
    pool_ids = initial_tree['slot_to_source']
    materials, material_report = _materials(folder, model)
    cp_data = source_gas_cp_records(model)
    _, first = load(folder, 1, 'runtime_enter', manifest['runtime'], manifest['thread'])
    _, first_collision = load(folder, 1, 'collision_leave', manifest['runtime'], manifest['thread'])
    _, first_frame = load(folder, 1, 'frame_enter', manifest['runtime'], manifest['thread'])
    _, first_coupling = load(folder, 1, 'coupling_enter',
                             manifest['runtime'], manifest['thread'])
    from compare_r1_linked_ring_coupling import body as decode_body
    from tyres.reconstruction.runtime_logspeed import load_native_table
    native_hub = decode_body(first_coupling['coupled_body'])
    header = bytearray(neutral_header(observed_control_lanes(
        first['runtime_header'])))
    for offset, value in patch_axis_controls(schema['patch_cases']).items():
        struct.pack_into('<d', header, int(offset, 16), value)
    struct.pack_into('<d', header, 0x3f0,
                     material_report['source_temperature_normalizer'])
    initial_sector_temperature = initial_sector_weighted_temperature(
        [material['98'] for material in materials],
        scenario.gas_temperature_k)
    for sector in range(8):
        struct.pack_into('<d', header, 0x450 + sector * 0x60,
                         initial_sector_temperature)
    struct.pack_into('<I', header, 0x700, 504)
    struct.pack_into('<d', header, 0x718, scenario.thermal_reference_radius_m)
    struct.pack_into('<d', header, 0x818,
                     _field(model, 'Realtime', 'StaticRoughnessEffect', 1)[0])
    struct.pack_into('<d', header, 0xb68,
                     _field(model, 'Realtime', 'DegradationPerUnitHistory', 32)[0])
    struct.pack_into('<d', header, 0xb58,
                     _field(model, 'Realtime', 'DegradationCurveParameters', 2)[0])
    struct.pack_into('<d', header, 0xb60,
                     scenario.degradation_history_rate)
    struct.pack_into('<H', header, 0xdd0, 4)
    struct.pack_into('<d', header, 0x1250,
                     _field(model, 'Realtime', 'TireRadiationEmissivity', 1)[0])
    struct.pack_into('<d', header, 0x1268,
                     source_gas_factor(model)['factor_1268'])
    struct.pack_into('<4f', header, 0x1288,
                     *scenario.cp_boundary_policy)
    header[0x13d0:0x13d3] = bytes((scenario.thermal_enabled,
                                  scenario.wear_enabled,
                                  scenario.rigid_ring_enabled))
    # Rotation repair counter is an administrative fixture phase, supplied
    # separately from the sparse physical control header.
    ring = source_initial_state(tgm, rotation_counter=struct.unpack_from(
        '<I', first['runtime_header'], 0xee8)[0],
        nominal_radius_m=scenario.nominal_radius_m,
        deflection_m=scenario.deflection_m,
        longitudinal_velocity_m_s=scenario.longitudinal_velocity_m_s,
        slip_ratio=scenario.slip_ratio,
        gauge_pressure_pa=scenario.gauge_pressure_pa,
        temperature_k=scenario.gas_temperature_k)
    hub_initial = CoupledBody(ring.position, ring.velocity,
                              ring.orientation, ring.angular_velocity,
                              (0.0, 0.0, 0.0), (0.0, 0.0, 0.0))
    if scenario == R1OperatingPoint() and any(
            getattr(hub_initial, key) != getattr(native_hub, key)
            for key in ('position', 'velocity', 'orientation',
                        'angular_velocity', 'force', 'torque')):
        raise ValueError('Declared source hub differs from fixture entry')
    _pack_ring(header, ring)
    gas = initialize_gas(evaluate_cubic(initial_lookup['coefficients_float64'], 0.0),
                         scenario.gauge_pressure_pa, scenario.gas_temperature_k)
    struct.pack_into('<4d', header, 0x12b0, gas.volume_m3, gas.amount_mol,
                     gas.temperature_k, gas.absolute_pressure_pa)
    constants = source_constants(tgm,
                                 gauge_pressure_pa=scenario.gauge_pressure_pa,
                                 temperature_k=scenario.gas_temperature_k)
    first_header = first_collision['runtime_header']
    vector_begin, _, vector_capacity = struct.unpack_from('<QQQ', first_header, 0xdb8)
    query_vector = struct.unpack_from('<QQQ', first_header, 0xda0)
    scene = Scene(scenario, force, load_rsqrtss(SSE), load_native_table(), lookup,
                  tuple(triangles), tuple(nodes),
                  source_to_slot, pool_ids, angles,
                  bristle_depth,
                  tuple(materials), PreparedGasCp(cp_data['axis'], cp_data['values'],
                      struct.unpack_from('<4f', header, 0x1288)),
                  source_gas_factor(model)['factor_1268'],
                  tuple(constants['stiffness']), tuple(constants['damping']),
                  _field(model, 'QuasiStaticAnalysis', 'RingMass', 1)[0],
                  bytes(header), vector_begin, vector_capacity, query_vector,
                  tuple(struct.unpack('<3d', first_frame['external_acceleration'])),
                  hub_initial,
                  str(folder))
    return scene, State(0, bytes(header), initial_pool(
                            model, temperature_k=scenario.gas_temperature_k),
                        build_sides(model, temperature_k=scenario.gas_temperature_k),
                        (), initial_cache(), ring, gas, 0.0, None, frozenset())


def _python_collision_candidates(scene, prepared, profiles, extension, segment_geometry):
    native_candidates = getattr(segment_geometry, 'frame_candidates', None)
    if native_candidates is not None:
        return native_candidates(profiles, prepared.position, prepared.orientation, extension)
    if segment_geometry is None:
        segments = produce_segments(profiles, prepared.position, prepared.orientation,
                                    scene.angles, scene.bristle_depth,
                                    extension, scene.source_to_slot)
        tree = refit_segment_bvh(scene.bvh_nodes, segments)
    else:
        segments, tree = segment_geometry.frame(profiles, prepared.position,
                                                prepared.orientation, extension)
    produced, counts = [], []
    for vertices, primitive in scene.triangles:
        candidate = candidates_from_bvh(vertices, tree, segments, scene.pool_ids)
        counts.append(len(candidate['candidates']))
        produced.extend(CollisionCandidate(x['pool_index'], x['depth'],
                        tuple(x['point']), tuple(x['normal']), primitive)
                        for x in candidate['candidates'])
    return produced, counts


def _python_collision_pool(pool, active, produced):
    prediction = bytearray(pool)
    depths = {i: struct.unpack_from('<d', prediction, i * 0x108 + 0xc0)[0]
              for i in active}
    pruned = prune_collision_contacts(active, depths)
    for i, index in pruned['active_indices'].items():
        struct.pack_into('<h', prediction, i * 0x108 + 0x60, index)
    for i, depth in pruned['depth_writes'].items():
        struct.pack_into('<d', prediction, i * 0x108 + 0xc0, depth)
    ids = {x.pool_index for x in produced}
    states = {i: dict(active_index=struct.unpack_from('<h', prediction,
                     i * 0x108 + 0x60)[0], depth=struct.unpack_from(
                     '<d', prediction, i * 0x108 + 0xc0)[0])
              for i in ids | set(pruned['active_pool_indices'])}
    admitted = admit_prepared_candidates(pruned['active_pool_indices'],
                                         states, produced)
    for i in ids:
        row = admitted['pool'][i]
        at = i * 0x108
        struct.pack_into('<h', prediction, at + 0x60, row['active_index'])
        struct.pack_into('<d', prediction, at + 0xc0, row['depth'])
        if 'normal' in row:
            struct.pack_into('<3d', prediction, at + 0xc8, *row['normal'])
            struct.pack_into('<d', prediction, at + 0xe0, row['plane_constant'])
            struct.pack_into('<Q', prediction, at + 0xe8,
                             row['primitive_pointer'])
    return bytes(prediction), admitted['active_pool_indices']


def _collision(scene: Scene, header: bytearray, pool: bytes,
               active: tuple[int, ...], prepared, profiles, rotation_squared,
               segment_geometry=None):
    extension = math.sqrt(rotation_squared)
    native_pool = getattr(segment_geometry, 'frame_pool', None)
    if native_pool is None:
        produced, counts = _python_collision_candidates(scene, prepared, profiles, extension, segment_geometry)
        prediction, active = _python_collision_pool(pool, active, produced)
    else:
        prediction, active, counts = native_pool(
            profiles, prepared.position, prepared.orientation, extension, pool, active)
    struct.pack_into('<I', header, 0xd68, len(active))
    if not counts or counts[-1] > 504:
        raise ValueError('Bounded candidate vector count exceeded')
    capacity = struct.unpack_from('<Q', header, 0xdc8)[0]
    capacity = max(capacity, scene.candidate_vector_capacity)
    while scene.candidate_vector_begin + counts[-1] * 0x40 > capacity:
        capacity = scene.candidate_vector_begin + max(
            counts[-1], 2 * ((capacity - scene.candidate_vector_begin) // 0x40)) * 0x40
    struct.pack_into('<QQQ', header, 0xdb8,
                     scene.candidate_vector_begin,
                     scene.candidate_vector_begin + counts[-1] * 0x40,
                     capacity)
    struct.pack_into('<QQQ', header, 0xda0, *scene.query_vector)
    return prediction, active, dict(candidate_counts=counts,segment_count=len(scene.pool_ids))


def _sector(scene: Scene, header: bytearray, pool: bytes,
            sides: dict[str, bytes], prior_header: bytes, gas):
    regions = {'pool': bytearray(pool),
               'left': bytearray(sides['left']),
               'right': bytearray(sides['right'])}
    cells_by_sector = tuple(struct.unpack_from('<10H', header,
                            0x400 + i * 0x60) for i in range(8))
    phase = struct.unpack_from('<I', prior_header, 0x3f8)[0]
    schedule = thermal_sector_schedule(phase, scene.force.dt, cells_by_sector)
    gas_reference = gas.temperature_k
    cp_value = scene.cp.evaluate(gas_reference)
    factor = scene.gas_factor / (cp_value * gas.amount_mol)
    velocity = struct.unpack_from('<3d', prior_header, 0xef0)
    speed = math.sqrt((velocity[0] * velocity[0] + velocity[1] * velocity[1]) +
                      velocity[2] * velocity[2])
    current_gas_temperature = gas_reference
    for sector in schedule['selected_sectors']:
        cells = cells_by_sector[sector]
        thickness = tuple(tuple(_double(regions['pool'],
                          (cell * 7 + material) * 0x108 + 0x30)
                          for material in range(7)) for cell in range(72))
        mass = sector_removed_mass(cells, scene.materials[1:8], thickness,
                                   scene.angles)
        offset = 0x400 + sector * 0x60
        struct.pack_into('<7d', header, offset + 0x18, *mass.fields_18_48)
        states, timers, histories = [], [], []
        for cell in cells:
            state_row, timer_row, history_row = [], [], []
            for material in range(9):
                label, at = _cell_location(material, cell)
                values = struct.unpack_from('<12d', regions[label], at)
                state_row.append(DepthState(values[:5], values[6], values[7],
                                            values[8:12]))
                if 1 <= material <= 7:
                    timer_row.append(values[5])
                    history_row.append(_double(regions[label], at + 0xf0))
            states.append(tuple(state_row))
            timers.append(tuple(timer_row))
            histories.append(tuple(history_row))
        result = update_sector_thermal(
            tuple(states), scene.materials,
            remaining_times_28=tuple(timers), histories_f0=tuple(histories),
            thermal_enabled=bool(header[0x13d0]),
            wear_enabled=bool(header[0x13d1]),
            sector_heat_58=_double(header, offset + 0x58),
            gas_temperature=gas_reference,
            gas_accumulator=current_gas_temperature,
            gas_factor=factor, angular_speed=speed,
            radius_718=_double(header, 0x718),
            emissivity_1250=_double(header, 0x1250),
            history_origin_b58=_double(header, 0xb58),
            history_rate_b60=_double(header, 0xb60))
        current_gas_temperature = result.gas_temperature_12c0
        struct.pack_into('<2d', header, offset + 0x50,
                         result.weighted_temperature_50, result.sector_heat_58)
        for row, cell in enumerate(cells):
            for material in range(9):
                label, at = _cell_location(material, cell)
                prior_timer = _double(regions[label], at + 0x28)
                value = result.states[row][material]
                timer = (result.remaining_times_28[row][material - 1]
                         if 1 <= material <= 7 else prior_timer)
                struct.pack_into('<12d', regions[label], at,
                                 *value.temperatures, timer, value.thickness_30,
                                 value.reciprocal_38, *value.coefficients_40_58)
                if 1 <= material <= 7:
                    struct.pack_into('<d', regions[label], at + 0xf0,
                                     result.histories_f0[row][material - 1])
    struct.pack_into('<I', header, 0x3f8, schedule['final_phase'])
    struct.pack_into('<d', header, 0x12c0, current_gas_temperature)
    return bytes(regions['pool']), {key: bytes(regions[key])
                                    for key in ('left', 'right')}, \
           current_gas_temperature, schedule


def advance(scene: Scene, state: State, prescribed_hub_motion: CoupledBody,
            dt: float, *, kernels=None, contact_geometry_transform=None):
    """Advance one complete tyre step; no capture file access."""
    if dt != scene.force.dt:
        raise ValueError('This bounded engine requires its initialized timestep')
    force_phase = getattr(kernels, 'force_phase', None)
    if contact_geometry_transform is not None and force_phase is not None:
        raise ValueError('A contact geometry transform requires the Python force phase')
    header = bytearray(state.header)
    mean = struct.unpack_from('<d', header, 0x450)[0]
    for i in range(1, 8):
        mean = mean + struct.unpack_from('<d', header, 0x450 + i * 0x60)[0]
    mean = mean * struct.unpack_from('<d', header, 0x3f0)[0]
    omega = state.ring.angular_velocity
    rotation_squared = (omega[0] * omega[0] + omega[1] * omega[1]) + omega[2] * omega[2]
    query = (state.gas.absolute_pressure_pa - 101325.0, mean, rotation_squared)
    lookup = scene.lookup(query)
    runtime52 = tuple(lookup['runtime52'])
    sector_inertia = tuple(struct.unpack_from('<3d', header,
                           0x438 + i * 0x60) for i in range(8))
    sector_mass = tuple(struct.unpack_from('<d', header,
                        0x418 + i * 0x60)[0] for i in range(8))
    prepared = prepare_collision_ring(state.ring, runtime52,
                old_cached_inertia=struct.unpack_from('<3d', header, 0xf70),
                sector_inertias=sector_inertia,
                base_mass=scene.base_ring_mass,
                sector_removed_masses=sector_mass)
    _pack_ring(header, prepared.state)
    struct.pack_into('<d', header, 0xe18, prepared.mass)
    struct.pack_into('<3d', header, 0xf70, *prepared.cached_inertia)
    struct.pack_into('<3d', header, 0xe20, *prepared.force)
    struct.pack_into('<3d', header, 0xf38, *prepared.torque)
    struct.pack_into('<d', header, 0x12d0, mean)
    struct.pack_into('<52f', header, 0x1020, *runtime52)
    pool, active, collision_report = _collision(
        scene, header, state.pool, state.active, prepared.state,
        lookup['node7'], rotation_squared, getattr(kernels, 'segment_geometry', None))
    sector_frame = getattr(kernels, 'sector_frame', _sector)
    pool, sides, gas_temperature, schedule = sector_frame(
        scene, header, pool, state.sides, state.header, state.gas)
    force_inputs = dict(header=bytes(header), pool=pool, active=active,
                        permutation=state.cache['permutation'], cache_allocation=state.cache['allocation'],
                        # The removal scratch is local to this force invocation.
                        initial_removal_state1=0)
    written_logs = set(state.written_log_indices)
    if force_phase is None:
        force = force_advance(scene.force, rsqrtss=scene.rsqrtss, log_speed_table=scene.log_speed_table,
                              contact_geometry_transform=contact_geometry_transform,
                              **force_inputs)
        for row in force['replay']['contacts']:
            if any('log_speed' in bristle['replay'].get('stages', {})
                   for bristle in row['result']['bristles']):
                written_logs.add(row['pool_index'])
        feedback = force_feedback(force['replay'], orientation=prepared.state.orientation,
                                  initial_force=prepared.force)
    else:
        force = force_phase(scene, **force_inputs)
        written_logs.update(force['log_indices'])
        feedback = force['feedback']
    struct.pack_into('<I', header, 0xd68, len(force['active']))
    struct.pack_into('<H', header, 0xdd2, force['cache']['active_count'])
    struct.pack_into('<3d', header, 0xe20, *force['force'])
    struct.pack_into('<3d', header, 0xf38, *force['torque'])
    struct.pack_into('<I', header, 0xf88, feedback['f88'])
    for key in ('12d8', '12e0', '12e8', '12f0'):
        struct.pack_into('<d', header, int(key, 16), feedback[key])
    gas_input = replace(state.gas, temperature_k=gas_temperature)
    def coefficients(p, t, w):
        return scene.lookup((p, t, w))['coefficients_float64']
    if kernels is None:
        gas_result = update_gas_pressure(
            gas_input, thermal_enabled=bool(header[0x13d0]), cp=scene.cp,
            gas_factor_1268=scene.gas_factor, carcass_temperature=mean,
            rotation_squared=rotation_squared,
            contact_normal_load=feedback['12d8'],
            volume_coefficients=coefficients)
        gas = gas_result.state
    else:
        gas = kernels.gas_update(gas_input,
            thermal_enabled=bool(header[0x13d0]), gas_factor=scene.gas_factor,
            carcass_temperature=mean, rotation_squared=rotation_squared,
            contact_normal_load=feedback['12d8'])
    struct.pack_into('<4d', header, 0x12b0, gas.volume_m3, gas.amount_mol,
                     gas.temperature_k, gas.absolute_pressure_pa)
    body = CoupledBody(prepared.state.position, prepared.state.velocity,
                       prepared.state.orientation, prepared.state.angular_velocity,
                       force['force'], force['torque'])
    heat = tuple(_double(header, 0x458 + i * 0x60) for i in range(8))
    coupling = ring_body_coupling if kernels is None else kernels.ring_body_coupling
    coupled = coupling(
        body, prescribed_hub_motion, dt=dt,
        coefficients12=runtime52[12:24],
        stiffness6=scene.ring_spring, damping6=scene.ring_damper,
        sector_heat=heat, previous_damping_power=state.damping_power)
    for i, value in enumerate(coupled.sector_heat):
        struct.pack_into('<d', header, 0x458 + i * 0x60, value)
    first_moments = tuple(struct.unpack_from('<3d', header,
                          0x420 + i * 0x60) for i in range(8))
    frame_step = ring_frame_step if kernels is None else kernels.ring_frame_step
    frame = frame_step(
        prepared.state, dt, coupled.ring.force, coupled.ring.torque,
        enabled=bool(header[0x13d2]), mass=prepared.mass,
        sector_first_moments=first_moments,
        external_acceleration=scene.external_acceleration)
    _pack_ring(header, frame.state)
    struct.pack_into('<3d', header, 0xe20, *frame.force)
    struct.pack_into('<3d', header, 0xf38, *frame.torque)
    next_state = State(state.step + 1, bytes(header), force['pool'], sides,
                       force['active'], force['cache'], frame.state, gas,
                       coupled.damping_power, force['removal_scratch_state1'],
                       frozenset(written_logs))
    return next_state, dict(step=next_state.step, force=force['force'],
                            torque=force['torque'], active=len(force['active']),
                            hub_reaction_force=None if coupled.body is None else coupled.body.force,
                            hub_reaction_torque=None if coupled.body is None else coupled.body.torque,
                            selected_sectors=schedule['selected_sectors'],
                            gas_pressure_pa=gas.absolute_pressure_pa,
                            max_wear_m=max(0.0, max(
                                struct.unpack_from('<d', state.pool, i * 0x108 + 0x30)[0] -
                                struct.unpack_from('<d', force['pool'], i * 0x108 + 0x30)[0]
                                for i in range(504))),
                            collision=collision_report,
                            written_log_slots=len(written_logs),
                            removal_scratch_state1=force['removal_scratch_state1'])


def straight_hub_motion(scene: Scene, step: int, dt: float) -> CoupledBody:
    """Exogenous straight translation with constant spin around hub x-axis."""
    if type(step) is not int or step < 1:
        raise ValueError('Positive prescribed hub step required')
    hub = scene.hub_initial
    angle = hub.angular_velocity[0] * ((step - 1) * dt)
    sine, cosine = math.sin(angle), math.cos(angle)
    return replace(hub, orientation=(1.0, 0.0, 0.0,
                                     0.0, cosine, -sine,
                                     0.0, sine, cosine), position=tuple(
        hub.position[i] + hub.velocity[i] * ((step - 1) * dt)
        for i in range(3)))


def run_straight(scene: Scene, state: State, steps: int) -> tuple[State, list[dict]]:
    if type(steps) is not int or steps < 1:
        raise ValueError('Positive step count required')
    rows = []
    for step in range(state.step + 1, state.step + steps + 1):
        state, report = advance(scene, state,
                                straight_hub_motion(scene, step, scene.force.dt),
                                scene.force.dt)
        rows.append(report)
    return state, rows


if __name__ == '__main__':
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('setup', type=Path)
    p.add_argument('--steps', type=int, default=16)
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error('Choose a fresh report path')
    scene, state = from_capture_setup(a.setup)
    state, rows = run_straight(scene, state, a.steps)
    report = dict(steps=a.steps, scene_setup=str(a.setup),
                  per_step_capture_reads=False, rows=rows,
                  final_ring_position=state.ring.position,
                  final_gas_pressure_pa=state.gas.absolute_pressure_pa)
    a.out.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    print(json.dumps(dict(steps=a.steps, final_ring_position=state.ring.position,
                          final_gas_pressure_pa=state.gas.absolute_pressure_pa),
                     indent=2))
