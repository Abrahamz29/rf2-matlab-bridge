"""Compare a preregistered R1 scenario against a later native 16-step run."""

from __future__ import annotations

import argparse
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import struct

from analyze_r1_linked_wear_motion import load
from compare_r1_independent_engine import _bitwise_floats
from compare_r1_linked_ring_coupling import body
from compare_r1_linked_ring_frame import state as decode_ring
from runtime_r1_engine import from_capture_setup, advance
from tyres.reconstruction.runtime_r1_scenario import R1FlatTerrain, R1OperatingPoint


def _physical_pool(source: bytes, native: bytes, valid_logs: frozenset[int]):
    exact = total = 0
    for cell in range(504):
        at = cell * 0x108
        end = 0x108 if cell in valid_logs else 0x100
        for offset in range(end):
            if 0xe8 <= offset < 0xf0:  # administrative primitive pointer
                continue
            total += 1
            exact += source[at + offset] == native[at + offset]
    return exact, total


def _cache_record_payload(source: bytes, native: bytes):
    if len(source) != len(native):
        return False
    return all(source[at + off] == native[at + off]
               for at in range(0, len(source), 0x60)
               for off in range(0x60)
               if not (0 <= off < 0x10 or 0x18 <= off < 0x30))


def compare(preregistered: Path, capture: Path) -> dict:
    preregistered, capture = Path(preregistered), Path(capture)
    frozen = json.loads(preregistered.read_text())
    if frozen['status'] not in (
            'source_prediction_before_heldout_native_capture',
            'source_reconstruction_after_heldout_capture') or \
            frozen['steps'] != 16:
        raise ValueError('Versioned sixteen-step source prediction required')
    root = Path(__file__).resolve().parents[2]
    for name, digest in frozen['source_sha256'].items():
        if hashlib.sha256((root / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f'Frozen source changed: {name}')
    if frozen.get('source_manifest_complete'):
        if len(frozen['source_sha256']) != frozen['loaded_local_python_modules']:
            raise ValueError('Incomplete loaded source manifest')
        combined = hashlib.sha256(''.join(
            f'{name} {digest}\n' for name, digest in
            sorted(frozen['source_sha256'].items())).encode()).hexdigest()
        if combined != frozen['loaded_local_python_digest']:
            raise ValueError('Loaded source aggregate digest mismatch')
        if hashlib.sha256(Path(__file__).read_bytes()).hexdigest() != \
                frozen['comparison_tool_sha256']:
            raise ValueError('Comparator changed since prospective prediction')
    params = dict(frozen['scenario'])
    terrain = R1FlatTerrain(**params.pop('terrain'))
    point = R1OperatingPoint(**params, terrain=terrain)
    setup = Path(frozen['setup'])
    if hashlib.sha256((setup / 'manifest.json').read_bytes()).hexdigest() != \
            frozen['setup_manifest_sha256']:
        raise ValueError('Original setup manifest changed')
    scene, state = from_capture_setup(setup, scenario=point)
    native_manifest = json.loads((capture / 'manifest.json').read_text())
    if (native_manifest['motion']['runtime_steps'] != 16 or
            native_manifest['target_tgm_sha256'] != frozen['tgm_sha256']):
        raise ValueError('Heldout native identity/step count mismatch')
    runtime, thread = native_manifest['runtime'], native_manifest['thread']
    rows = []
    for step in range(1, 17):
        _, native_hub = load(capture, step, 'coupling_enter', runtime, thread)
        state, source = advance(scene, state, body(native_hub['coupled_body']),
                                scene.force.dt)
        force_enter_meta, _ = load(capture, step, 'force_enter', runtime, thread)
        _, native_force = load(capture, step, 'force_leave', runtime, thread)
        _, native_gas = load(capture, step, 'gas_leave', runtime, thread)
        _, native_frame = load(capture, step, 'runtime_leave', runtime, thread)
        force_header = native_force['runtime_header']
        exact, total = _physical_pool(state.pool, native_force['pool'],
                                       state.written_log_indices)
        native_pool_base = int(next(r['address'] for r in force_enter_meta['ranges']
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
                       state.cache['allocation'],
                       native_force['cache_records']),
                   cache_permutation_exact=struct.pack('<' +
                       str(len(state.cache['permutation'])) + 'H',
                       *state.cache['permutation']) ==
                       native_force['cache_indices'],
                   cache_active_count_exact=state.cache['active_count'] ==
                       struct.unpack_from('<H', force_header, 0xdd2)[0],
                   left_exact=state.sides['left'] == native_gas['left'],
                   right_exact=state.sides['right'] == native_gas['right'],
                   gas_exact=sum(_bitwise_floats(a, b)
                                 for a, b in zip(gas_source, gas_native)),
                   ring_exact=sum(ring_fields.values()),
                   ring_fields=len(ring_fields),
                   frozen_straight_hub_force=frozen['rows'][step - 1]['force'],
                   source_force_with_native_hub=source['force'])
        row['all_physical_exact'] = (row['force_exact'] and row['torque_exact'] and
            exact == total and row['active_exact'] and row['cache_payload_exact'] and
            row['cache_permutation_exact'] and row['cache_active_count_exact'] and
            row['left_exact'] and
            row['right_exact'] and row['gas_exact'] == 4 and
            row['ring_exact'] == row['ring_fields'])
        rows.append(row)
    return dict(preregistered=str(preregistered), capture=str(capture),
                prediction_status=frozen['status'],
                scenario=asdict(point), rows=rows,
                exact_physical_steps=sum(row['all_physical_exact'] for row in rows),
                comparison_boundary='Old setup inputs and explicit scenario; '
                    'native heldout supplies only prescribed hub pose as an '
                    'external boundary and the checked outputs. Pointer bytes '
                    'and rotation repair counter are administrative.')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('preregistered', type=Path)
    p.add_argument('capture', type=Path)
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error('Choose a fresh report path')
    result = compare(a.preregistered, a.capture)
    a.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps(dict(exact_steps=result['exact_physical_steps'],
                          compared_steps=len(result['rows']))))
