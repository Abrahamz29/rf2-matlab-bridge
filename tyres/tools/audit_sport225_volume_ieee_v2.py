"""Isolated finite-axis and one-point IEEE volume-blend audit.

Native final F/V pairs are fit inputs and native R/Lookup bytes are post-hoc
oracles. This does not claim independent source Patch trajectories.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.reconstruction.qsa_volume import (VolumeCase, fit_patch_volume,
                                              lookup_volume_coefficients)
from tyres.reconstruction.qsa_volume_ieee_v2 import lookup_volume_coefficients_ieee
from tyres.reconstruction.tgm_input import load_tgm


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def bits(value: float) -> str:
    return f'0x{struct.unpack("<Q", struct.pack("<d", value))[0]:016x}'


def audit(*, capture: Path, source_lookup: Path) -> dict:
    raw = json.loads(capture.read_text())
    if (raw.get('kind') != 'sport225_final_idle_lookup_patch' or
            raw.get('two_read_identity_and_payload_exact') is not True or
            raw.get('automated_id_raw') != 114):
        raise ValueError('Final capture identity required')
    folder = capture.parent
    paths = {'patch_test_headers110.bin': raw['patch_test_headers110_sha256'],
             'patch_r11.bin': raw['patch_r11_sha256'],
             'lookup_record.bin': raw['lookup_record_sha256']}
    for name, digest in paths.items():
        if sha(folder / name) != digest:
            raise ValueError('Native raw digest mismatch: ' + name)
    source = json.loads(source_lookup.read_text())
    if (source.get('kind') != 'sport225_lookup_v2_source_precursor' or
            source.get('missing_indices') != [9, 10, 11] or
            source['words'][8]['origin'] != 'source_case0_header_observer'):
        raise ValueError('Expected source Header8 precursor')
    tgm = ROOT / 'tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm'
    if source['tgm_sha256'] != sha(tgm) or raw['tgm_sha256'] != sha(tgm):
        raise ValueError('TGM ancestry differs')
    model = load_tgm(tgm).require_valid()
    axes = tuple(model.axes[key] for key in
                 ('GaugePressure', 'CarcassTemperature', 'RotationSquared'))
    if any(len(axis) != 1 for axis in axes):
        raise ValueError('Expected singleton axes')
    query = tuple(axis[0] for axis in axes)
    headers = (folder / 'patch_test_headers110.bin').read_bytes()
    native_r = (folder / 'patch_r11.bin').read_bytes()
    native_lookup = (folder / 'lookup_record.bin').read_bytes()
    if (len(headers), len(native_r), len(native_lookup)) != (110*0xb8, 176*8, 220*8):
        raise ValueError('Native raw shapes differ')
    cases = []
    fit_bits_equal = []
    for case in range(7):
        samples = tuple(struct.unpack_from('<dd', headers,
                        (case*10+test)*0xb8+0x88) for test in range(10))
        fit = fit_patch_volume(samples)
        coefficients = fit['patch_r10_13']
        cases.append(VolumeCase(*query, coefficients))
        fit_bits_equal.extend(
            struct.pack('<d', coefficients[i]) ==
            native_r[(case*16+10+i)*8:(case*16+11+i)*8]
            for i in range(4))
    header8 = source['words'][8]['value']
    singleton = lookup_volume_coefficients_ieee(cases, query, header8)
    singleton_bits = [bits(value) for value in singleton['header8_11'][1:]]
    native_bits = [f'0x{struct.unpack_from("<Q", native_lookup, i*8)[0]:016x}'
                   for i in (9, 10, 11)]
    expected_nan = ['0xfff8000000000000']*3
    if not all(fit_bits_equal) or singleton_bits != native_bits or native_bits != expected_nan:
        raise ValueError('Sport225 singleton source/oracle comparison differs')
    mid = VolumeCase(100., 300., 0., (10., 1., 2., 3.))
    sides = (mid, VolumeCase(50.,300.,0.,(8.,0.,1.,2.)),
             VolumeCase(200.,300.,0.,(12.,3.,4.,5.)),
             VolumeCase(100.,250.,0.,(9.,0.,1.,2.)),
             VolumeCase(100.,400.,0.,(14.,5.,6.,7.)),
             VolumeCase(100.,300.,-10.,(9.,0.,1.,2.)),
             VolumeCase(100.,300.,10.,(16.,7.,8.,9.)))
    finite_queries = ((150.,350.,5.), (75.,275.,-5.), (100.,300.,0.),
                      (190.,390.,9.))
    finite_exact = []
    for finite_query in finite_queries:
        old = lookup_volume_coefficients(sides, finite_query, 32.)
        new = lookup_volume_coefficients_ieee(sides, finite_query, 32.)
        finite_exact.append(all(bits(a) == bits(b) for a,b in
                                zip(old['header8_11'],new['header8_11'])))
    if not all(finite_exact):
        raise ValueError('Finite-axis compatibility differs')
    return {'kind': 'sport225_qsa_volume_ieee_v2_isolated_audit',
            'source_module_sha256': sha(ROOT/'tyres/reconstruction/qsa_volume_ieee_v2.py'),
            'legacy_module_sha256': sha(ROOT/'tyres/reconstruction/qsa_volume.py'),
            'audit_module_sha256': sha(Path(__file__)),
            'capture_report_sha256': sha(capture),
            'source_lookup_sha256': sha(source_lookup),
            'raw_oracle_sha256': paths, 'tgm_sha256': sha(tgm),
            'source_header8': header8, 'onepoint_query': query,
            'source_fit_to_native_r_exact': sum(fit_bits_equal),
            'source_fit_to_native_r_total': len(fit_bits_equal),
            'selected_side_cases': [step['case_index'] for step in singleton['steps']],
            'singleton_fractions_bits': [bits(step['fraction']) for step in singleton['steps']],
            'source_header9_11_bits': singleton_bits,
            'native_header9_11_bits': native_bits,
            'finite_axis_bit_exact_cases': sum(finite_exact),
            'finite_axis_total_cases': len(finite_exact),
            'scope': 'Native F/V-derived case fits plus source Header8; native R and final Lookup are comparison oracles, not source Patch states'}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--capture', type=Path, default=ROOT/
        'tyres/output/reconstruction/sport225-final-idle-lookup-patch-20261205-run1/report.json')
    parser.add_argument('--source-lookup', type=Path, default=ROOT/
        'tyres/output/reconstruction/sport225-source-lookup-precursor217-root-review-20261205.json')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError('Fresh audit report required')
    result = audit(capture=args.capture.resolve(),
                   source_lookup=args.source_lookup.resolve())
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False)+'\n')
    print(json.dumps({key:result[key] for key in
        ('source_fit_to_native_r_exact','source_header9_11_bits',
         'finite_axis_bit_exact_cases')}))


if __name__ == '__main__':
    main()
