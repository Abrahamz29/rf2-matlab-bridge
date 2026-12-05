"""Freeze a prospective warm R1 source run before any matching native capture."""

from __future__ import annotations

from dataclasses import asdict
import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]
from runtime_r1_engine_v3 import from_tgm, advance, straight_hub_motion
import compare_r1_engine_v3_native16  # Freeze the intended comparison code too.
import compare_r1_v3_warm256  # Bind the prospective warm comparison code.
from tyres.reconstruction.runtime_r1_scenario import R1OperatingPoint


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def predict(tgm: Path) -> dict:
    point = R1OperatingPoint(deflection_m=0.045,
                             longitudinal_velocity_m_s=20.0,
                             slip_ratio=0.25,
                             gauge_pressure_pa=150000.0,
                             gas_temperature_k=363.15)
    scene, state = from_tgm(tgm, scenario=point)
    rows = []
    for step in range(1, 257):
        state, report = advance(scene, state,
                                straight_hub_motion(scene, step, scene.force.dt),
                                scene.force.dt)
        histories = (struct.unpack_from('<d', state.pool, i * 0x108 + 0xf0)[0]
                     for i in range(504))
        history_max = max(histories)
        if not all(math.isfinite(x) for x in
                   (*report['force'], *report['torque'],
                    state.gas.temperature_k, state.gas.absolute_pressure_pa,
                    state.ring.position[0], state.ring.position[1],
                    state.ring.position[2], history_max,
                    report['max_wear_m'])):
            raise ValueError(f'Nonfinite physical state at step {step}')
        rows.append(dict(step=step, force=report['force'],
                         torque=report['torque'], active=report['active'],
                         gas_pressure_pa=state.gas.absolute_pressure_pa,
                         gas_temperature_k=state.gas.temperature_k,
                         ring_position=state.ring.position,
                         max_wear_m=report['max_wear_m'],
                         max_history=history_max,
                         cache_generation=state.cache.get('generation'),
                         cache_active_count=state.cache['active_count']))
    if not any(row['max_wear_m'] > 0 for row in rows):
        raise ValueError('Warm prospective run did not produce positive wear')
    if not rows[-1]['max_history'] > 0:
        raise ValueError('Warm prospective run did not activate heat history')
    loaded = {}
    for module in tuple(sys.modules.values()):
        path = getattr(module, '__file__', None)
        if not path or not path.endswith('.py'):
            continue
        candidate = Path(path).resolve()
        if candidate.is_relative_to(ROOT):
            loaded[str(candidate.relative_to(ROOT)).replace('\\', '/')] = sha(candidate)
    digest = hashlib.sha256(''.join(f'{name} {value}\n' for name, value
                                  in sorted(loaded.items())).encode()).hexdigest()
    ancillary = {
        'tyres/output/reconstruction/modmode-runtime/modmode.analysis.pe':
            sha(ROOT / 'tyres/output/reconstruction/modmode-runtime/modmode.analysis.pe'),
        'references/rf2-reconstruction/runtime-logspeed-table.json':
            sha(ROOT / 'references/rf2-reconstruction/runtime-logspeed-table.json'),
        'tyres/output/reconstruction/native/rf2_rsqrtss.dll':
            sha(ROOT / 'tyres/output/reconstruction/native/rf2_rsqrtss.dll'),
    }
    return dict(status='prospective_source_prediction_before_warm256_native',
                tgm=str(tgm), tgm_sha256=scene.force.model.sha256,
                scenario=asdict(point), steps=256, controller_hz=2400,
                hub_boundary='straight prescribed source hub motion',
                native_capture_setup_read=False,
                native_step_outputs_read=False,
                source_sha256=loaded, source_module_count=len(loaded),
                loaded_local_python_digest=digest,
                comparison_tool_sha256=sha(
                    ROOT / 'tyres/tools/compare_r1_engine_v3_native16.py'),
                warm_comparison_tool_sha256=sha(
                    ROOT / 'tyres/tools/compare_r1_v3_warm256.py'),
                ancillary_sha256=ancillary,
                rows=rows,
                final_ring=asdict(state.ring), final_gas=asdict(state.gas),
                positive_wear_steps=sum(row['max_wear_m'] > 0 for row in rows),
                first_positive_history_step=next(row['step'] for row in rows
                                                 if row['max_history'] > 0),
                max_history=max(row['max_history'] for row in rows),
                cache_generation_at_256=rows[-1]['cache_generation'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('tgm', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error('Choose a fresh prospective output path')
    result = predict(args.tgm)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps({key: result[key] for key in
                      ('steps','positive_wear_steps','first_positive_history_step',
                       'max_history','cache_generation_at_256','source_module_count')}))
