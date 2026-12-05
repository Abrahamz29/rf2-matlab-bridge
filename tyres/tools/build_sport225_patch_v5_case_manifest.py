"""Inventory genuine converged V5 Patch tests for Cases7..10 R/D production.

Only complete ten-test case groups become `entries`. Partial groups remain an
inventory. This uses the shared source-report manifest schema for the R/D
producer, but is deliberately not a Case0..6 volume-fit input.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'tyres/tools')]
from capture_source_sport_case2_entry import sha
from build_sport225_source_patch_volume import source_sample
from build_sport225_source_lookup_precursor import rim_volume_from_tgm
from certify_sport225_patch_singleton_equivalence_v1 import validate_certificate
from tyres.reconstruction.qsa_geometry import geometry_from_tgm
from tyres.reconstruction.tgm_input import load_tgm

JOURNAL=ROOT/'tyres/output/reconstruction/sport225-patch-cases7to10-block-v5-20261205/journal.json'


def build(journal_path: Path=JOURNAL) -> dict:
    journal_path=Path(journal_path).resolve()
    if not journal_path.is_relative_to(ROOT):
        raise ValueError('V5 journal must be inside workspace')
    journal_bytes=journal_path.read_bytes()
    journal=json.loads(journal_bytes)
    if journal.get('schema')!=1 or not isinstance(journal.get('completed'),list):
        raise ValueError('V5 series journal schema required')
    args=journal['args']
    cert_path=Path(args['certificate']).resolve()
    cert=validate_certificate(cert_path)
    if (cert.get('certified') is not True or
            args.get('certificate_sha256')!=sha(cert_path) or
            args.get('tgm_sha256')!=cert['tgm_sha256'] or
            args.get('grid_sha256')!=cert['grid_sha256'] or
            args.get('series_source_sha256')!=sha(ROOT/'tyres/tools/run_sport_patch_cases7_10_block_v5_series.py') or
            args.get('handoff_source_sha256')!=sha(ROOT/'tyres/tools/prepare_sport_patch_next_block_v5.py') or
            args.get('solver_source_sha256')!=sha(ROOT/'tyres/tools/solve_patch_contact_fast_block_v5_bounded.py')):
        raise ValueError('V5 journal/certificate/source identity differs')
    model=load_tgm(Path(args['tgm'])).require_valid()
    grid=Path(args['grid'])
    if model.sha256!=cert['tgm_sha256'] or sha(grid)!=cert['grid_sha256']:
        raise ValueError('V5 TGM/grid identity differs')
    initial=Path(args['initial_entry'])
    first=json.loads((initial/'manifest.json').read_text())
    if (sha(initial/'manifest.json')!=args['initial_entry_manifest_sha256'] or
            first.get('entry_derivation')!='certified_equivalence' or
            first.get('certification_sha256')!=sha(cert_path)):
        raise ValueError('Certified V5 initial entry differs')
    geometry=geometry_from_tgm(model)
    inner_x=tuple(x.inner[0] for x in geometry)
    rim=rim_volume_from_tgm(model)
    grouped={case:[] for case in range(7,11)}
    expected=(7,0)
    for row in journal['completed']:
        case,test=row['case'],row['test']
        if (case,test)!=expected or case not in grouped:
            raise ValueError('Completed V5 tests must be consecutive')
        report_path=Path(row['report']).resolve()
        checkpoint=Path(row['checkpoint']).resolve()
        entry=Path(row['entry']).resolve()
        if (not all(p.is_relative_to(ROOT) for p in (report_path,checkpoint,entry)) or
                report_path.with_suffix('.checkpoint')!=checkpoint):
            raise ValueError('V5 report/checkpoint/entry path differs')
        report=json.loads(report_path.read_text())
        manifest=json.loads((checkpoint/'manifest.json').read_text())
        entry_meta=json.loads((entry/'manifest.json').read_text())
        if ((report.get('case'),report.get('test'),report.get('backend'),
             report.get('complete'),report.get('stopped')) !=
            (case,test,'fast_block_v5',True,'converged_block') or
            report.get('source_only') is not False or
            manifest.get('provenance')!=report.get('provenance') or
            report['provenance'].get('entry_manifest_sha256')!=sha(entry/'manifest.json') or
            report['provenance'].get('certification_sha256')!=sha(cert_path) or
            entry_meta.get('certification_sha256')!=sha(cert_path) or
            (entry_meta.get('next_case'),entry_meta.get('next_test'))!=(case,test) or
            entry_meta.get('entry_derivation')!=
                ('certified_equivalence' if (case,test)==(7,0) else 'real_v5_predecessor')):
            raise ValueError(f'Case{case}/Test{test} real V5 completion/lineage differs')
        checked=source_sample(report_path,case=case,test=test,
            model=model,inner_x=inner_x,rim_volume=rim)
        grouped[case].append(dict(case=case,test=test,
            report=report_path.relative_to(ROOT).as_posix(),
            report_sha256=checked['report_sha256'],
            checkpoint_manifest_sha256=checked['checkpoint_manifest_sha256'],
            entry_manifest_sha256=sha(entry/'manifest.json'),
            entry_derivation=entry_meta['entry_derivation'],
            certification_sha256=sha(cert_path),
            steps=checked['steps'],residual_n=checked['residual_n']))
        expected=(case+1,0) if test==9 else (case,test+1)
    complete=[case for case,rows in grouped.items() if len(rows)==10]
    entries=[{k:row[k] for k in ('case','test','report','report_sha256',
                                'checkpoint_manifest_sha256')}
             for case in complete for row in grouped[case]]
    inventory={str(case):dict(completed_tests=len(grouped[case]),
                              missing_tests=list(range(len(grouped[case]),10)),
                              observed_rows=grouped[case])
               for case in range(7,11)}
    return dict(schema=1,kind='sport225_source_patch_volume_input',
        purpose='PatchR/D Cases7..10 only',
        do_not_pass_to_volume_0_6=True,
        input_origin='source_native_seeded',source_only=False,
        entries=entries,complete_cases=complete,
        missing_tests_by_case={str(case):inventory[str(case)]['missing_tests']
                               for case in range(7,11)},
        inventory=inventory,
        tgm_sha256=model.sha256,structural_grid_sha256=sha(grid),
        certificate_sha256=sha(cert_path),
        certificate_path=str(cert_path),
        initial_entry_manifest_sha256=sha(initial/'manifest.json'),
        v5_journal_snapshot_sha256=hashlib.sha256(journal_bytes).hexdigest(),
        producer_sha256=sha(Path(__file__)),
        limitation='Only genuine converged V5 tests become full ten-test R/D inputs; no Case0..6 volume-fit claim.')


def main() -> None:
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--journal',type=Path,default=JOURNAL)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    if a.out.exists():p.error('Choose a fresh manifest path')
    result=build(a.journal)
    a.out.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    print(json.dumps({'complete_cases':result['complete_cases'],
                      'missing_tests_by_case':result['missing_tests_by_case']}))


if __name__=='__main__':main()
