"""Bounded, resumable source-only Sport225 Case-3 full-3D relaxation.

Starts at the independently prepared and native-validated first scheduled
step. Case-3 100-step display/getter policy is a stated hypothesis until a
matching native boundary is captured. Partial runs are not lookup records.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, replace
import json
from pathlib import Path
import struct
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]

from capture_source_sport_case2_entry import sha  # noqa: E402
from capture_source_sport_case3_firststep import ENTRY, load_entry  # noqa: E402
from sport_case3_checkpoint import load, provenance, save  # noqa: E402
from tyres.reconstruction.native_bulk import NativeHexForce  # noqa: E402
from tyres.reconstruction.native_qsa_stages import NativeQsaStages  # noqa: E402
from tyres.reconstruction.native_sse import load_rsqrtss  # noqa: E402
from tyres.reconstruction.qsa_automated import AdaptiveHistory, adaptive_update  # noqa: E402
from tyres.reconstruction.qsa_convergence import completion_metric  # noqa: E402
from tyres.reconstruction.qsa_relaxation_driver import refresh_observation  # noqa: E402
from tyres.reconstruction.qsa_step import nonaxisymmetric_step  # noqa: E402
from tyres.tools.run_qsa_relaxation import read_checkpoint  # noqa: E402

FIRSTSTEP = ROOT / 'tyres/output/reconstruction/sport225-case3-source-firststep-20261204'
COUNT = 11956
SECTIONS = 122
DISPLAY_START = 101
NATIVE = ROOT / 'tyres/output/reconstruction/sport225-case3-linked-firststep-20261204-run1'


def _start(entry: Path, firststep: Path, backend: str):
    before, prepared, settings, _, _, entry_manifest, control = load_entry(entry)
    manifest = json.loads((firststep / 'manifest.json').read_text())
    report = json.loads((firststep / 'report.json').read_text())
    if (manifest.get('schema') != 1 or
            manifest.get('report_sha256') != sha(firststep / 'report.json') or
            report.get('kind') != 'sport_case3_source_firststep' or
            not report.get('source_only') or
            report.get('source_entry_manifest_sha256') != sha(entry / 'manifest.json') or
            report.get('source_entry_control_sha256') != sha(entry / 'control.json') or
            report.get('source_entry_bulk_sha256') != sha(entry / 'bulk.jsonl.gz') or
            [row['phase'] for row in report['rows']] != ['enter', 'exit', 'scheduled'] or
            report['rows'][-1]['global_scheduler_counter'] != 98001 or
            report['rows'][-1]['state_step_counter'] != 0):
        raise ValueError('Case-3 source first-step provenance/control')
    for name, digest in manifest['files'].items():
        if sha(firststep / name) != digest:
            raise ValueError(f'Case-3 first-step file hash: {name}')
    native_before = json.loads((NATIVE / 'before.json').read_text())
    native_observation = json.loads((NATIVE / 'observation.json').read_text())
    comparison = json.loads((ROOT / 'tyres/output/reconstruction/sport225-case3-firststep-source-comparison-20261204-v2.json').read_text())
    if (native_before['source_sha256'] != entry_manifest['provenance']['executable_sha256'] or
            native_before['tgm_sha256'] != entry_manifest['provenance']['tgm_sha256'] or
            comparison['source_manifest_sha256'] != sha(firststep / 'manifest.json') or
            comparison['native_manifest_sha256'] != sha(NATIVE / 'manifest.json') or
            any(row['vectors']['stored_force']['bitwise_equal_rows'] != COUNT or
                row['vectors']['velocity']['bitwise_equal_rows'] != COUNT or
                row['vectors']['position']['bitwise_equal_rows'] != COUNT or
                row['scheduler_differences']['counter'] != 0
                for row in comparison['rows']) or
            native_observation['case3_phases'][-1]['scheduler_counter'] != 98001):
        raise ValueError('Case-3 first-step native comparison gate')
    row = report['rows'][-1]
    state, steps = read_checkpoint(
        firststep / 'step00001-scheduled.state.json.gz', prepared.state,
        source_sha256=entry_manifest['provenance']['tgm_sha256'],
        settings_sha256=sha(entry / 'manifest.json'),
        observation_mode='sport_case3_firststep_scheduled')
    if steps != 1 or state.step_counter != 0:
        raise ValueError('Case-3 source first-step state counter')
    contact_raw = (firststep / 'step00001-scheduled.contact.f64le').read_bytes()
    if len(contact_raw) != COUNT * 8:
        raise ValueError('Case-3 source contact size')
    contact = struct.unpack(f'<{COUNT}d', contact_raw)
    history = AdaptiveHistory(**row['adaptive_history'])
    if (state.ramp != row['ramp'] or state.damping != row['damping'] or
            history.counter != 98001 or
            control['carried_case2_display_counter'] != 100):
        raise ValueError('Case-3 source first-step controls')
    source = provenance(ROOT, entry / 'manifest.json', firststep / 'manifest.json',
                        entry_manifest['provenance']['tgm_sha256'],
                        entry_manifest['provenance']['executable_sha256'],
                        backend=backend)
    return before, prepared, settings, state, contact, history, source, row


def _inputs(prepared, backend: str) -> dict:
    inputs = dict(prepared.assembly_inputs)
    if backend == 'compiled':
        folder = ROOT / 'tyres/output/reconstruction/native'
        inputs.update(bulk_force_kernel=NativeHexForce(folder / 'rf2_bulk.dll'),
                      stage_kernel=NativeQsaStages(folder / 'rf2_qsa_stages.dll'),
                      rsqrtss=load_rsqrtss(folder / 'rf2_sse.dll'))
    return inputs


def run(out: Path, checkpoint_out: Path, *, resume: Path | None,
        seconds: float, max_steps: int, backend: str,
        entry: Path = ENTRY, firststep: Path = FIRSTSTEP) -> dict:
    if (out.exists() or checkpoint_out.exists() or
            not 1. <= seconds <= 600. or
            type(max_steps) is not int or not 2 <= max_steps <= 30000 or
            backend not in ('python', 'compiled')):
        raise ValueError('Fresh outputs and bounded Case-3 controls required')
    started = monotonic()
    before, prepared, settings, initial_state, initial_contact, initial_history, source, first_row = _start(entry, firststep, backend)
    if resume is None:
        state, contact, history = initial_state, initial_contact, initial_history
        steps, display_counter = 1, DISPLAY_START
        rows = [dict(step=1, **first_row['computed_convergence'],
                     ramp=state.ramp, damping=state.damping,
                     adaptive_history=asdict(history))]
    else:
        state, contact, history, steps, display_counter, rows = load(
            resume, prepared.state, expected_source=source, count=COUNT)
    inputs = _inputs(prepared, backend)
    last_metric = None
    while steps < max_steps and monotonic() - started < seconds:
        result = nonaxisymmetric_step(
            state, assembly_inputs=inputs, gas=prepared.gas,
            step_factor=settings['step_factor'], time_scale=settings['time_scale_s'],
            auto_damping=True, goal_load=settings['goal_load_n'],
            capture_stages=False)
        state, contact = result.state, result.assembly.plane_magnitudes
        steps += 1
        last_metric = completion_metric(
            state.forces, total_mass=before['total_mass'],
            full_state_count=COUNT, section_count=SECTIONS, axisymmetric=False)
        update = adaptive_update(history, mean_force=last_metric.mean_force_norm,
                                 ramp=state.ramp,
                                 user_dt_multiplier=settings['step_factor'],
                                 round_to_int=round)
        history = update.history
        state = replace(state, ramp=update.ramp)
        if steps % 100 == 0:
            rows.append(dict(step=steps, combined_error=last_metric.combined_error,
                             threshold=last_metric.threshold,
                             progress_percent=last_metric.progress_percent,
                             ramp=state.ramp, damping=state.damping,
                             mean_force_norm=last_metric.mean_force_norm,
                             maximum_force_norm=last_metric.maximum_force_norm,
                             adaptive_history=asdict(history)))
            if last_metric.complete:
                break
            # Native Case-3 call size is 100. The following UI getter cadence
            # has not yet been captured at an intermediate Case-3 boundary.
            display_counter = (display_counter + 1) & 0xffffffff
            state, _, contact = refresh_observation(
                state, assembly_inputs=inputs, gas=prepared.gas)
            state, _, contact = refresh_observation(
                state, assembly_inputs=inputs, gas=prepared.gas)
    if steps == 1:
        raise ValueError('Case-3 time budget expired before a new source step')
    save(checkpoint_out, state, prepared.state, contact, history, steps,
         display_counter, rows, source=source, count=COUNT)
    restored = load(checkpoint_out, prepared.state,
                    expected_source=source, count=COUNT)
    if restored[3] != steps or restored[4] != display_counter:
        raise ValueError('Case-3 checkpoint readback differs')
    metric = completion_metric(state.forces, total_mass=before['total_mass'],
                               full_state_count=COUNT, section_count=SECTIONS,
                               axisymmetric=False)
    complete = bool(steps % 100 == 0 and metric.complete)
    report = dict(schema=1, kind='sport_case3_source_bounded',
                  identity=dict(entry_manifest_sha256=source['entry_manifest_sha256'],
                                firststep_manifest_sha256=source['firststep_manifest_sha256'],
                                tgm_sha256=source['tgm'],
                                executable_sha256=source['executable'],
                                backend=source['backend'],
                                accelerator_artifacts=source['accelerator_artifacts']),
                  steps=steps, global_scheduler_counter=history.counter,
                  display_counter=display_counter, complete=complete,
                  latest=asdict(metric), trend=rows,
                  elapsed_seconds=monotonic() - started,
                  checkpoint_manifest_sha256=sha(checkpoint_out / 'manifest.json'),
                  display_getter_policy='Hypothesis: each nonterminal 100-step Case-3 block increments display and invokes two force-only getters; no matching intermediate native packet',
                  scope='Independent full-3D Case 3 from native-validated first source step; partial trajectory is not a lookup matrix row')
    out.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n',
                   encoding='utf-8')
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--checkpoint-out', type=Path, required=True)
    parser.add_argument('--resume', type=Path)
    parser.add_argument('--seconds', type=float, default=240.)
    parser.add_argument('--max-steps', type=int, default=30000)
    parser.add_argument('--backend', choices=('python', 'compiled'), default='compiled')
    parser.add_argument('--entry', type=Path, default=ENTRY)
    parser.add_argument('--firststep', type=Path, default=FIRSTSTEP)
    args = parser.parse_args()
    report = run(args.out, args.checkpoint_out, resume=args.resume,
                 seconds=args.seconds, max_steps=args.max_steps,
                 backend=args.backend, entry=args.entry,
                 firststep=args.firststep)
    print(json.dumps(dict(steps=report['steps'],
                          global_scheduler_counter=report['global_scheduler_counter'],
                          complete=report['complete'],
                          error=report['latest']['combined_error'],
                          elapsed_seconds=report['elapsed_seconds'])))


if __name__ == '__main__':
    main()
