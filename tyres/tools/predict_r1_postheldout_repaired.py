"""Version a source-only R1 prediction after a failed heldout comparison."""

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


def predict(setup: Path, point: R1OperatingPoint, steps: int) -> dict:
    scene, state = from_capture_setup(setup, scenario=point)
    state, rows = run_straight(scene, state, steps)
    files = (
        'tyres/tools/runtime_r1_engine.py',
        'tyres/tools/runtime_r1_force_kernel.py',
        'tyres/reconstruction/runtime_lazy_friction_cache.py',
        'tyres/reconstruction/runtime_patch_axis_controls.py',
        'tyres/reconstruction/runtime_r1_scenario.py',
        'tyres/reconstruction/runtime_r1_initial_control_layout.py',
        'tyres/reconstruction/runtime_r1_source_scene.py',
    )
    return dict(status='source_reconstruction_after_heldout_capture',
                setup=str(setup), scenario=asdict(point), steps=steps,
                source_sha256={name: sha(ROOT / name) for name in files},
                setup_manifest_sha256=sha(setup / 'manifest.json'),
                tgm_sha256=scene.force.model.sha256, rows=rows,
                final_ring=asdict(state.ring), final_gas=asdict(state.gas),
                native_heldout_outputs_read=False,
                interpretation='Post-capture model repair, not an independent '
                               'preregistered heldout prediction.')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('setup', type=Path)
    p.add_argument('--deflection-m', type=float, required=True)
    p.add_argument('--slip-ratio', type=float, required=True)
    p.add_argument('--steps', type=int, default=16)
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error('Choose a fresh versioned report path')
    result = predict(a.setup, R1OperatingPoint(
        deflection_m=a.deflection_m, slip_ratio=a.slip_ratio), a.steps)
    a.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps(dict(steps=a.steps, first_force=result['rows'][0]['force'],
                          last_force=result['rows'][-1]['force'])))
