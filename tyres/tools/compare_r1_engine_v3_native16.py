"""Compare TGM-only R1 scene runtime with native 16-step oracle."""

from __future__ import annotations

import argparse
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]
from analyze_r1_linked_wear_motion import load
from compare_r1_heldout16 import _physical_pool, _cache_record_payload
from compare_r1_independent_engine import _bitwise_floats
from compare_r1_linked_ring_coupling import body
from compare_r1_linked_ring_frame import state as decode_ring
from runtime_r1_engine_v3 import from_tgm, advance
from tyres.reconstruction.runtime_r1_scenario import R1OperatingPoint


def compare(tgm: Path, capture: Path, point: R1OperatingPoint) -> dict:
    tgm, capture = Path(tgm), Path(capture)
    scene, state = from_tgm(tgm, scenario=point)
    manifest = json.loads((capture / 'manifest.json').read_text())
    if (manifest['motion']['runtime_steps'] != 16 or
            manifest['target_tgm_sha256'] != scene.force.model.sha256):
        raise ValueError('Pinned R1 TGM and sixteen native steps required')
    runtime, thread = manifest['runtime'], manifest['thread']
    rows = []
    for step in range(1, 17):
        _, native_hub = load(capture, step, 'coupling_enter', runtime, thread)
        state, source = advance(scene, state, body(native_hub['coupled_body']),
                                scene.force.dt)
        force_meta, _ = load(capture, step, 'force_enter', runtime, thread)
        _, native_force = load(capture, step, 'force_leave', runtime, thread)
        _, native_gas = load(capture, step, 'gas_leave', runtime, thread)
        _, native_frame = load(capture, step, 'runtime_leave', runtime, thread)
        force_header = native_force['runtime_header']
        exact, total = _physical_pool(state.pool, native_force['pool'],
                                       state.written_log_indices)
        native_pool_base = int(next(r['address'] for r in force_meta['ranges']
            if r['label'] == 'pool'), 16)
        native_active_raw = native_force.get('active', b'')
        native_active = tuple((struct.unpack_from('<Q', native_active_raw, i * 8)[0] -
                               native_pool_base) // 0x108
                              for i in range(len(native_active_raw) // 8))
        native_ring = decode_ring(native_frame['runtime_header'][0xe10:0xf68])
        ring_fields = {key: _bitwise_floats(value, getattr(native_ring, key))
                       for key, value in asdict(state.ring).items()
                       if key != 'rotation_counter'}
        gas_source = (state.gas.volume_m3, state.gas.amount_mol,
                      state.gas.temperature_k, state.gas.absolute_pressure_pa)
        gas_native = struct.unpack_from('<4d', native_gas['runtime_header'],
                                        0x12b0)
        row = dict(step=step,
                   force_exact=_bitwise_floats(source['force'],
                       struct.unpack_from('<3d', force_header, 0xe20)),
                   torque_exact=_bitwise_floats(source['torque'],
                       struct.unpack_from('<3d', force_header, 0xf38)),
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
                   left_exact=state.sides['left'] == native_gas['left'],
                   right_exact=state.sides['right'] == native_gas['right'],
                   gas_exact=sum(_bitwise_floats(a, b)
                                 for a, b in zip(gas_source, gas_native)),
                   ring_exact=sum(ring_fields.values()),
                   ring_fields=len(ring_fields))
        row['all_physical_exact'] = (row['force_exact'] and row['torque_exact'] and
            exact == total and row['active_exact'] and row['cache_payload_exact'] and
            row['cache_permutation_exact'] and row['cache_active_count_exact'] and
            row['left_exact'] and row['right_exact'] and row['gas_exact'] == 4 and
            row['ring_exact'] == row['ring_fields'])
        rows.append(row)
    loaded = {}
    for module in tuple(sys.modules.values()):
        path = getattr(module, '__file__', None)
        if not path or not path.endswith('.py'):
            continue
        candidate = Path(path).resolve()
        if candidate.is_relative_to(ROOT):
            loaded[str(candidate.relative_to(ROOT)).replace('\\', '/')] = \
                hashlib.sha256(candidate.read_bytes()).hexdigest()
    return dict(status='source_tgm_flat_scene_runtime_regression',
                tgm=str(tgm), capture=str(capture), scenario=asdict(point),
                source_sha256=loaded, source_module_count=len(loaded),
                rows=rows,
                exact_physical_steps=sum(row['all_physical_exact'] for row in rows),
                native_steps=16,
                boundary='TGM plus explicit R1 operating point and flat-ground '
                    'scenario initialize the source engine; synthetic addresses '
                    'bind the offline memory reader. Native hub motion is a '
                    'prescribed external input, and native per-step outputs '
                    'are comparison-only. Pinned PE angle/log and SSE helper '
                    'are implementation constants, not captured state.')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('tgm', type=Path)
    p.add_argument('capture', type=Path)
    p.add_argument('--deflection', type=float, required=True)
    p.add_argument('--slip', type=float, required=True)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    if a.out.exists():
        p.error('Choose a fresh report path')
    result = compare(a.tgm, a.capture,
                     R1OperatingPoint(deflection_m=a.deflection,
                                      longitudinal_velocity_m_s=20.0,
                                      slip_ratio=a.slip))
    a.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps(dict(exact_steps=result['exact_physical_steps'],
                          compared_steps=16,
                          source_modules=result['source_module_count'])))
