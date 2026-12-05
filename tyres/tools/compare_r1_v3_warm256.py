"""Compare a prospectively frozen warm source run with a linked native 256 run.

Native hub poses are an explicit external boundary. The frozen straight-hub
prediction is also checked; any hub difference is reported separately.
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
from compare_r1_heldout16 import _physical_pool, _cache_record_payload
from compare_r1_independent_engine import _bitwise_floats
from compare_r1_linked_ring_coupling import body
from compare_r1_linked_ring_frame import state as decode_ring
from runtime_r1_engine_v3 import from_tgm, advance, straight_hub_motion
from tyres.reconstruction.runtime_r1_scenario import R1FlatTerrain, R1OperatingPoint


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(folder: Path, step: int, phase: str, runtime: str, thread: int):
    sub = folder / 'motion' / f'{step:03d}'
    meta = json.loads((sub / f'{phase}-ranges.json').read_text())
    raw = (sub / f'{phase}.bin').read_bytes()
    if (meta['phase'], meta['step'], meta['runtime'], meta['thread']) != (
            phase, step, runtime, thread) or meta['sha256'] != hashlib.sha256(
                raw).hexdigest() or sum(r['size'] for r in meta['ranges']) != len(raw):
        raise ValueError(f'Linked motion packet identity/hash {step}/{phase}')
    return meta, {r['label']: raw[r['offset']:r['offset'] + r['size']]
                  for r in meta['ranges']}


def verify_prediction(prediction: dict, tgm: Path) -> None:
    if (prediction['status'] != 'prospective_source_prediction_before_warm256_native' or
            prediction['steps'] != 256 or len(prediction['rows']) != 256 or
            prediction['tgm_sha256'] != sha(tgm) or
            prediction['scenario'] != json.loads(json.dumps(asdict(R1OperatingPoint(
                deflection_m=0.045, longitudinal_velocity_m_s=20.0,
                slip_ratio=0.25, gauge_pressure_pa=150000.0,
                gas_temperature_k=363.15))))):
        raise ValueError('Frozen prospective scenario/TGM mismatch')
    hashes = prediction['source_sha256']
    if len(hashes) < 107 or len(hashes) != prediction['source_module_count']:
        raise ValueError('Incomplete loaded-source manifest')
    for name, digest in hashes.items():
        if sha(ROOT / name) != digest:
            raise ValueError(f'Frozen source changed: {name}')
    digest = hashlib.sha256(''.join(f'{name} {value}\n' for name, value
                                  in sorted(hashes.items())).encode()).hexdigest()
    if digest != prediction['loaded_local_python_digest']:
        raise ValueError('Loaded-source aggregate mismatch')
    for name, digest in prediction['ancillary_sha256'].items():
        if sha(ROOT / name) != digest:
            raise ValueError(f'Frozen ancillary changed: {name}')
    if sha(ROOT / 'tyres/tools/compare_r1_engine_v3_native16.py') != \
            prediction['comparison_tool_sha256']:
        raise ValueError('Frozen baseline comparator changed')
    if sha(Path(__file__)) != prediction.get('warm_comparison_tool_sha256'):
        raise ValueError('Frozen warm comparator changed')


def compare(tgm: Path, capture: Path, prediction_path: Path) -> dict:
    tgm, capture, prediction_path = map(Path, (tgm, capture, prediction_path))
    prediction = json.loads(prediction_path.read_text())
    verify_prediction(prediction, tgm)
    params = dict(prediction['scenario'])
    terrain_raw = params.pop('terrain')
    terrain = R1FlatTerrain(
        triangles=tuple(tuple(tuple(vertex) for vertex in triangle)
                        for triangle in terrain_raw['triangles']),
        flags=tuple(terrain_raw['flags']),
        material_ids=tuple(terrain_raw['material_ids']))
    params['cp_boundary_policy'] = tuple(params['cp_boundary_policy'])
    point = R1OperatingPoint(**params, terrain=terrain)
    scene, state = from_tgm(tgm, scenario=point)
    manifest = json.loads((capture / 'manifest.json').read_text())
    if (manifest['motion']['runtime_steps'] != 256 or
            manifest['motion']['result'] != 'fixed_256_steps' or
            manifest['target_tgm_sha256'] != scene.force.model.sha256):
        raise ValueError('Pinned R1 TGM and complete 256 native steps required')
    runtime, thread = manifest['runtime'], manifest['thread']
    rows = []
    for step in range(1, 257):
        _, native_hub = load(capture, step, 'coupling_enter', runtime, thread)
        observed_hub = body(native_hub['coupled_body'])
        prescribed = straight_hub_motion(scene, step, scene.force.dt)
        straight_hub_exact = observed_hub == prescribed
        state, source = advance(scene, state, observed_hub, scene.force.dt)
        _, native_force = load(capture, step, 'force_leave', runtime, thread)
        _, native_gas = load(capture, step, 'gas_leave', runtime, thread)
        _, native_frame = load(capture, step, 'runtime_leave', runtime, thread)
        force_meta = json.loads((capture / 'motion' / f'{step:03d}' /
            'force_leave-ranges.json').read_text())
        force_header = native_force['runtime_header']
        exact, total = _physical_pool(state.pool, native_force['pool'],
                                       state.written_log_indices)
        native_pool_base = int(next(r['address'] for r in force_meta['ranges']
            if r['label'] == 'pool'), 16)
        native_active_raw = native_force.get('active', b'')
        native_active = tuple((struct.unpack_from('<Q', native_active_raw, i * 8)[0] -
                               native_pool_base) // 0x108
                              for i in range(len(native_active_raw) // 8))
        if any(not 0 <= i < 504 for i in native_active):
            raise ValueError('Active contact pointer relocation bound')
        native_ring = decode_ring(native_frame['runtime_header'][0xe10:0xf68])
        ring_fields = {key: _bitwise_floats(value, getattr(native_ring, key))
                       for key, value in asdict(state.ring).items()
                       if key != 'rotation_counter'}
        gas_source = (state.gas.volume_m3, state.gas.amount_mol,
                      state.gas.temperature_k, state.gas.absolute_pressure_pa)
        gas_native = struct.unpack_from('<4d', native_gas['runtime_header'], 0x12b0)
        native_generation = (native_force['cache_records'][
            state.cache['permutation'][0] * 0x60 + 0x10]
            if state.cache['active_count'] else None)
        native_force_vector = struct.unpack_from('<3d', force_header, 0xe20)
        native_torque_vector = struct.unpack_from('<3d', force_header, 0xf38)
        frozen_force = prediction['rows'][step - 1]['force']
        frozen_torque = prediction['rows'][step - 1]['torque']
        row = dict(step=step,
                   straight_hub_exact=straight_hub_exact,
                   force_exact=_bitwise_floats(source['force'],
                       native_force_vector),
                   torque_exact=_bitwise_floats(source['torque'],
                       native_torque_vector),
                   physical_pool_bytes_exact=exact,
                   physical_pool_bytes_total=total,
                   active_exact=state.active == native_active,
                   cache_payload_exact=_cache_record_payload(
                       state.cache['allocation'], native_force['cache_records']),
                   cache_permutation_exact=struct.pack('<' +
                       str(len(state.cache['permutation'])) + 'H',
                       *state.cache['permutation']) == native_force['cache_indices'],
                   cache_active_count_exact=state.cache['active_count'] ==
                       struct.unpack_from('<H', force_header, 0xdd2)[0],
                   cache_generation=state.cache['generation'],
                   native_first_cache_generation=native_generation,
                   cache_generation_exact=(native_generation ==
                       state.cache['generation'] if native_generation is not None
                       else None),
                   left_exact=state.sides['left'] == native_gas['left'],
                   right_exact=state.sides['right'] == native_gas['right'],
                   gas_exact=sum(_bitwise_floats(a, b)
                                 for a, b in zip(gas_source, gas_native)),
                   ring_exact=sum(ring_fields.values()),
                   ring_fields=len(ring_fields),
                   frozen_force_exact=_bitwise_floats(
                       frozen_force, source['force']),
                   frozen_torque_exact=_bitwise_floats(
                       frozen_torque, source['torque']),
                   frozen_force_native_error_n=math.dist(frozen_force,
                                                          native_force_vector),
                   frozen_torque_native_error_nm=math.dist(frozen_torque,
                                                            native_torque_vector))
        row['all_physical_exact'] = (row['force_exact'] and row['torque_exact'] and
            exact == total and row['active_exact'] and row['cache_payload_exact'] and
            row['cache_permutation_exact'] and row['cache_active_count_exact'] and
            row['cache_generation_exact'] is not False and
            row['left_exact'] and row['right_exact'] and row['gas_exact'] == 4 and
            row['ring_exact'] == row['ring_fields'])
        rows.append(row)
    return dict(status='prospective_warm256_native_comparison',
                tgm=str(tgm), capture=str(capture), scenario=asdict(point),
                prediction=str(prediction_path), prediction_sha256=sha(prediction_path),
                rows=rows, native_steps=256,
                exact_physical_steps=sum(row['all_physical_exact'] for row in rows),
                straight_hub_steps=sum(row['straight_hub_exact'] for row in rows),
                frozen_force_steps=sum(row['frozen_force_exact'] for row in rows),
                max_frozen_force_native_error_n=max(row[
                    'frozen_force_native_error_n'] for row in rows),
                max_frozen_torque_native_error_nm=max(row[
                    'frozen_torque_native_error_nm'] for row in rows),
                generation_wrap_256_exact=rows[255]['cache_generation'] == 0 and
                    rows[255]['cache_generation_exact'] is True,
                first_failure_step=next((row['step'] for row in rows if not row[
                    'all_physical_exact']), None),
                boundary='Native hub motion is a prescribed external input; native '
                    'force, pool, thermal, gas, ring and cache are comparison only. '
                    'Administrative pointers are relocated to pool indices.')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('tgm', type=Path)
    p.add_argument('capture', type=Path)
    p.add_argument('prediction', type=Path)
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error('Choose a fresh report path')
    result = compare(a.tgm, a.capture, a.prediction)
    a.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps({key: result[key] for key in
        ('exact_physical_steps', 'straight_hub_steps', 'first_failure_step')}))
