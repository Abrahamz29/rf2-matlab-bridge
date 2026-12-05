"""Compare already generated source Patch case records to retained native packets.

This program cannot feed native values back into the Source Patch producer.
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
from compare_sport_patch_raw_to_processed import _spans

NATIVE = ROOT / 'tyres/output/reconstruction/sport225-patch-raw-20261130-18132'
PROCESSED = ROOT / 'tyres/output/reconstruction/sport225-onepoint-patch-case0-20261130'
FINAL = ROOT / 'tyres/output/reconstruction/sport225-final-idle-lookup-patch-20261205-run1'


def compare(source_dir: Path, native_dir: Path = NATIVE,
            processed_dir: Path = PROCESSED,
            final_dir: Path = FINAL) -> dict:
    report = json.loads((source_dir / 'report.json').read_text())
    count = report['completed_tests']
    if report['kind'] != 'sport225_source_patch_case0' or \
            report['input_origin'] != 'source_native_seeded' or \
            report['complete'] != (count == 10) or not 0 <= count <= 10:
        raise ValueError('Completed source producer identity/status differs')
    raw_path = source_dir / 'raw-source-records.f64le'
    if sha(raw_path) != report['raw_record_sha256']:
        raise ValueError('Source raw records digest differs')
    raw = raw_path.read_bytes()
    if len(raw) != count * 49 * 13 * 4 * 8:
        raise ValueError('Source raw record dimensions differ')
    native_manifest = json.loads((native_dir / 'manifest.json').read_text())
    processed_manifest = json.loads((processed_dir / 'manifest.json').read_text())
    if native_manifest['tgm_sha256'] != report['tgm_sha256'] or \
            any(native_manifest[k] != processed_manifest[k] for k in
                ('source_sha256', 'tgm_sha256', 'compact_lookup_sha256')):
        raise ValueError('Native raw/processed/TGM identity differs')
    matches = [0, 0, 0]
    maximum = [0., 0., 0.]
    headers = [0, 0]
    for test in range(count):
        packet_path = native_dir / f'test-{test+5}.bin'
        meta = json.loads((native_dir / f'test-{test+5}-ranges.json').read_text())
        packet = packet_path.read_bytes()
        if sha(packet_path) != meta['sha256'] or meta['case_index'] != 0 or \
                native_manifest['tests'][test] != {'id': test + 5,
                                                   'sha256': meta['sha256']}:
            raise ValueError('Native raw packet identity differs')
        spans = _spans(meta, packet)
        native_raw = spans['post_record_samples']
        source_row = report['test_records'][test]
        native_header = spans['post_record_header']
        for i, value in enumerate(source_row['header_first16']):
            headers[0] += struct.pack('<d', value) == native_header[i*8:i*8+8]
            headers[1] += 1
        for n in range(49):
            for c in range(13):
                for field in range(3):
                    source_offset = (((test*49+n)*13+c)*4+field)*8
                    native_offset = ((n*13+c)*4+field)*8
                    s = raw[source_offset:source_offset+8]
                    t = native_raw[native_offset:native_offset+8]
                    matches[field] += s == t
                    maximum[field] = max(maximum[field], abs(
                        struct.unpack('<d', s)[0] - struct.unpack('<d', t)[0]))
    result = dict(kind='sport225_source_patch_case0_native_oracle',
                  source_report_sha256=sha(source_dir / 'report.json'),
                  source_only=False, completed_tests=count,
                  raw_fields_0_2_exact=matches,
                  raw_fields_0_2_total_each=count*49*13,
                  raw_fields_0_2_max_absolute_error=maximum,
                  header_first16_exact=headers[0],
                  header_first16_total=headers[1])
    if count == 10:
        for filename, key in (
            ('patch-r16.f64le', 'patch_r_sha256'),
            ('patch-d49x12x13.f32le', 'patch_d_sha256'),
            ('processed-10x49x13x4.f64le', 'processed_record_sha256')):
            if sha(source_dir / filename) != report[key]:
                raise ValueError(f'Source {filename} digest differs')
        meta = json.loads((processed_dir / 'patch-ranges.json').read_text())
        packet = (processed_dir / 'patch.bin').read_bytes()
        if sha(processed_dir / 'patch.bin') != processed_manifest['observation']['raw_sha256'] or \
                meta.get('sha256') != processed_manifest['observation']['raw_sha256']:
            raise ValueError('Old processed native packet SHA differs')
        spans = _spans(meta, packet)
        generated = (source_dir / 'processed-10x49x13x4.f64le').read_bytes()
        native = b''.join(spans[f'record_samples_{i}'] for i in range(10))
        result['processed_doubles_exact'] = sum(
            generated[i:i+8] == native[i:i+8] for i in range(0, len(native), 8))
        result['processed_doubles_total'] = len(native)//8
        result['patch_d_bitwise_exact'] = (
            (source_dir / 'patch-d49x12x13.f32le').read_bytes() == spans['patch_d'])
        result['patch_r0_bitwise_exact'] = (
            (source_dir / 'patch-r16.f64le').read_bytes()[:8] ==
            spans['qsa_contact_controls'][0x20:0x28])
        result['patch_r_native_observed_fields'] = 1
        final_manifest = json.loads((final_dir / 'manifest.json').read_text())
        if (sha(final_dir / 'report.json') != final_manifest['report_sha256'] or
                final_manifest['tgm_sha256'] != report['tgm_sha256'] or
                final_manifest['source_sha256'] != native_manifest['source_sha256']):
            raise ValueError('Final native snapshot identity differs')
        for filename in ('patch_r11.bin', 'patch_d_case00.bin'):
            if sha(final_dir / filename) != final_manifest['raw_files'][filename]:
                raise ValueError(f'Final native {filename} digest differs')
        source_r = struct.unpack('<16d', (source_dir / 'patch-r16.f64le').read_bytes())
        native_r = struct.unpack_from('<16d', (final_dir / 'patch_r11.bin').read_bytes())
        result['final_patch_r16'] = [dict(index=i, source=s, native=n,
                                           exact=struct.pack('<d', s) == struct.pack('<d', n),
                                           absolute_error=abs(s-n),
                                           relative_error=(abs(s-n)/abs(n) if n != 0. else None))
                                     for i, (s,n) in enumerate(zip(source_r,native_r))]
        result['final_patch_r_exact_fields'] = sum(row['exact'] for row in result['final_patch_r16'])
        source_d_bytes = (source_dir / 'patch-d49x12x13.f32le').read_bytes()
        native_d_bytes = (final_dir / 'patch_d_case00.bin').read_bytes()
        if len(source_d_bytes) != len(native_d_bytes) or len(native_d_bytes) != 49*12*13*4:
            raise ValueError('Final native/source PatchD dimensions differ')
        source_d = struct.unpack('<7644f', source_d_bytes)
        native_d = struct.unpack('<7644f', native_d_bytes)
        deltas = tuple(abs(s-n) for s,n in zip(source_d,native_d))
        native_scale = max(abs(n) for n in native_d)
        native_rms = math.sqrt(sum(n*n for n in native_d)/len(native_d))
        result['final_patch_d'] = dict(
            bitwise_exact=source_d_bytes == native_d_bytes,
            exact_float32_values=sum(source_d_bytes[i:i+4] == native_d_bytes[i:i+4]
                                     for i in range(0,len(source_d_bytes),4)),
            total_float32_values=len(source_d),
            max_absolute_error=max(deltas),
            rms_absolute_error=math.sqrt(sum(d*d for d in deltas)/len(deltas)),
            max_error_over_native_max=(max(deltas)/native_scale if native_scale else None),
            rms_error_over_native_rms=(math.sqrt(sum(d*d for d in deltas)/len(deltas))/native_rms
                                       if native_rms else None),
            native_max_abs=native_scale,
            native_rms=native_rms)
        result['final_native_manifest_sha256'] = sha(final_dir / 'manifest.json')
    return result


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, required=True)
    p.add_argument('--native', type=Path, default=NATIVE)
    p.add_argument('--processed', type=Path, default=PROCESSED)
    p.add_argument('--final', type=Path, default=FINAL)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    if a.out.exists():
        p.error('Choose a fresh report path')
    result = compare(a.source, a.native, a.processed, a.final)
    a.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps({key: value for key, value in result.items()
                      if key.endswith('_exact') or key == 'completed_tests'}))


if __name__ == '__main__':
    main()
