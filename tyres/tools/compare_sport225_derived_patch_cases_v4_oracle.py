"""Compare certified derived R/D cases to native final snapshot, after derivation."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import struct
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'tyres/tools')]
from capture_source_sport_case2_entry import sha
from certify_sport225_patch_singleton_equivalence_v1 import validate_certificate

DERIVED=ROOT/'tyres/output/reconstruction/sport225-derived-patch-cases2to6-v4-20261205'
NATIVE=ROOT/'tyres/output/reconstruction/sport225-final-idle-lookup-patch-20261205-run1'


def compare(derived_dir: Path=DERIVED,native_dir: Path=NATIVE,
            certificate: Path | None=None) -> dict:
    manifest=json.loads((derived_dir/'manifest.json').read_text())
    if manifest.get('kind')!='sport225_derived_patch_cases_v4' or \
            manifest.get('derived_cases')!=list(range(2,7)) or \
            [row.get('case') for row in manifest.get('cases',[])]!=list(range(2,7)):
        raise ValueError('Five derived cases required')
    if certificate is None:
        raise ValueError('Explicit certificate path required')
    cert=validate_certificate(certificate)
    if not cert['certified'] or sha(certificate)!=manifest['certificate_sha256']:
        raise ValueError('Derived certificate identity differs')
    native_manifest=json.loads((native_dir/'manifest.json').read_text())
    if (sha(native_dir/'report.json')!=native_manifest['report_sha256'] or
            native_manifest['tgm_sha256']!=cert['tgm_sha256']):
        raise ValueError('Native final snapshot/TGM identity differs')
    r_path=native_dir/'patch_r11.bin'
    if sha(r_path)!=native_manifest['raw_files'][r_path.name]:
        raise ValueError('Native R block hash differs')
    native_r_all=r_path.read_bytes()
    rows=[]
    for row in manifest['cases']:
        case=row['case']
        folder=derived_dir/f'case{case}'
        report=json.loads((folder/'report.json').read_text())
        d_name=f'patch_d_case{case:02d}.bin'
        native_d_path=native_dir/d_name
        if (sha(folder/'report.json')!=row['report_sha256'] or
                report['case']!=case or
                report['origin']!='deterministic_equivalence' or
                report['actual_representative_case']!=1 or
                report['new_integrations']!=0 or
                report['certificate_sha256']!=sha(certificate) or
                sha(folder/'patch-r16.f64le')!=row['patch_r_sha256'] or
                sha(folder/'patch-d49x12x13.f32le')!=row['patch_d_sha256'] or
                sha(native_d_path)!=native_manifest['raw_files'][d_name]):
            raise ValueError(f'Case{case} source/native SHA or origin differs')
        s_r=struct.unpack('<16d',(folder/'patch-r16.f64le').read_bytes())
        n_r=struct.unpack_from('<16d',native_r_all,case*128)
        s_d_bytes=(folder/'patch-d49x12x13.f32le').read_bytes()
        n_d_bytes=native_d_path.read_bytes()
        if len(s_d_bytes)!=30576 or len(n_d_bytes)!=30576:
            raise ValueError('PatchD shape differs')
        s_d=struct.unpack('<7644f',s_d_bytes)
        n_d=struct.unpack('<7644f',n_d_bytes)
        errors=[abs(a-b) for a,b in zip(s_d,n_d)]
        norm=math.sqrt(sum(v*v for v in n_d)/7644)
        rms=math.sqrt(sum(v*v for v in errors)/7644)
        rows.append(dict(case=case,kind='post_derivation_native_oracle',
            source_report_sha256=row['report_sha256'],
            native_d_sha256=native_manifest['raw_files'][d_name],
            r_exact_fields=sum(struct.pack('<d',a)==struct.pack('<d',b)
                               for a,b in zip(s_r,n_r)),
            r_absolute_error_by_index=[abs(a-b) for a,b in zip(s_r,n_r)],
            d_exact_float32_values=sum(s_d_bytes[i:i+4]==n_d_bytes[i:i+4]
                                       for i in range(0,30576,4)),
            d_total_float32_values=7644,
            d_max_absolute_error_pa=max(errors),
            d_rms_absolute_error_pa=rms,
            d_rms_relative_native_rms=rms/norm if norm else None))
    return dict(schema=1,kind='sport225_derived_patch_cases_v4_native_oracle',
        derived_manifest_sha256=sha(derived_dir/'manifest.json'),
        certificate_sha256=sha(certificate),
        native_manifest_sha256=sha(native_dir/'manifest.json'),
        native_used_only_after_derivation=True,rows=rows)


def main() -> None:
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--derived',type=Path,default=DERIVED)
    p.add_argument('--native',type=Path,default=NATIVE)
    p.add_argument('--certificate',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    if a.out.exists():p.error('Choose a fresh report path')
    result=compare(a.derived,a.native,a.certificate)
    a.out.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    print(json.dumps([(x['case'],x['r_exact_fields'],x['d_exact_float32_values'],
                       x['d_max_absolute_error_pa']) for x in result['rows']]))


if __name__=='__main__':main()
