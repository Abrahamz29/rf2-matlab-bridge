"""Replay one source-only Sport225 Case-4 full-3D structural step."""
from __future__ import annotations

import argparse
from dataclasses import asdict, replace
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]

from capture_source_sport_case2_entry import canonical_sha, sha  # noqa: E402
from capture_source_sport_case4_entry import COUNT, TGM  # noqa: E402
from predict_sport_case0_first4 import _settings  # noqa: E402
from solve_sport_case1_bounded import _source_start  # noqa: E402
from tyres.reconstruction.qsa_automated import (  # noqa: E402
    AdaptiveHistory, adaptive_update, prepare_structural_test, structural_settings,
)
from tyres.reconstruction.qsa_convergence import completion_metric  # noqa: E402
from tyres.reconstruction.qsa_step import nonaxisymmetric_step  # noqa: E402
from tyres.reconstruction.tgm_input import load_tgm  # noqa: E402
from tyres.tools.run_qsa_relaxation import read_checkpoint, write_checkpoint  # noqa: E402

ENTRY = ROOT / 'tyres/output/reconstruction/sport225-case4-source-entry-20261205'


def load_entry(entry: Path):
    manifest = json.loads((entry / 'manifest.json').read_text(encoding='utf-8'))
    control = json.loads((entry / 'control.json').read_text(encoding='utf-8'))
    if manifest.get('kind') != 'sport_case4_source_entry_checkpoint':
        raise ValueError('Case-4 source entry kind')
    for name, digest in manifest['files'].items():
        if sha(entry / name) != digest:
            raise ValueError(f'Case-4 source entry hash {name}')
    before, _, _, _, _, _, _ = _source_start(0)
    model = load_tgm(TGM).require_valid()
    provenance = manifest['provenance']
    if (model.sha256 != provenance['tgm_sha256'] or
            control['global_scheduler_counter'] !=
            98000 + control['case3_completed_steps'] or
            control['case3_completed_steps'] < 100 or
            control['case3_completed_steps'] % 100 or
            control['axisymmetric'] is not False):
        raise ValueError('Case-4 source entry provenance/control')
    base = _settings(before, before['total_mass'], model.axes)
    condition = dict(gauge_pressure=model.axes['GaugePressure'][0],
                     temperature=model.axes['CarcassTemperature'][0],
                     rotation_squared=model.axes['RotationSquared'][0])
    settings, axisymmetric = structural_settings(
        base, test_index=4, total_mass=before['total_mass'], **condition)
    settings.update(ramp=control['ramp'], damping=control['damping'])
    if (axisymmetric or canonical_sha(settings) != provenance['settings_sha256'] or
            condition != provenance['condition']):
        raise ValueError('Case-4 source settings identity')
    prepared = prepare_structural_test(model, settings, axisymmetric=False)
    state, iteration = read_checkpoint(
        entry / 'state.json.gz', prepared.state, source_sha256=model.sha256,
        settings_sha256=canonical_sha(provenance),
        observation_mode='sport_case4_source_entry')
    if iteration != 0 or state != prepared.state:
        raise ValueError('Case-4 entry differs from fresh TGM state')
    history = AdaptiveHistory(**control['adaptive_history'])
    if history.counter != control['global_scheduler_counter']:
        raise ValueError('Case-4 carried scheduler')
    return before, prepared, settings, state, history, manifest, control


def snapshot(out: Path, phase: str, state, contact, previous, history, metric,
             source_sha: str, entry_manifest_sha: str) -> dict:
    stem = f'step00001-{phase}'
    state_path = out / f'{stem}.state.json.gz'
    contact_path = out / f'{stem}.contact.f64le'
    previous_path = out / f'{stem}.previous-force.f64le'
    write_checkpoint(state_path, state, iteration=0 if phase == 'enter' else 1,
                     source_sha256=source_sha,
                     settings_sha256=entry_manifest_sha,
                     observation_mode='sport_case4_firststep_' + phase)
    contact_path.write_bytes(struct.pack(f'<{COUNT}d', *contact))
    previous_path.write_bytes(b''.join(struct.pack('<3d', *row) for row in previous))
    return dict(phase=phase, state_step_counter=state.step_counter,
                local_completed_steps=0 if phase == 'enter' else 1,
                global_scheduler_counter=history.counter,
                adaptive_history=asdict(history), ramp=state.ramp,
                damping=state.damping,
                computed_convergence=None if metric is None else asdict(metric),
                files={p.name: sha(p) for p in (state_path, contact_path, previous_path)})


def capture(out: Path, entry: Path = ENTRY) -> dict:
    if out.exists():
        raise FileExistsError('Fresh Case-4 output folder required')
    before, prepared, settings, state, history, manifest, control = load_entry(entry)
    entry_manifest_sha = sha(entry / 'manifest.json')
    source_sha = manifest['provenance']['tgm_sha256']
    contact = prepared.plane_magnitudes
    previous = ((0., 0., 0.),) * COUNT
    out.mkdir(parents=True)
    rows = [snapshot(out, 'enter', state, contact, previous, history,
                     None, source_sha, entry_manifest_sha)]
    result = nonaxisymmetric_step(
        state, assembly_inputs=prepared.assembly_inputs, gas=prepared.gas,
        step_factor=settings['step_factor'], time_scale=settings['time_scale_s'],
        auto_damping=True, goal_load=settings['goal_load_n'], capture_stages=False)
    state, contact = result.state, result.assembly.plane_magnitudes
    metric = completion_metric(state.forces, total_mass=before['total_mass'],
                               full_state_count=COUNT, section_count=122,
                               axisymmetric=False)
    rows.append(snapshot(out, 'exit', state, contact, result.previous_forces,
                         history, metric, source_sha, entry_manifest_sha))
    scheduled = adaptive_update(history, mean_force=metric.mean_force_norm,
                                ramp=state.ramp, user_dt_multiplier=settings['step_factor'],
                                round_to_int=round)
    history = scheduled.history
    state = replace(state, ramp=scheduled.ramp)
    rows.append(snapshot(out, 'scheduled', state, contact, result.previous_forces,
                         history, metric, source_sha, entry_manifest_sha))
    report = dict(schema=1, kind='sport_case4_source_firststep', source_only=True,
                  source_entry_manifest_sha256=entry_manifest_sha,
                  source_entry_control_sha256=sha(entry / 'control.json'),
                  source_entry_bulk_sha256=sha(entry / 'bulk.jsonl.gz'),
                  carried_case3_display_counter=control['carried_case3_display_counter'],
                  rows=rows)
    report_path = out / 'report.json'
    report_path.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    (out / 'manifest.json').write_text(json.dumps(
        dict(schema=1, report_sha256=sha(report_path),
             files={name: digest for row in rows for name, digest in row['files'].items()}),
        indent=2) + '\n', encoding='utf-8')
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--entry', type=Path, default=ENTRY)
    args = parser.parse_args()
    report = capture(args.out, args.entry)
    print(json.dumps({'entry_manifest_sha256': report['source_entry_manifest_sha256'],
                      'exit_error_n': report['rows'][1]['computed_convergence']['combined_error'],
                      'scheduled_counter': report['rows'][2]['global_scheduler_counter']}))


if __name__ == '__main__':
    main()
