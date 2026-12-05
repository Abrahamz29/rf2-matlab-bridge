"""Posthoc Case7/Test1 warm-versus-cold F/V against hashed native headers."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.reconstruction.qsa_geometry import geometry_from_tgm
from tyres.reconstruction.tgm_input import load_tgm
from tyres.tools.build_sport225_source_lookup_precursor import rim_volume_from_tgm
from tyres.tools.build_sport225_source_patch_volume import source_sample

TGM = ROOT / 'tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm'
COLD = ROOT / ('tyres/output/reconstruction/'
               'sport225-patch-cases7to10-block-v6-20261205/'
               'case7-test1-v6-seg16.json')
WARM = ROOT / ('tyres/output/reconstruction/'
               'sport225-patch-case7-test1-warm-probe-v1-seg01-20261205.json')
NATIVE = ROOT / ('tyres/output/reconstruction/'
                 'sport225-final-idle-lookup-patch-20261205-run1')


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compare(*, tgm: Path = TGM, cold: Path = COLD,
            warm: Path = WARM, native: Path = NATIVE) -> dict:
    model = load_tgm(tgm).require_valid()
    inner_x = tuple(node.inner[0] for node in geometry_from_tgm(model))
    rim = rim_volume_from_tgm(model)
    samples = {}
    for label, path, backend in (
            ('cold', cold, 'fast_block_v6'),
            ('warm', warm, 'warm_patch_probe_v1')):
        report = json.loads(path.read_text())
        if (report.get('backend') != backend or
                report.get('source_only') is not False):
            raise ValueError(f'{label} report backend/origin differs')
        samples[label] = source_sample(path, case=7, test=1,
            model=model, inner_x=inner_x, rim_volume=rim)
    cold_provenance = json.loads(cold.read_text())['provenance']
    warm_provenance = json.loads(warm.read_text())['provenance']
    if (warm_provenance.get('warm_start_parent_report_sha256') !=
            cold_provenance.get('previous_report_sha256') or
            warm_provenance.get('warm_start_position_rule') !=
                'case7_test1_genuine_test0_final_only' or
            warm_provenance.get('entry_manifest_sha256') !=
                cold_provenance.get('entry_manifest_sha256')):
        raise ValueError('Warm and cold Test1 predecessor/entry differ')
    capture_path = native / 'report.json'
    capture = json.loads(capture_path.read_text())
    raw_path = native / 'patch_test_headers110.bin'
    if (capture.get('kind') != 'sport225_final_idle_lookup_patch' or
            capture.get('read_process_memory_only') is not True or
            capture.get('two_read_identity_and_payload_exact') is not True or
            capture.get('automated_id_raw') != 114 or
            capture.get('tgm_sha256') != model.sha256 or
            capture.get('patch_test_headers110_sha256') != sha(raw_path)):
        raise ValueError('Final native F/V capture identity differs')
    raw = raw_path.read_bytes()
    if len(raw) != 110 * 0xb8:
        raise ValueError('Native 110-test packet length differs')
    offset = (7 * 10 + 1) * 0xb8
    if raw[offset + 0x80] != 1:
        raise ValueError('Native Case7/Test1 incomplete')
    native_force, native_volume = struct.unpack_from('<dd', raw, offset + 0x88)
    rows = {}
    for label, sample in samples.items():
        rows[label] = {'steps': sample['steps'],
            'residual_n': sample['residual_n'],
            'load_n': sample['load_n'],
            'gas_volume_m3': sample['gas_volume_m3'],
            'load_error_n': sample['load_n'] - native_force,
            'volume_error_m3': sample['gas_volume_m3'] - native_volume,
            'report_sha256': sample['report_sha256'],
            'checkpoint_manifest_sha256':
                sample['checkpoint_manifest_sha256']}
    return {'kind': 'sport225_patch_case7_test1_warm_causal_posthoc_fv',
        'source_only': False,
        'source_origin': 'source_native_seeded',
        'source_samples_validated_before_native': True,
        'native_is_posthoc_oracle_only': True,
        'tgm_sha256': model.sha256,
        'native_capture_report_sha256': sha(capture_path),
        'native_headers_sha256': sha(raw_path),
        'native_load_n': native_force,
        'native_gas_volume_m3': native_volume,
        'samples': rows,
        'absolute_load_error_reduction_n':
            abs(rows['cold']['load_error_n']) -
            abs(rows['warm']['load_error_n']),
        'absolute_volume_error_reduction_m3':
            abs(rows['cold']['volume_error_m3']) -
            abs(rows['warm']['volume_error_m3'])}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--tgm', type=Path, default=TGM)
    p.add_argument('--cold', type=Path, default=COLD)
    p.add_argument('--warm', type=Path, default=WARM)
    p.add_argument('--native', type=Path, default=NATIVE)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    if a.out.exists():
        p.error('Fresh posthoc output required')
    result = compare(tgm=a.tgm, cold=a.cold, warm=a.warm,
                     native=a.native)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps({key: result[key] for key in
        ('absolute_load_error_reduction_n',
         'absolute_volume_error_reduction_m3')}))


if __name__ == '__main__':
    main()
