"""Post-production R16/D oracle for one Sport225 Patch case 0..10."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]
from capture_source_sport_case2_entry import sha

FINAL = ROOT / 'tyres/output/reconstruction/sport225-final-idle-lookup-patch-20261205-run1'


def compare(source_dir: Path, final_dir: Path = FINAL) -> dict:
    report = json.loads((source_dir / 'report.json').read_text())
    case = report['case']
    if report['kind'] != 'sport225_source_patch_case' or case not in range(11) or \
            not report['complete'] or report['completed_tests'] != 10 or \
            report['input_origin'] != 'source_native_seeded':
        raise ValueError('Completed V2 source case required')
    for filename, key in (
        ('patch-r16.f64le', 'patch_r_sha256'),
        ('patch-d49x12x13.f32le', 'patch_d_sha256'),
        ('processed-10x49x13x4.f64le', 'processed_record_sha256')):
        if sha(source_dir / filename) != report[key]:
            raise ValueError(f'Source {filename} digest differs')
    native_manifest = json.loads((final_dir / 'manifest.json').read_text())
    if sha(final_dir / 'report.json') != native_manifest['report_sha256'] or \
            native_manifest['tgm_sha256'] != report['tgm_sha256']:
        raise ValueError('Final native snapshot/TGM identity differs')
    r_path = final_dir / 'patch_r11.bin'
    d_name = f'patch_d_case{case:02d}.bin'
    d_path = final_dir / d_name
    for path in (r_path, d_path):
        if sha(path) != native_manifest['raw_files'][path.name]:
            raise ValueError(f'Native {path.name} digest differs')
    source_r = struct.unpack('<16d', (source_dir / 'patch-r16.f64le').read_bytes())
    native_r = struct.unpack_from('<16d', r_path.read_bytes(), case*16*8)
    source_d_bytes = (source_dir / 'patch-d49x12x13.f32le').read_bytes()
    native_d_bytes = d_path.read_bytes()
    if len(source_d_bytes) != len(native_d_bytes) or len(native_d_bytes) != 7644*4:
        raise ValueError('PatchD dimensions differ')
    source_d = struct.unpack('<7644f', source_d_bytes)
    native_d = struct.unpack('<7644f', native_d_bytes)
    deltas = tuple(abs(s-n) for s,n in zip(source_d,native_d))
    native_max = max(abs(n) for n in native_d)
    native_rms = math.sqrt(sum(n*n for n in native_d)/len(native_d))
    error_rms = math.sqrt(sum(d*d for d in deltas)/len(deltas))
    r_rows = [dict(index=i, source=s, native=n,
                   exact=struct.pack('<d',s)==struct.pack('<d',n),
                   absolute_error=abs(s-n),
                   relative_error=abs(s-n)/abs(n) if n != 0. else None)
              for i,(s,n) in enumerate(zip(source_r,native_r))]
    return dict(kind='sport225_source_patch_case_v2_native_oracle', case=case,
                source_report_sha256=sha(source_dir / 'report.json'),
                native_manifest_sha256=sha(final_dir / 'manifest.json'),
                patch_r16=r_rows, patch_r_exact_fields=sum(x['exact'] for x in r_rows),
                patch_d=dict(exact_float32_values=sum(source_d_bytes[i:i+4]==native_d_bytes[i:i+4]
                                                 for i in range(0,len(source_d_bytes),4)),
                             total_float32_values=7644,
                             max_absolute_error=max(deltas),
                             rms_absolute_error=error_rms,
                             max_error_over_native_max=max(deltas)/native_max if native_max else None,
                             rms_error_over_native_rms=error_rms/native_rms if native_rms else None,
                             native_max_abs=native_max, native_rms=native_rms))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, required=True)
    p.add_argument('--final', type=Path, default=FINAL)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    if a.out.exists():
        p.error('Choose a fresh report path')
    result = compare(a.source,a.final)
    a.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps({'case':result['case'], 'r_exact':result['patch_r_exact_fields'],
                      'd_exact':result['patch_d']['exact_float32_values']}))


if __name__ == '__main__':
    main()
