"""Compare a migrated V3 checkpoint with unchanged Fast from its old parent."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.reconstruction.qsa_fast_backend import FastQsaBackend
from tyres.reconstruction.qsa_geometry import geometry_from_tgm
from tyres.reconstruction.qsa_patch_source_setup import prepare_patch_source_test
from tyres.reconstruction.qsa_patch_contact_solver import advance_patch_contact
from tyres.reconstruction.native_bulk_batch import NativeBulkBatch
from tyres.reconstruction.native_qsa_stages import NativeQsaStages
from tyres.reconstruction.tgm_input import load_tgm
from tyres.tools.patch_contact_checkpoint import load
from tyres.tools.solve_patch_contact_bounded import _records
from tyres.tools.solve_patch_contact_fast_bounded import _raw_inputs
from tyres.tools.verify_patch_fast_v2 import compare, sha


def run(a):
    parent_report = json.loads(a.parent_report.read_text())
    block_report = json.loads(a.block_report.read_text())
    old_prov, new_prov = parent_report['provenance'], block_report['provenance']
    if (new_prov['backend'] != 'fast_block_v3' or
            old_prov['backend'] != 'fast' or
            new_prov['migration_parent_fast']['manifest_sha256'] !=
            sha(a.parent_checkpoint / 'manifest.json')):
        raise ValueError('Fast→Block migration provenance mismatch')
    for relative, expected in new_prov['source_files'].items():
        if sha(ROOT / relative) != expected:
            raise ValueError(f'Block source changed: {relative}')
    native = ROOT / 'tyres/output/reconstruction/native'
    for name, expected in new_prov['binary_sha256'].items():
        if sha(native / name) != expected:
            raise ValueError(f'Block binary changed: {name}')
    if sha(native / 'rf2_qsa_fast_block_v3_checked.build.json') != \
            new_prov['block_build_sha256']:
        raise ValueError('Block build manifest changed')
    for name, path in [('tgm', a.tgm), ('grid', a.grid),
                       ('controls', a.controls), ('history', a.history)]:
        if sha(path) != new_prov[name + '_sha256']:
            raise ValueError(f'Migration {name} changed')
    model = load_tgm(a.tgm).require_valid()
    axes = tuple(model.axes[key] for key in
                 ('GaugePressure', 'CarcassTemperature', 'RotationSquared'))
    records, _ = _records(a.grid, counts=tuple(map(len, axes)),
                          nodes=len(geometry_from_tgm(model)))
    base, _ = _raw_inputs(a.controls, a.history)
    prepared, settings, _ = prepare_patch_source_test(model, base,
        structural_records=records, case=parent_report['case'],
        test=parent_report['test'], normal=(0., 1., 0.))
    parent = load(a.parent_checkpoint, prepared.state,
                  expected_provenance=old_prov)
    block = load(a.block_checkpoint, prepared.state,
                 expected_provenance=new_prov)
    if parent[3] != parent_report['steps'] or block[3] != block_report['steps']:
        raise ValueError('Checkpoint/report step mismatch')
    inputs = {**prepared.assembly_inputs,
        'stage_kernel': NativeQsaStages(native / 'rf2_qsa_stages.dll'),
        'bulk_batch_kernel': NativeBulkBatch(native / 'rf2_bulk_batch.dll')}
    old = FastQsaBackend(native / 'rf2_qsa_fast.dll',
                         state=parent[0], assembly_inputs=inputs)
    reference = advance_patch_contact(parent[0], parent[1], parent[2],
        assembly_inputs=inputs, gas=prepared.gas,
        step_factor=settings['step_factor'],
        time_scale_s=settings['time_scale_s'],
        goal_load_n=settings['goal_load_n'], steps_done=parent[3],
        step_limit=block[3], deadline_seconds=300.,
        step_function=old.step, force_getter=old.observe,
        getters_per_block=parent_report['getters_per_block'])
    difference = compare((reference.state, reference.contact,
                          reference.history, reference.steps), block)
    return {'schema': 1, 'parent_steps': parent[3],
            'block_steps': block[3], 'parent_manifest_sha256':
                sha(a.parent_checkpoint / 'manifest.json'),
            'block_manifest_sha256': sha(a.block_checkpoint / 'manifest.json'),
            'roundtrip_and_reference_all_fields_bitwise_equal': difference is None,
            'first_difference': difference,
            'reference_getter_calls': reference.getter_calls,
            'block_report_complete': block_report['complete']}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('parent_report', 'parent_checkpoint', 'block_report',
                 'block_checkpoint', 'tgm', 'grid', 'controls', 'history', 'out'):
        p.add_argument('--' + name.replace('_', '-'), type=Path, required=True)
    a = p.parse_args()
    if a.out.exists():
        p.error('Fresh output path required')
    result = run(a)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps(result, indent=2))
    if not result['roundtrip_and_reference_all_fields_bitwise_equal']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
