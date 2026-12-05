"""Run V4 256 warm steps from TGM and prescribed straight hub, no capture IO."""
from __future__ import annotations

import argparse
from dataclasses import asdict
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]
from runtime_r1_engine_v4 import from_tgm, advance, straight_hub_motion
from tyres.reconstruction.runtime_r1_scenario import R1OperatingPoint


def run(tgm: Path) -> dict:
    point = R1OperatingPoint(deflection_m=0.045,
        longitudinal_velocity_m_s=20.0, slip_ratio=0.25,
        gauge_pressure_pa=150000.0, gas_temperature_k=363.15)
    scene, state = from_tgm(tgm, scenario=point)
    rows = []
    for step in range(1, 257):
        state, result = advance(scene, state,
            straight_hub_motion(scene, step, scene.force.dt), scene.force.dt)
        values = (*result['force'], *result['torque'],
                  state.gas.temperature_k, state.gas.absolute_pressure_pa,
                  *state.ring.position)
        if not all(map(math.isfinite, values)):
            raise ValueError(f'Nonfinite V4 source state at step {step}')
        rows.append(dict(step=step, force=result['force'],
                         torque=result['torque'], active=result['active'],
                         gas_temperature_k=state.gas.temperature_k,
                         gas_pressure_pa=state.gas.absolute_pressure_pa,
                         ring_position=state.ring.position,
                         cache_generation=state.cache['generation'],
                         max_wear_m=result['max_wear_m']))
    loaded = {str(Path(m.__file__).resolve().relative_to(ROOT)).replace('\\', '/'): \
        hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest()
        for m in tuple(sys.modules.values()) if getattr(m, '__file__', None) and
        str(m.__file__).endswith('.py') and Path(m.__file__).resolve().is_relative_to(ROOT)}
    return dict(status='post_native_v4_source_only_straight_hub',
                tgm=str(tgm), scenario=asdict(point), steps=256,
                tgm_sha256=scene.force.model.sha256,
                source_sha256=loaded, source_module_count=len(loaded),
                native_capture_setup_read=False, native_step_outputs_read=False,
                positive_wear_steps=sum(row['max_wear_m'] > 0 for row in rows),
                cache_generation_at_256=rows[-1]['cache_generation'],
                rows=rows)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('tgm', type=Path)
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error('Choose a fresh report path')
    result = run(a.tgm)
    a.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps({key: result[key] for key in
        ('steps', 'positive_wear_steps', 'cache_generation_at_256')}))
