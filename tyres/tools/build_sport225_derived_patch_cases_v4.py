"""Materialize singleton-equivalent Patch R/D cases 2..6 from Case1 proof."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'tyres/tools')]
from capture_source_sport_case2_entry import sha
from certify_sport225_patch_singleton_equivalence_v1 import validate_certificate
from tyres.reconstruction.tgm_input import load_tgm

CERT=ROOT/'tyres/output/reconstruction/sport225-patch-singleton-equivalence-v1-complete-v2-20261205.json'


def build(certificate_path: Path, out_dir: Path) -> dict:
    cert=validate_certificate(certificate_path)
    if (cert['certified'] is not True or
            cert['kind']!='sport225_patch_singleton_deterministic_equivalence' or
            cert['no_new_checkpoints'] is not True or
            [row['case'] for row in cert['derived_cases']]!=list(range(1,7))):
        raise ValueError('Certified singleton equivalence for cases1..6 required')
    representative=Path(cert['source_rd_dir'])
    source_report=json.loads((representative/'report.json').read_text())
    if (source_report['case']!=1 or source_report['complete'] is not True or
            sha(representative/'report.json')!=cert['source_rd_report_sha256']):
        raise ValueError('Representative Case1 Source R/D report differs')
    r=(representative/'patch-r16.f64le').read_bytes()
    d=(representative/'patch-d49x12x13.f32le').read_bytes()
    if (len(r),len(d),sha(representative/'patch-r16.f64le'),
            sha(representative/'patch-d49x12x13.f32le')) != (
            128,30576,cert['derived_cases'][0]['patch_r_sha256'],
            cert['derived_cases'][0]['patch_d_sha256']):
        raise ValueError('Representative R16/D7644 payload differs')
    model=load_tgm(Path(cert['tgm_path'])).require_valid()
    if model.sha256!=cert['tgm_sha256'] or \
            tuple(len(model.axes[k]) for k in
                  ('GaugePressure','CarcassTemperature','RotationSquared'))!=(1,1,1):
        raise ValueError('Pinned one-point TGM required')
    query=dict(gauge_pressure_pa=model.axes['GaugePressure'][0],
               carcass_temperature_k=model.axes['CarcassTemperature'][0],
               rotation_squared_rad2_s2=model.axes['RotationSquared'][0])
    if out_dir.exists():
        raise FileExistsError('Fresh derived output directory required')
    out_dir.mkdir(parents=True)
    certificate_hash=sha(certificate_path)
    results=[]
    for row in cert['derived_cases'][1:]:
        case=row['case']
        if (row['kind']!='deterministic_equivalence' or
                row['actual_source_solver_case'] is not False or
                row['patch_r_sha256']!=sha(representative/'patch-r16.f64le') or
                row['patch_d_sha256']!=sha(representative/'patch-d49x12x13.f32le')):
            raise ValueError(f'Case{case} equivalence payload differs')
        folder=out_dir/f'case{case}'
        folder.mkdir()
        (folder/'patch-r16.f64le').write_bytes(r)
        (folder/'patch-d49x12x13.f32le').write_bytes(d)
        report=dict(schema=1,kind='sport225_derived_patch_case_equivalence',
                    case=case,actual_representative_case=1,
                    origin='deterministic_equivalence',source_only=False,
                    grid_origin='source_native_seeded',
                    controller_origin='source_native_seeded',
                    actual_representative_converged_tests=10,
                    new_integrations=0,new_solver_checkpoints=0,
                    native_validations_in_derivation=0,
                    certificate_sha256=certificate_hash,
                    source_rd_report_sha256=cert['source_rd_report_sha256'],
                    source_rd_dir=str(representative),
                    tgm_sha256=model.sha256,physical_query=query,
                    patch_r_sha256=row['patch_r_sha256'],
                    patch_d_sha256=row['patch_d_sha256'],
                    source_volume_fit_coefficients=row['volume_fit_coefficients'],
                    cycle_entry_counter=row['cycle_entry_counter'],
                    cycle_exit_counter=row['cycle_exit_counter'],
                    per_test_counters=row['per_test_counters'],
                    representative_test_report_sha256=[x['report_sha256']
                                                       for x in cert['base_case1_tests']],
                    producer_sha256=sha(Path(__file__)),
                    limitation='Deterministic physical equivalence from Case1; no independent Case2..6 source integration or native validation.')
        (folder/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
        results.append(dict(case=case,report_sha256=sha(folder/'report.json'),
                            patch_r_sha256=row['patch_r_sha256'],
                            patch_d_sha256=row['patch_d_sha256']))
    manifest=dict(schema=1,kind='sport225_derived_patch_cases_v4',
                  certificate_sha256=certificate_hash,
                  source_rd_report_sha256=cert['source_rd_report_sha256'],
                  cases=results,actual_representative_case=1,
                  derived_cases=list(range(2,7)),new_integrations=0,
                  producer_sha256=sha(Path(__file__)))
    (out_dir/'manifest.json').write_text(json.dumps(manifest,indent=2,allow_nan=False)+'\n')
    return manifest


def main() -> None:
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--certificate',type=Path,default=CERT)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    result=build(a.certificate,a.out)
    print(json.dumps({'cases':result['derived_cases'],
                      'new_integrations':result['new_integrations']}))


if __name__=='__main__':main()
