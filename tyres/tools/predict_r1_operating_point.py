"""Freeze a source-only R1 operating-point prediction before native capture."""

from __future__ import annotations

import argparse
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import sys

from runtime_r1_engine import from_capture_setup, run_straight
from tyres.reconstruction.runtime_r1_scenario import R1OperatingPoint


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('setup', type=Path)
    p.add_argument('--deflection-m', type=float, required=True)
    p.add_argument('--slip-ratio', type=float, required=True)
    p.add_argument('--steps', type=int, default=16)
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error('Choose a fresh pre-registration report path')
    point = R1OperatingPoint(deflection_m=a.deflection_m,
                             slip_ratio=a.slip_ratio)
    scene, state = from_capture_setup(a.setup, scenario=point)
    state, rows = run_straight(scene, state, a.steps)
    root = Path(__file__).resolve().parents[2]
    source_files = (
        'tyres/tools/runtime_r1_engine.py',
        'tyres/tools/runtime_r1_force_kernel.py',
        'tyres/reconstruction/runtime_r1_scenario.py',
        'tyres/reconstruction/runtime_r1_initial_control_layout.py',
        'tyres/reconstruction/runtime_r1_source_scene.py',
    )
    loaded = {}
    for module in tuple(sys.modules.values()):
        path = getattr(module, '__file__', None)
        if not path or not path.endswith('.py'):
            continue
        candidate = Path(path).resolve()
        if candidate.is_relative_to(root):
            loaded[str(candidate.relative_to(root)).replace('\\', '/')] = sha(candidate)
    source_tree_digest = hashlib.sha256(''.join(
        f'{name} {digest}\n' for name, digest in sorted(loaded.items())
    ).encode()).hexdigest()
    result = dict(status='source_prediction_before_heldout_native_capture',
                  setup=str(a.setup), scenario=asdict(point), steps=a.steps,
                  source_sha256={name: sha(root / name) for name in source_files},
                  loaded_local_python_modules=len(loaded),
                  loaded_local_python_digest=source_tree_digest,
                  setup_manifest_sha256=sha(a.setup / 'manifest.json'),
                  tgm_sha256=scene.force.model.sha256,
                  rows=rows, final_ring=asdict(state.ring),
                  final_gas=asdict(state.gas),
                  initial_control_limit='Sparse initial control values and '
                      'material/descriptor bytes still use the prior fixture; '
                      'dynamic force/contact/heat/gas/ring inputs are source-carried.',
                  native_heldout_outputs_read=False)
    a.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps(dict(steps=len(rows), first_force=rows[0]['force'],
                          last_force=rows[-1]['force'],
                          positive_wear_steps=sum(r['max_wear_m'] > 0 for r in rows)),
                     indent=2))
