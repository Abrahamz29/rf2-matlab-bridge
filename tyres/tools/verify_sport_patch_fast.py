"""Compare the separate full-C Patch backend with the existing ordered batch."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]
import verify_sport_patch_batch as fixture
from tyres.reconstruction.qsa_fast_backend import FastQsaBackend
from tyres.tools.patch_contact_checkpoint import load as load_checkpoint


def compare(*, marks=(2, 32, 33, 100), checkpoint=None):
    model = fixture.load_tgm(fixture.TGM).require_valid()
    records, kind = fixture._records(fixture.GRID, counts=tuple(len(model.axes[k])
        for k in ('GaugePressure', 'CarcassTemperature', 'RotationSquared')),
        nodes=len(model.nodes))
    controls = json.loads(fixture.CONTROLS.read_text())['controls']
    history = fixture.AdaptiveHistory(**json.loads(fixture.HISTORY.read_text()))
    prepared, settings, _ = fixture.prepare_patch_source_test(
        model, controls, structural_records=records, case=0, test=0,
        normal=(0., 1., 0.))
    initial_state, initial_contact, initial_steps = prepared.state, prepared.plane_magnitudes, 0
    if checkpoint is not None:
        checkpoint = Path(checkpoint)
        manifest = json.loads((checkpoint / 'manifest.json').read_text())
        provenance = manifest['provenance']
        sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
        if (provenance['case'], provenance['test'], provenance['backend'],
                provenance['getters_per_block']) != (0, 0, 'batch', 2):
            raise ValueError('This late-state check requires the same Patch0/Test0 fixture')
        for key, path in (('tgm_sha256', fixture.TGM), ('grid_sha256', fixture.GRID),
                          ('controls_sha256', fixture.CONTROLS), ('history_sha256', fixture.HISTORY)):
            if sha(path) != provenance[key]:
                raise ValueError(f'Late-state input hash differs: {key}')
        for name, digest in provenance['source_files'].items():
            if sha(ROOT / name) != digest:
                raise ValueError(f'Late-state source changed: {name}')
        for name, digest in provenance['binary_sha256'].items():
            if sha(ROOT / 'tyres/output/reconstruction/native' / name) != digest:
                raise ValueError(f'Late-state binary changed: {name}')
        initial_state, initial_contact, history, initial_steps = load_checkpoint(
            checkpoint, prepared.state, expected_provenance=provenance)
    folder = ROOT / 'tyres/output/reconstruction/native'
    shared = {**prepared.assembly_inputs,
              'stage_kernel': fixture.NativeQsaStages(folder / 'rf2_qsa_stages.dll')}
    baseline_inputs = {**shared,
        'bulk_batch_kernel': fixture.NativeBulkBatch(folder / 'rf2_bulk_batch.dll')}
    fast_inputs = {**shared,
        'bulk_batch_kernel': fixture.NativeBulkBatch(folder / 'rf2_bulk_batch.dll')}
    fast = FastQsaBackend(folder / 'rf2_qsa_fast.dll',
                         state=initial_state, assembly_inputs=fast_inputs)
    args = dict(gas=prepared.gas, step_factor=settings['step_factor'],
                time_scale_s=settings['time_scale_s'], goal_load_n=settings['goal_load_n'],
                deadline_seconds=7200., getters_per_block=2)
    a = b = None
    rows = []
    batch_seconds = fast_seconds = 0.
    for delta in marks:
        limit = initial_steps + delta
        prev = initial_steps if a is None else a.steps
        started = monotonic()
        a = fixture.advance_patch_contact(
            initial_state if a is None else a.state,
            initial_contact if a is None else a.contact,
            history if a is None else a.history,
            assembly_inputs=baseline_inputs, steps_done=prev, step_limit=limit,
            step_function=fixture.batch_step,
            force_getter=fixture.refresh_observation_batched, **args)
        batch_seconds += monotonic() - started
        started = monotonic()
        b = fixture.advance_patch_contact(
            initial_state if b is None else b.state,
            initial_contact if b is None else b.contact,
            history if b is None else b.history,
            assembly_inputs=fast_inputs, steps_done=prev, step_limit=limit,
            step_function=fast.step, force_getter=fast.observe, **args)
        fast_seconds += monotonic() - started
        same = fixture._same(a, b)
        row = dict(step=limit, **same)
        rows.append(row)
        print(json.dumps(row), flush=True)
        if not all(same.values()):
            break
    return dict(marks=rows, all_exact=all(all(value for key, value in row.items()
                if key != 'step') for row in rows),
                fast_build=fast.build_report, baseline_seconds=batch_seconds,
                fast_seconds=fast_seconds, speedup=batch_seconds / fast_seconds,
                initial_checkpoint=None if checkpoint is None else str(checkpoint),
                initial_steps=initial_steps,
                fixture_grid_kind=kind,
                scope='Case0/Test0 fresh full mesh; source-native-seeded controls/history')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', required=True, type=Path)
    p.add_argument('--checkpoint', type=Path)
    args = p.parse_args()
    if args.out.exists():
        p.error('Fresh output path required')
    result = compare(checkpoint=args.checkpoint)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps({key: result[key] for key in ('all_exact', 'speedup')}))
