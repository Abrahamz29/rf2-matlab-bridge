"""Freeze the third prospective R1 operating point before native capture."""

from __future__ import annotations

import argparse
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]
from runtime_r1_engine import from_capture_setup, run_straight
from tyres.reconstruction.runtime_r1_scenario import R1OperatingPoint


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def predict(setup: Path, point: R1OperatingPoint) -> dict:
    scene, state = from_capture_setup(setup, scenario=point)
    state, rows = run_straight(scene, state, 16)
    loaded = {}
    for module in tuple(sys.modules.values()):
        path = getattr(module, '__file__', None)
        if not path or not path.endswith('.py'):
            continue
        candidate = Path(path).resolve()
        if candidate.is_relative_to(ROOT):
            loaded[str(candidate.relative_to(ROOT)).replace('\\', '/')] = sha(candidate)
    combined = hashlib.sha256(''.join(
        f'{name} {digest}\n' for name, digest in sorted(loaded.items())
    ).encode()).hexdigest()
    return dict(status='source_prediction_before_heldout_native_capture',
                setup=str(setup), scenario=asdict(point), steps=16,
                source_sha256=loaded,
                source_manifest_complete=True,
                loaded_local_python_modules=len(loaded),
                loaded_local_python_digest=combined,
                comparison_tool_sha256=sha(
                    ROOT / 'tyres/tools/compare_r1_heldout16.py'),
                setup_manifest_sha256=sha(setup / 'manifest.json'),
                tgm_sha256=scene.force.model.sha256,
                rows=rows, final_ring=asdict(state.ring),
                final_gas=asdict(state.gas),
                native_heldout_outputs_read=False,
                initial_fixture_boundary='Prior R1 capture supplies unresolved '
                    'reader controls, static descriptors, pointer bindings and '
                    'the administrative rotation counter once at initialization; '
                    'no future per-step force/contact/heat/gas/ring output is read.',
                hub_boundary='Straight prescribed hub motion from the explicit '
                             'operating point; native comparison may use the '
                             'observed hub pose as an external boundary.')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('setup', type=Path)
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error('Choose a fresh prospective prediction path')
    point = R1OperatingPoint(deflection_m=0.045,
                             longitudinal_velocity_m_s=20.0,
                             slip_ratio=0.25)
    report = predict(a.setup, point)
    a.out.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    print(json.dumps(dict(steps=len(report['rows']),
                          modules=report['loaded_local_python_modules'],
                          first_force=report['rows'][0]['force'],
                          last_force=report['rows'][-1]['force'],
                          positive_wear_steps=sum(r['max_wear_m'] > 0
                                                  for r in report['rows']))))
