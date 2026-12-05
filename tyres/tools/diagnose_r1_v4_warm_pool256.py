"""Measure local physical pool differences without changing the V4 model."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]
from compare_r1_v3_warm256 import load
from compare_r1_linked_ring_coupling import body
from runtime_r1_engine_v4 import from_tgm, advance
from tyres.reconstruction.runtime_r1_scenario import R1OperatingPoint


def diagnose(tgm: Path, capture: Path) -> dict:
    point = R1OperatingPoint(deflection_m=.045, longitudinal_velocity_m_s=20.,
                             slip_ratio=.25, gauge_pressure_pa=150000.,
                             gas_temperature_k=363.15)
    scene, state = from_tgm(tgm, scenario=point)
    manifest = json.loads((capture / 'manifest.json').read_text())
    if manifest['motion']['runtime_steps'] != 256 or manifest['target_tgm_sha256'] != scene.force.model.sha256:
        raise ValueError('Wrong warm256 capture or TGM')
    runtime, thread = manifest['runtime'], manifest['thread']
    for step in range(1, 257):
        _, packet = load(capture, step, 'coupling_enter', runtime, thread)
        state, _ = advance(scene, state, body(packet['coupled_body']), scene.force.dt)
    native_meta, native = load(capture, 256, 'force_leave', runtime, thread)
    pool_base = int(next(row['address'] for row in native_meta['ranges']
                         if row['label'] == 'pool'), 16)
    native_active = tuple((struct.unpack_from('<Q', native['active'], i*8)[0] -
                           pool_base) // 0x108 for i in range(len(native['active'])//8))
    if any(not 0 <= i < 504 for i in native_active):
        raise ValueError('Native active pointer relocation differs')
    fields = {'temperature_k': (0, 5), 'thickness_m': (0x30, 1),
              'history': (0xf0, 1)}
    result = {}
    for name, (offset, count) in fields.items():
        rows = []
        for i in range(504):
            source = struct.unpack_from('<' + 'd'*count, state.pool, i*0x108+offset)
            target = struct.unpack_from('<' + 'd'*count, native['pool'], i*0x108+offset)
            for lane, (s, n) in enumerate(zip(source, target)):
                if struct.pack('<d', s) != struct.pack('<d', n):
                    rows.append({'cell': i, 'lane': lane, 'source': s,
                                 'native': n, 'absolute_delta': abs(s-n),
                                 'active_source': i in state.active,
                                 'active_native': i in native_active})
        result[name] = {'different_lanes': len(rows),
                        'different_cells': len({r['cell'] for r in rows}),
                        'max_absolute_delta': max((r['absolute_delta'] for r in rows), default=0.),
                        'max_row': max(rows, key=lambda r: r['absolute_delta'], default=None),
                        'different_inactive_source_cells': len({r['cell'] for r in rows if not r['active_source']}),
                        'different_inactive_both_cells': len({r['cell'] for r in rows
                                                            if not r['active_source'] and
                                                            not r['active_native']})}
    result['source_active_count'] = len(state.active)
    result['native_active_count'] = len(native_active)
    result['active_intersection_count'] = len(set(state.active) & set(native_active))
    result['status'] = 'warm256_step256_pool_physical_deltas'
    result['capture'] = str(capture)
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('tgm', type=Path)
    p.add_argument('capture', type=Path)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    result = diagnose(a.tgm, a.capture)
    a.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps({k: v['max_absolute_delta'] for k, v in result.items() if isinstance(v, dict)}))
