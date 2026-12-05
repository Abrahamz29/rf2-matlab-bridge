"""Compare final native PatchR volume coefficients with the source cubic fit.

The recorded 110 F/V pairs are the only fit inputs. Native PatchR and Lookup
words are used strictly as post-computation oracles.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tyres.reconstruction.qsa_volume import fit_patch_volume
from tyres.reconstruction.tgm_input import load_tgm

TGM = ROOT / 'tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm'
CAPTURE = ROOT / 'tyres/output/reconstruction/sport225-final-idle-lookup-patch-20261205-run1/report.json'


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(capture_path: Path) -> dict:
    capture = json.loads(capture_path.read_text())
    if (capture.get('kind') != 'sport225_final_idle_lookup_patch' or
            capture.get('read_process_memory_only') is not True or
            capture.get('two_read_identity_and_payload_exact') is not True or
            capture.get('automated_id_raw') != 114 or
            capture.get('tgm_sha256') != sha(TGM)):
        raise ValueError('Final capture identity/completeness')
    folder = capture_path.parent
    raw_files = {'lookup_record.bin': capture['lookup_record_sha256'],
                 'patch_r11.bin': capture['patch_r11_sha256'],
                 'patch_test_headers110.bin': capture['patch_test_headers110_sha256']}
    for name, expected in raw_files.items():
        if sha(folder / name) != expected:
            raise ValueError(f'Raw capture changed: {name}')
    raw_headers = (folder / 'patch_test_headers110.bin').read_bytes()
    raw_r = (folder / 'patch_r11.bin').read_bytes()
    raw_lookup = (folder / 'lookup_record.bin').read_bytes()
    if (len(raw_headers) != 110 * 0xb8 or len(raw_r) != 176 * 8 or
            len(raw_lookup) != 220 * 8):
        raise ValueError('Final raw capture shape')
    r_values = struct.unpack('<176d', raw_r)
    for case in capture['patch_d_cases']:
        name = f"patch_d_case{case['case']:02d}.bin"
        if sha(folder / name) != case['sha256']:
            raise ValueError(f'Raw PatchD changed: {name}')
    model = load_tgm(TGM).require_valid()
    axes = tuple(model.axes[key] for key in
                 ('GaugePressure', 'CarcassTemperature', 'RotationSquared'))
    if any(len(axis) != 1 for axis in axes):
        raise ValueError('Expected one-point axis geometry')
    query = tuple(axis[0] for axis in axes)
    pairs = capture['patch_test_load_volume110']
    saved = capture['patch_r11x16']
    header = capture['lookup_header24']
    if len(pairs) != 110 or len(saved) != 11 or len(header) != 24:
        raise ValueError('Final capture shape')
    rows = []
    for case in range(11):
        samples = tuple(struct.unpack_from('<dd', raw_headers,
                        (case*10+test)*0xb8 + 0x88) for test in range(10))
        if any(not math.isfinite(f) or not math.isfinite(v) for f, v in samples):
            raise ValueError('Nonfinite F/V test pair')
        fit = fit_patch_volume(samples)
        comparison = []
        for offset, computed in enumerate(fit['patch_r10_13']):
            oracle_bits = raw_r[(case*16+10+offset)*8:(case*16+11+offset)*8].hex()
            bits = struct.pack('<d', computed).hex()
            comparison.append({'index': 10+offset, 'computed': computed,
                               'computed_bits_le_hex': bits,
                               'native_bits_le_hex': oracle_bits,
                               'bits_equal': bits == oracle_bits})
        rows.append({'case': case, 'fit_status': fit['solve'].status,
                     'selected_tests': list(fit['sample_indices']),
                     'fallback_used': fit['solve'].status != 0,
                     'comparison': comparison,
                     'all_four_bits_equal': all(row['bits_equal'] for row in comparison)})
    coordinates = [tuple(r_values[case*16+index] for index in (2, 3, 4))
                   for case in range(7)]
    if any(coordinate != query for coordinate in coordinates):
        raise ValueError('Case coordinate differs from one-point query')
    positive = {str(case): r_values[case*16+10] > 0 for case in (0, 2, 4, 6)}
    branch = positive['0'] and any(positive[str(case)] for case in (2, 4, 6))
    observed_bits = [f'0x{struct.unpack_from("<Q", raw_lookup, index*8)[0]:016x}'
                     for index in (9, 10, 11)]
    observed_nan = all(math.isnan(struct.unpack_from('<d', raw_lookup, index*8)[0])
                       for index in (9, 10, 11))
    result = {'kind': 'sport225_final_native_patch_volume_source_fit',
              'capture_report_sha256': sha(capture_path),
              'source_fit_module_sha256': sha(ROOT / 'tyres/reconstruction/qsa_volume.py'),
              'producer_sha256': sha(Path(__file__)),
              'tgm_sha256': sha(TGM), 'raw_files_sha256': raw_files,
              'case_fits': rows,
              'all_44_coefficients_bit_exact': all(row['all_four_bits_equal'] for row in rows),
              'onepoint_query': query, 'case0_to6_coordinates': coordinates,
              'positive_r10': positive,
              'native_divsd_zero_over_zero_branch_taken': branch,
              'lookup_header9_11_bits_u64_hex': observed_bits,
              'lookup_header9_11_all_nan': observed_nan,
              'scope': 'Recorded native F/V to source fit; source Patch trajectories remain separate'}
    if not result['all_44_coefficients_bit_exact'] or not branch or not observed_nan:
        raise ValueError('Final Patch volume parity/branch failed')
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--capture', type=Path, default=CAPTURE)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError('Fresh report required')
    result = build(args.capture.resolve())
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps({key: result[key] for key in
                      ('all_44_coefficients_bit_exact',
                       'native_divsd_zero_over_zero_branch_taken',
                       'lookup_header9_11_bits_u64_hex')}))


if __name__ == '__main__':
    main()
