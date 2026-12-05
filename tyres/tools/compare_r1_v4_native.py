"""Post-capture V4 source runtime regression against linked R1 native steps.

Native hub pose is the prescribed external input; all tyre state is carried
from source initialization and previous source steps. This report must not
replace the frozen prospective V3 warm256 failure.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict
import hashlib
import json
import math
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]
from analyze_r1_linked_wear_motion import load as load_16
from compare_r1_v3_warm256 import load as load_256
from compare_r1_heldout16 import _physical_pool, _cache_record_payload
from compare_r1_independent_engine import _bitwise_floats
from compare_r1_linked_ring_coupling import body
from compare_r1_linked_ring_frame import state as decode_ring
from runtime_r1_engine_v4 import from_tgm, advance, straight_hub_motion
from tyres.reconstruction.runtime_r1_scenario import R1OperatingPoint


def compare(tgm: Path, capture: Path, point: R1OperatingPoint) -> dict:
    tgm, capture = Path(tgm), Path(capture)
    scene, state = from_tgm(tgm, scenario=point)
    manifest = json.loads((capture / 'manifest.json').read_text())
    steps = manifest['motion']['runtime_steps']
    if (steps not in (16, 256) or
            manifest['target_tgm_sha256'] != scene.force.model.sha256):
        raise ValueError('Pinned R1 TGM and complete native step count required')
    load = load_256 if steps == 256 else load_16
    runtime, thread = manifest['runtime'], manifest['thread']
    rows = []
    for step in range(1, steps + 1):
        _, native_hub = load(capture, step, 'coupling_enter', runtime, thread)
        hub = body(native_hub['coupled_body'])
        state, source = advance(scene, state, hub, scene.force.dt)
        force_meta, native_force = load(capture, step, 'force_leave', runtime, thread)
        _, native_gas = load(capture, step, 'gas_leave', runtime, thread)
        _, native_frame = load(capture, step, 'runtime_leave', runtime, thread)
        header = native_force['runtime_header']
        exact, total = _physical_pool(state.pool, native_force['pool'],
                                       state.written_log_indices)
        history_exact_cells = sum(
            state.pool[i*0x108+0xf0:i*0x108+0xf8] ==
            native_force['pool'][i*0x108+0xf0:i*0x108+0xf8]
            for i in range(504))
        thickness_exact_cells = sum(
            state.pool[i*0x108+0x30:i*0x108+0x38] ==
            native_force['pool'][i*0x108+0x30:i*0x108+0x38]
            for i in range(504))
        contact_temperature_exact_cells = sum(
            state.pool[i*0x108:i*0x108+0x28] ==
            native_force['pool'][i*0x108:i*0x108+0x28]
            for i in range(504))
        pool_base = int(next(r['address'] for r in force_meta['ranges']
                             if r['label'] == 'pool'), 16)
        native_active_raw = native_force.get('active', b'')
        native_active = tuple((struct.unpack_from('<Q', native_active_raw, i * 8)[0] -
                               pool_base) // 0x108
                              for i in range(len(native_active_raw) // 8))
        if any(not 0 <= i < 504 for i in native_active):
            raise ValueError('Active contact pointer relocation bound')
        ring = decode_ring(native_frame['runtime_header'][0xe10:0xf68])
        ring_fields = {key: _bitwise_floats(value, getattr(ring, key))
                       for key, value in asdict(state.ring).items()
                       if key != 'rotation_counter'}
        gas_source = (state.gas.volume_m3, state.gas.amount_mol,
                      state.gas.temperature_k, state.gas.absolute_pressure_pa)
        gas_native = struct.unpack_from('<4d', native_gas['runtime_header'], 0x12b0)
        native_force_vector = struct.unpack_from('<3d', header, 0xe20)
        native_torque_vector = struct.unpack_from('<3d', header, 0xf38)
        source_generation = state.cache['generation']
        native_generation = native_force['cache_records'][
            state.cache['permutation'][0] * 0x60 + 0x10]
        row = dict(step=step,
                   force_exact=_bitwise_floats(source['force'],
                       native_force_vector),
                   torque_exact=_bitwise_floats(source['torque'],
                       native_torque_vector),
                   force_error_n=math.dist(source['force'], native_force_vector),
                   torque_error_nm=math.dist(source['torque'], native_torque_vector),
                   pool_exact_bytes=exact, pool_total_bytes=total,
                   history_exact_cells=history_exact_cells,
                   thickness_exact_cells=thickness_exact_cells,
                   contact_temperature_exact_cells=
                       contact_temperature_exact_cells,
                   active_exact=state.active == native_active,
                   active_count_delta=len(state.active) - len(native_active),
                   active_source_only=sorted(set(state.active)-set(native_active)),
                   active_native_only=sorted(set(native_active)-set(state.active)),
                   cache_payload_exact=_cache_record_payload(
                       state.cache['allocation'], native_force['cache_records']),
                   cache_permutation_exact=struct.pack('<' +
                       str(len(state.cache['permutation'])) + 'H',
                       *state.cache['permutation']) == native_force['cache_indices'],
                   cache_active_count_exact=state.cache['active_count'] ==
                       struct.unpack_from('<H', header, 0xdd2)[0],
                   cache_generation_exact=source_generation == native_generation,
                   source_generation=source_generation,
                   native_generation=native_generation,
                   left_exact=state.sides['left'] == native_gas['left'],
                   right_exact=state.sides['right'] == native_gas['right'],
                   gas_exact=sum(_bitwise_floats(a, b)
                                 for a, b in zip(gas_source, gas_native)),
                   gas_pressure_error_pa=abs(state.gas.absolute_pressure_pa-
                                             gas_native[3]),
                   gas_temperature_error_k=abs(state.gas.temperature_k-
                                               gas_native[2]),
                   ring_exact=sum(ring_fields.values()),
                   ring_fields=len(ring_fields),
                   ring_position_error_m=math.dist(state.ring.position,
                                                    ring.position),
                   straight_hub_exact=hub == straight_hub_motion(
                       scene, step, scene.force.dt))
        row['all_physical_exact'] = (row['force_exact'] and row['torque_exact'] and
            exact == total and row['active_exact'] and row['cache_payload_exact'] and
            row['cache_permutation_exact'] and row['cache_active_count_exact'] and
            row['cache_generation_exact'] and row['left_exact'] and
            row['right_exact'] and row['gas_exact'] == 4 and
            row['ring_exact'] == row['ring_fields'])
        rows.append(row)
    loaded = {str(Path(m.__file__).resolve().relative_to(ROOT)).replace('\\', '/'): \
        hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest()
        for m in tuple(sys.modules.values()) if getattr(m, '__file__', None) and
        str(m.__file__).endswith('.py') and Path(m.__file__).resolve().is_relative_to(ROOT)}
    return dict(status='post_native_v4_source_regression', capture=str(capture),
                tgm=str(tgm), scenario=asdict(point), steps=steps,
                exact_physical_steps=sum(row['all_physical_exact'] for row in rows),
                max_force_error_n=max(row['force_error_n'] for row in rows),
                max_torque_error_nm=max(row['torque_error_nm'] for row in rows),
                max_gas_pressure_error_pa=max(row['gas_pressure_error_pa']
                                              for row in rows),
                max_gas_temperature_error_k=max(row['gas_temperature_error_k']
                                                for row in rows),
                max_ring_position_error_m=max(row['ring_position_error_m']
                                              for row in rows),
                first_failure_step=next((row['step'] for row in rows
                                         if not row['all_physical_exact']), None),
                source_sha256=loaded, source_module_count=len(loaded),
                rows=rows,
                limitation='Post-capture V4; native hub only as exogenous input. '
                    'Do not reclassify the archived V3 prospective result.')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('tgm', type=Path)
    p.add_argument('capture', type=Path)
    p.add_argument('--deflection', type=float, required=True)
    p.add_argument('--slip', type=float, required=True)
    p.add_argument('--temperature-k', type=float, required=True)
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error('Choose a fresh report path')
    result = compare(a.tgm, a.capture,
                     R1OperatingPoint(deflection_m=a.deflection,
                                      longitudinal_velocity_m_s=20.0,
                                      slip_ratio=a.slip,
                                      gauge_pressure_pa=150000.0,
                                      gas_temperature_k=a.temperature_k))
    a.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps({key: result[key] for key in
        ('exact_physical_steps', 'steps', 'first_failure_step')}))
