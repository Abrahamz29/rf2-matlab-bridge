"""Compare a completed source singleton diagnostic record to the final oracle.

Native bytes are read only after production. Exact NaN bits are compared
without interpreting a diagnostic nonfinite record as a usable runtime TGM.
"""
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


def compare(source: Path, native: Path = FINAL) -> dict:
    report_path = source / 'report.json'
    report = json.loads(report_path.read_text())
    source_path = source / 'lookup-record220.f64le'
    manifest_path = native / 'manifest.json'
    manifest = json.loads(manifest_path.read_text())
    native_path = native / 'lookup_record.bin'
    if (report.get('kind') != 'sport225_source_singleton_lookup_by_equivalence' or
            report.get('complete_diagnostic_record') is not True or
            report.get('finite_record') is not False or
            report.get('suitable_for_runtime') is not False or
            report.get('record_words') != 220 or
            report.get('record_sha256') != sha(source_path) or
            manifest['report_sha256'] != sha(native / 'report.json') or
            manifest['tgm_sha256'] != report['tgm_sha256'] or
            manifest['raw_files']['lookup_record.bin'] != sha(native_path)):
        raise ValueError('Completed source/final oracle identity differs')
    source_raw, native_raw = source_path.read_bytes(), native_path.read_bytes()
    if len(source_raw) != 1760 or len(native_raw) != 1760:
        raise ValueError('Two 220-binary64 Lookup records required')
    source_values = struct.unpack('<220d', source_raw)
    native_values = struct.unpack('<220d', native_raw)
    rows = []
    for index, (s, n) in enumerate(zip(source_values, native_values)):
        finite = math.isfinite(s) and math.isfinite(n)
        rows.append(dict(index=index,
                         source=s if math.isfinite(s) else None,
                         native=n if math.isfinite(n) else None,
                         source_bits=f'0x{struct.unpack_from("<Q", source_raw, index*8)[0]:016x}',
                         native_bits=f'0x{struct.unpack_from("<Q", native_raw, index*8)[0]:016x}',
                         bitwise_equal=source_raw[index*8:(index+1)*8] ==
                                        native_raw[index*8:(index+1)*8],
                         finite_absolute_error=abs(s-n) if finite else None,
                         finite_relative_error=(abs(s-n)/abs(n)) if finite and n != 0. else None))
    groups = {name: dict(words=hi-lo,
                         exact_words=sum(row['bitwise_equal'] for row in rows[lo:hi]))
              for name, lo, hi in (('header0_8', 0, 9),
                                  ('volume_header9_11', 9, 12),
                                  ('inverse_header12_23', 12, 24),
                                  ('profile24_219', 24, 220))}
    return dict(kind='sport225_source_singleton_final_lookup_oracle',
                source_report_sha256=sha(report_path),
                native_manifest_sha256=sha(manifest_path),
                source_record_sha256=sha(source_path),
                native_record_sha256=sha(native_path),
                real_integrated_contact_tests=report['real_integrated_contact_tests'],
                derived_case_indices=report['derived_case_indices'],
                total_words=220, exact_words=sum(row['bitwise_equal'] for row in rows),
                parts=groups, words=rows,
                limitation='Stored diagnostic word comparison; three NaNs do not form a finite production lookup')


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--native', type=Path, default=FINAL)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error('Choose a fresh comparison report')
    report = compare(args.source, args.native)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    print(json.dumps({'exact_words': report['exact_words'], 'parts': report['parts']}))


if __name__ == '__main__':
    main()
