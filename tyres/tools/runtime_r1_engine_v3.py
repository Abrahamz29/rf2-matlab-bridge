"""R1 tyre scene initialized from TGM, explicit flat ground and operating point.

No native capture path is accepted. Synthetic addresses serve only the
reconstructed offline memory reader; they are not physical model inputs.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import math
from pathlib import Path
import json
import struct

from runtime_r1_engine import (Scene, State, advance, run_straight,
                               straight_hub_motion, SSE)
from runtime_r1_force_kernel import StaticForceScene
from compare_r1_initial_segments import _field
from compare_r1_initial_ring_constants import constants_from_lookup
from compare_r1_source_initial_ring import ring_from_constants
from replay_r1_initial_contact_pool import build as initial_pool, build_sides, initial_cache
from verify_runtime_angle_table import TWO_PI_VA, INV_72_VA, pe_double
from capture_initial_segment_bvh import ANALYSIS_SHA
from compare_r1_remaining_initial_controls import controls
from tyres.reconstruction.native_sse import load_rsqrtss
from tyres.reconstruction.runtime_initial_segments import initial_angle_pairs
from tyres.reconstruction.runtime_r1_initial_control_layout import (
    neutral_header, initial_sector_weighted_temperature)
from tyres.reconstruction.runtime_r1_material_allocation import build_material_allocation
from tyres.reconstruction.runtime_r1_scenario import R1OperatingPoint
from tyres.reconstruction.runtime_r1_static_descriptors import (
    FlatGroundDescriptor, consumed_terrain_bytes,
    default_rgba_from_runtime_initializer)
from tyres.reconstruction.runtime_r1_source_scene import initial_contact_tree
from tyres.reconstruction.runtime_patch_axis_controls import patch_axis_controls
from tyres.reconstruction.runtime_source_gas_cp import source_gas_cp_records
from tyres.reconstruction.runtime_source_gas_factor import source_gas_factor
from tyres.reconstruction.runtime_source_sector_weight import (
    source_sector_bulk_weights, source_sector_removed_materials,
    source_sector_temperature_normalizer)
from tyres.reconstruction.runtime_source_thermal import source_thermal_materials
from tyres.reconstruction.runtime_ring_coupling import CoupledBody
from tyres.reconstruction.runtime_gas_pressure import PreparedGasCp
from tyres.reconstruction.lookup_runtime import evaluate_cubic
from tyres.reconstruction.gas_state import initialize_gas
from tyres.reconstruction.runtime_table import samples_from_geometry, build_runtime_table
from tyres.reconstruction.lookup_query import AXIS_ORDER, query_lookup, R1_BOUNDARY_POLICY
from tyres.reconstruction.tgm_input import TgmInput, load_tgm, strict_numbers
from tgm_container_schema import inspect
from tyres.reconstruction.runtime_logspeed import load_native_table

ROOT = Path(__file__).resolve().parents[2]
SUPPORTED_R1_SHA256 = 'df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1'
ADDR = dict(runtime=0x100000000, pool=0x200000000,
            active=0x300000000, cache_indices=0x400000000,
            cache_records=0x400000008, materials=0x500000000,
            terrain=0x600000000, rgba=0x700000000,
            primitive=0x800000000, query=0x900000000,
            candidates=0xa00000000)


def _source_material_thermal(model):
    thermal = source_thermal_materials(model)
    weights = source_sector_bulk_weights(thermal)
    removed = source_sector_removed_materials(model, thermal)
    material = []
    for index, row in enumerate(thermal['materials']):
        prepared = {}
        for key in ('0', '20', '28', '48', '68', '98', 'f8', '100', '108',
                    '120', '128', '130', '138', '140', '148', '160', '168',
                    '170', '178', '1a0', '1a8', '1b0', 'a0', 'a8', 'b0'):
            name = '0x' + key
            prepared[key] = (weights[index] if key == '98' else
                             removed[index][key] if key in ('68','a0','a8','b0') else
                             row['fields'].get(name, row['prepared_inputs'].get(name)))
            if prepared[key] is None:
                raise ValueError(f'Unresolved source thermal material {index}/{key}')
        material.append(prepared)
    return tuple(material), source_sector_temperature_normalizer(weights)


@dataclass(frozen=True)
class R1SourcePreparation:
    model: TgmInput
    lookup_document: dict
    lookup: object
    angles: tuple
    bristle_depth: float
    materials: tuple
    static_ranges: tuple
    header: bytes
    gas_factor: float
    cp_data: dict
    controller_hz: int
    rsqrtss: object
    log_speed_table: object


def prepare_tgm(tgm: Path, *, ground=FlatGroundDescriptor(), controller_hz=2400,
                lookup_factory=None) -> R1SourcePreparation:
    """Parse the tyre and prepare the immutable tables shared by its test cases."""
    if controller_hz != 2400:
        raise ValueError('This R1 thermal schedule is validated at 2400 Hz')
    if not isinstance(ground, FlatGroundDescriptor):
        raise TypeError('Explicit flat-ground descriptor required')
    tgm = Path(tgm)
    model = load_tgm(tgm).require_valid()
    if model.sha256 != SUPPORTED_R1_SHA256:
        raise ValueError('This source engine version is validated for the pinned R1 TGM')
    schema = inspect(tgm)
    if not schema['lookup']['length_matches'] or len(model.nodes) != schema['lookup']['nodes']:
        raise ValueError('R1 source lookup/geometry inconsistency')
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
    if lookup_factory is None:
        def lookup(query):
            return query_lookup(lookup_doc, query, boundary_policy=R1_BOUNDARY_POLICY)
    else:
        # Optional explicit backend owns immutable runtime lookup preparation.
        lookup = lookup_factory(lookup_doc)
    pe = (ROOT / 'tyres/output/reconstruction/modmode-runtime/modmode.analysis.pe').read_bytes()
    if hashlib.sha256(pe).hexdigest() != ANALYSIS_SHA:
        raise ValueError('Pinned angle-table analysis PE changed')
    angles = initial_angle_pairs(pe_double(pe, TWO_PI_VA), pe_double(pe, INV_72_VA))
    bristle_depth = _field(model, 'Realtime', 'BristleLength', 1)[0]
    materials, normalizer = _source_material_thermal(model)
    allocation = build_material_allocation(model, tgm)
    terrain0 = consumed_terrain_bytes(ground)
    static = (('nine materials', ADDR['materials'], allocation),
              ('named terrain descriptor extent', ADDR['terrain'], terrain0),
              ('named terrain descriptor extent', ADDR['terrain'] + 0xf0,
               bytes(0x5c)),
              ('vertex RGBA', ADDR['rgba'], default_rgba_from_runtime_initializer()))
    pointers = {0x708: ADDR['pool'], 0xd70: ADDR['active'],
                0xdd8: ADDR['cache_indices'], 0xde0: ADDR['cache_records'],
                0x1248: ADDR['materials']}
    lanes = {offset: struct.pack('<Q', address)
             for offset, address in pointers.items()}
    lanes.update({int(key, 16): struct.pack('<d', entry['value'])
                  for key, entry in controls(tgm, patch_cases=schema['patch_cases']).items()})
    header = bytearray(neutral_header(lanes))
    for offset, value in patch_axis_controls(schema['patch_cases']).items():
        struct.pack_into('<d', header, int(offset, 16), value)
    struct.pack_into('<d', header, 0x3f0, normalizer)
    struct.pack_into('<I', header, 0x700, 504)
    struct.pack_into('<d', header, 0x818,
                     _field(model, 'Realtime', 'StaticRoughnessEffect', 1)[0])
    struct.pack_into('<d', header, 0xb68,
                     _field(model, 'Realtime', 'DegradationPerUnitHistory', 32)[0])
    struct.pack_into('<d', header, 0xb58,
                     _field(model, 'Realtime', 'DegradationCurveParameters', 2)[0])
    struct.pack_into('<H', header, 0xdd0, 4)
    struct.pack_into('<d', header, 0x1250,
                     _field(model, 'Realtime', 'TireRadiationEmissivity', 1)[0])
    gas_factor = source_gas_factor(model)['factor_1268']
    struct.pack_into('<d', header, 0x1268, gas_factor)
    return R1SourcePreparation(model, lookup_doc, lookup, angles, bristle_depth, materials,
        static, bytes(header), gas_factor, source_gas_cp_records(model), controller_hz,
        load_rsqrtss(SSE), load_native_table())


def from_prepared(prepared: R1SourcePreparation, *, scenario=R1OperatingPoint(),
                  rotation_counter=0) -> tuple[Scene, State]:
    """Initialize new case state against the same source tyre and lookup."""
    if not isinstance(scenario, R1OperatingPoint):
        raise TypeError('Explicit operating point required')
    if scenario.terrain.material_ids != (0, 0):
        raise ValueError('Only the declared ground-material-zero pair is initialized')
    model = prepared.model
    query = (scenario.gauge_pressure_pa, scenario.gas_temperature_k, 0.)
    initial_lookup = prepared.lookup(query)
    reference = query_lookup(prepared.lookup_document, query, boundary_policy=R1_BOUNDARY_POLICY)
    constants = constants_from_lookup(model, reference['runtime52'])
    tree = initial_contact_tree(initial_lookup['node7'], prepared.bristle_depth, prepared.angles)
    primitives = {ADDR['primitive'] + i * 24:
                  dict(flags=scenario.terrain.flags[i], material_id=scenario.terrain.material_ids[i])
                  for i in range(len(scenario.terrain.triangles))}
    force = StaticForceScene(model, ADDR['runtime'], ADDR['pool'], ADDR['active'],
                             ADDR['cache_indices'], ADDR['cache_records'], prepared.static_ranges,
                             primitives, ADDR['terrain'], ADDR['rgba'], 1. / prepared.controller_hz)
    header = bytearray(prepared.header)
    initial_sector_temperature = initial_sector_weighted_temperature(
        [material['98'] for material in prepared.materials], scenario.gas_temperature_k)
    for sector in range(8):
        struct.pack_into('<d', header, 0x450 + sector * 0x60, initial_sector_temperature)
    struct.pack_into('<d', header, 0x718, scenario.thermal_reference_radius_m)
    struct.pack_into('<d', header, 0xb60, scenario.degradation_history_rate)
    struct.pack_into('<4f', header, 0x1288, *scenario.cp_boundary_policy)
    header[0x13d0:0x13d3] = bytes((scenario.thermal_enabled,
                                  scenario.wear_enabled,
                                  scenario.rigid_ring_enabled))
    ring = ring_from_constants(constants, rotation_counter=rotation_counter,
        nominal_radius_m=scenario.nominal_radius_m,
        deflection_m=scenario.deflection_m,
        longitudinal_velocity_m_s=scenario.longitudinal_velocity_m_s,
        slip_ratio=scenario.slip_ratio)
    if scenario.lateral_velocity_m_s != 0. or scenario.camber_deg != 0.:
        from tyres.reconstruction.runtime_r1_prescribed_motion import apply_prescribed_initial_controls
        ring = apply_prescribed_initial_controls(ring,scenario)
    from runtime_r1_engine import _pack_ring
    _pack_ring(header, ring)
    gas = initialize_gas(evaluate_cubic(initial_lookup['coefficients_float64'], 0.0),
                         scenario.gauge_pressure_pa, scenario.gas_temperature_k)
    struct.pack_into('<4d', header, 0x12b0, gas.volume_m3, gas.amount_mol,
                     gas.temperature_k, gas.absolute_pressure_pa)
    cp_data = prepared.cp_data
    hub = CoupledBody(ring.position, ring.velocity, ring.orientation,
                      ring.angular_velocity, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0))
    triangles = tuple((vertices, ADDR['primitive'] + i * 24)
                      for i, vertices in enumerate(scenario.terrain.triangles))
    scene = Scene(scenario, force, prepared.rsqrtss, prepared.log_speed_table, prepared.lookup,
                  triangles, tuple(tree['nodes']), tree['source_to_slot'],
                  tree['slot_to_source'], prepared.angles, prepared.bristle_depth, prepared.materials,
                  PreparedGasCp(cp_data['axis'], cp_data['values'],
                                struct.unpack_from('<4f', header, 0x1288)),
                  prepared.gas_factor, tuple(constants['stiffness']),
                  tuple(constants['damping']),
                  constants['mass'],
                  bytes(header), ADDR['candidates'], ADDR['candidates'] + 42 * 0x40,
                  (ADDR['query'], ADDR['query'] + 16, ADDR['query'] + 16),
                  (0.0, 0.0, 0.0), hub,
                  'tgm_plus_declared_flat_ground_no_native_capture')
    state = State(0, bytes(header),
                  initial_pool(model, temperature_k=scenario.gas_temperature_k),
                  build_sides(model, temperature_k=scenario.gas_temperature_k),
                  (), initial_cache(), ring, gas, 0.0, None, frozenset())
    return scene, state


def from_tgm(tgm: Path, *, scenario=R1OperatingPoint(), ground=FlatGroundDescriptor(),
             controller_hz=2400, rotation_counter=0, lookup_factory=None) -> tuple[Scene, State]:
    prepared = prepare_tgm(tgm, ground=ground, controller_hz=controller_hz, lookup_factory=lookup_factory)
    return from_prepared(prepared, scenario=scenario, rotation_counter=rotation_counter)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('tgm', type=Path)
    parser.add_argument('--deflection', type=float, default=0.05)
    parser.add_argument('--slip', type=float, default=0.5)
    parser.add_argument('--steps', type=int, default=16)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error('Choose a fresh source-run report path')
    point = R1OperatingPoint(deflection_m=args.deflection, slip_ratio=args.slip)
    scene, state = from_tgm(args.tgm, scenario=point)
    state, rows = run_straight(scene, state, args.steps)
    report = dict(status='source_tgm_flat_scene_straight_hub',
                  tgm=str(args.tgm), tgm_sha256=scene.force.model.sha256,
                  scenario=asdict(point), steps=len(rows), rows=rows,
                  final_ring=asdict(state.ring), final_gas=asdict(state.gas),
                  native_capture_setup_read=False,
                  native_step_outputs_read=False)
    args.out.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    print(json.dumps(dict(steps=len(rows), first_force=rows[0]['force'],
                          last_force=rows[-1]['force'])))
