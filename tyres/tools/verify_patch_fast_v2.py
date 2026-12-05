"""Compare optional resident-array backend with the immutable Fast backend."""
from __future__ import annotations

import argparse
from dataclasses import fields, is_dataclass
import hashlib
import json
from pathlib import Path
import struct
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.reconstruction.qsa_fast_backend import FastQsaBackend
from tyres.reconstruction.qsa_fast_backend_v2 import FastQsaBackendV2
from tyres.reconstruction.qsa_geometry import geometry_from_tgm
from tyres.reconstruction.qsa_patch_source_setup import prepare_patch_source_test
from tyres.reconstruction.qsa_patch_contact_solver import advance_patch_contact
from tyres.reconstruction.native_bulk_batch import NativeBulkBatch
from tyres.reconstruction.native_qsa_stages import NativeQsaStages
from tyres.reconstruction.tgm_input import load_tgm
from tyres.tools.patch_contact_checkpoint import load
from tyres.tools.solve_patch_contact_bounded import _records
from tyres.tools.solve_patch_contact_fast_bounded import _raw_inputs


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def compare(a, b, path='progress'):
    if type(a) is not type(b):
        return f'{path}: types {type(a)} != {type(b)}'
    if is_dataclass(a):
        for field in fields(a):
            different = compare(getattr(a, field.name), getattr(b, field.name),
                                f'{path}.{field.name}')
            if different:
                return different
        return None
    if isinstance(a, (tuple, list)):
        if len(a) != len(b):
            return f'{path}: lengths {len(a)} != {len(b)}'
        for i, (x, y) in enumerate(zip(a, b)):
            different = compare(x, y, f'{path}[{i}]')
            if different:
                return different
        return None
    if isinstance(a, dict):
        if a.keys() != b.keys():
            return f'{path}: keys differ'
        for key in a:
            different = compare(a[key], b[key], f'{path}[{key!r}]')
            if different:
                return different
        return None
    if isinstance(a, float):
        return None if struct.pack('<d', a) == struct.pack('<d', b) else f'{path}: {a!r} != {b!r}'
    return None if a == b else f'{path}: {a!r} != {b!r}'


def run(args):
    report = json.loads(args.report.read_text())
    provenance = report['provenance']
    for relative, expected in provenance['source_files'].items():
        if sha(ROOT / relative) != expected:
            raise ValueError(f'Checkpoint source changed: {relative}')
    for name, expected in provenance['binary_sha256'].items():
        if sha(ROOT / 'tyres/output/reconstruction/native' / name) != expected:
            raise ValueError(f'Checkpoint binary changed: {name}')
    for name, path in [('tgm', args.tgm), ('grid', args.grid),
                       ('controls', args.controls), ('history', args.history)]:
        if sha(path) != provenance[name + '_sha256']:
            raise ValueError(f'Checkpoint {name} changed')
    model = load_tgm(args.tgm).require_valid()
    axes = tuple(model.axes[key] for key in
                 ('GaugePressure', 'CarcassTemperature', 'RotationSquared'))
    records, _ = _records(args.grid, counts=tuple(map(len, axes)),
                          nodes=len(geometry_from_tgm(model)))
    base, _ = _raw_inputs(args.controls, args.history)
    prepared, settings, _ = prepare_patch_source_test(model, base,
        structural_records=records, case=report['case'], test=report['test'],
        normal=(0., 1., 0.))
    state, contact, history, steps = load(args.checkpoint, prepared.state,
                                           expected_provenance=provenance)
    if steps != report['steps']:
        raise ValueError('Report/checkpoint step mismatch')
    native = ROOT / 'tyres/output/reconstruction/native'
    inputs = {**prepared.assembly_inputs,
              'stage_kernel': NativeQsaStages(native / 'rf2_qsa_stages.dll'),
              'bulk_batch_kernel': NativeBulkBatch(native / 'rf2_bulk_batch.dll')}
    results = []
    for delta in args.deltas:
        versions = []
        for cls in (FastQsaBackend, FastQsaBackendV2):
            start = perf_counter()
            backend = cls(native / 'rf2_qsa_fast.dll', state=state,
                          assembly_inputs=inputs)
            initialized = perf_counter() - start
            start = perf_counter()
            progress = advance_patch_contact(state, contact, history,
                assembly_inputs=inputs, gas=prepared.gas,
                step_factor=settings['step_factor'],
                time_scale_s=settings['time_scale_s'],
                goal_load_n=settings['goal_load_n'], steps_done=steps,
                step_limit=steps + delta, deadline_seconds=300.,
                step_function=backend.step, force_getter=backend.observe,
                getters_per_block=report['getters_per_block'])
            elapsed = perf_counter() - start
            versions.append((progress, initialized, elapsed))
        difference = compare(versions[0][0], versions[1][0])
        results.append({'delta': delta, 'start_steps': steps,
            'end_steps': versions[0][0].steps, 'stopped': versions[0][0].stopped,
            'getter_calls': versions[0][0].getter_calls,
            'all_fields_bitwise_equal': difference is None,
            'first_difference': difference,
            'baseline_initialize_s': versions[0][1],
            'v2_initialize_s': versions[1][1],
            'baseline_run_s': versions[0][2], 'v2_run_s': versions[1][2],
            'run_speedup': versions[0][2] / versions[1][2]})
    return {'schema': 1, 'checkpoint': str(args.checkpoint),
            'checkpoint_manifest_sha256': sha(args.checkpoint / 'manifest.json'),
            'backend_v2_sha256': sha(ROOT / 'tyres/reconstruction/qsa_fast_backend_v2.py'),
            'results': results, 'all_exact': all(row['all_fields_bitwise_equal'] for row in results)}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('report', 'checkpoint', 'tgm', 'grid', 'controls', 'history', 'out'):
        p.add_argument('--' + name, type=Path, required=True)
    p.add_argument('--deltas', type=int, nargs='+', default=[32, 33, 100])
    args = p.parse_args()
    if args.out.exists():
        p.error('Fresh output path required')
    result = run(args)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps(result['results'], indent=2))
    if not result['all_exact']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
