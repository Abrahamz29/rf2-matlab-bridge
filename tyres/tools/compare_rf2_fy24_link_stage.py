"""Replay the isolated native Fy-24 link increment from the post-bulk state."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from capture_rf2_onepoint_links import (COUNT, STATE_SIZE, STATE_BYTES,
                                       PAYLOAD_SIZE, PROFILE_BYTES, validate_capture)
from tyres.reconstruction.qsa_links import accumulate_link
from tyres.reconstruction.qsa_source_init import initialize_source
from tyres.reconstruction.tgm_input import load_tgm


def compare(directory: Path, tgm: Path) -> dict:
    before = json.loads((directory / 'before.json').read_bytes())
    manifest = json.loads((directory / 'manifest.json').read_bytes())
    native_report = validate_capture(directory, before, target_step=24)
    if (manifest['source_sha256'] != native_report['source_sha256'] or
            manifest['tgm_sha256'] != native_report['tgm_sha256'] or
            manifest['observation']['raw_sha256'] != native_report['raw_sha256']):
        raise ValueError('Manifest/decoded native capture identity mismatch')
    raw_before = (directory / 'post_bulk.bin').read_bytes()
    raw_after = (directory / 'pre_pressure.bin').read_bytes()
    if len(raw_before) != PAYLOAD_SIZE + native_report['profile_bytes'] or len(raw_after) != len(raw_before):
        raise ValueError('Full native state vectors required')
    base = int(native_report['state_begin'], 16)
    pointer_matches = 0
    null_matches = 0
    for section in range(210):
        for node in range(69):
            a = section * 138 + node
            for slot, (ds, dn) in enumerate(((1, 0), (1, 1), (0, 1), (-1, 1))):
                actual = struct.unpack_from('<Q', raw_before, a * STATE_SIZE + 0x50 + slot * 8)[0]
                expected = 0 if node + dn >= 69 else base + (((section + ds) % 210) * 138 + node + dn) * STATE_SIZE
                if actual != expected:
                    raise ValueError(f'Native link pointer topology mismatch at {section}:{node}:{slot}')
                pointer_matches += actual != 0
                null_matches += actual == 0
    positions = [struct.unpack_from('<3d', raw_before, i * STATE_SIZE + 0x30)
                 for i in range(COUNT)]
    velocities = [struct.unpack_from('<3d', raw_before, i * STATE_SIZE + 0x18)
                  for i in range(COUNT)]
    forces = [struct.unpack_from('<3d', raw_before, i * STATE_SIZE)
              for i in range(COUNT)]
    native = [struct.unpack_from('<3d', raw_after, i * STATE_SIZE)
              for i in range(COUNT)]
    if not all(math.isfinite(v) for xyz in positions + velocities + forces + native for v in xyz):
        raise ValueError('Finite state positions, velocities and forces required')
    model = load_tgm(tgm).require_valid()
    if model.sha256 != native_report['tgm_sha256']:
        raise ValueError('Source TGM identity mismatch')
    target_temperature = model.axes['CarcassTemperature']
    if len(target_temperature) != 1 or target_temperature[0] != 348.15:
        raise ValueError('Expected one selected 348.15 K carcass point')
    prepared = initialize_source(model, temperature=target_temperature[0])
    if len(prepared['profiles']) != 69:
        raise ValueError('Source-prepared profile length')
    settings = before['settings_f64']
    tension, compression, blend = (settings[x] for x in ('0x130', '0x138', '0x140'))
    raw_profile = raw_before[PAYLOAD_SIZE:]
    if raw_profile and len(raw_profile) != PROFILE_BYTES:
        raise ValueError('Native prepared profile size')
    coefficient_parity = None
    if raw_profile:
        fields = ('rest_length_a', 'tension_stiffness',
                  'compression_stiffness', 'damping')
        exact_fields = 0
        compared_fields = 0
        max_error = 0.0
        worst = None
        for node in range(69):
            for slot in range(4 if node < 68 else 1):
                source = prepared['links'][(node, slot)]
                off = node * 0x2d0 + 0xf8 + slot * 0x38
                observed = (*struct.unpack_from('<3d', raw_profile, off),
                            struct.unpack_from('<d', raw_profile, off + 0x20)[0])
                for field, actual in zip(fields, observed):
                    predicted = getattr(source, field)
                    compared_fields += 1
                    exact_fields += struct.pack('<d', predicted) == struct.pack('<d', actual)
                    error = abs(predicted - actual)
                    if error > max_error:
                        max_error = error
                        worst = dict(node=node, slot=slot, field=field,
                                     source=predicted, native=actual, error=error)
        coefficient_parity = dict(exact_fields=exact_fields,
                                  compared_fields=compared_fields,
                                  max_absolute_error=max_error,
                                  first_worst=worst)
    def coefficient(node, slot):
        source = prepared['links'][(node, slot)]
        if raw_profile:
            off = node * 0x2d0 + 0xf8 + slot * 0x38
            rest, kt, kc = struct.unpack_from('<3d', raw_profile, off)
            damping = struct.unpack_from('<d', raw_profile, off + 0x20)[0]
            bypass = bool(raw_profile[off + 0x18])
        else:
            rest, kt, kc, damping, bypass = (source.rest_length_a,
                source.tension_stiffness, source.compression_stiffness,
                source.damping, source.bypass_transition)
        return dict(rest_length=rest, tension_stiffness=kt,
                    compression_stiffness=kc, damping=damping,
                    bypass_transition=bypass, tension_fraction=tension,
                    compression_fraction=compression, blend=blend)
    links = [[coefficient(node, slot) for slot in range(4 if node < 68 else 1)]
             for node in range(69)]

    def index(section: int, node: int) -> int:
        return (section % 210) * 138 + node  # inner layer only

    applied = 0
    for section in range(210):
        for node in range(69):
            a = index(section, node)
            for slot, (ds, dn) in enumerate(((1, 0), (1, 1), (0, 1), (-1, 1))):
                if node + dn >= 69:
                    continue
                b = index(section + ds, node + dn)
                forces[a], forces[b] = accumulate_link(
                    positions[a], positions[b], velocities[a], velocities[b],
                    forces[a], forces[b], **links[node][slot])
                applied += 1

    exact = 0
    max_component = max_vector = sum_squared = 0.0
    first_worst = None
    for i, (predicted, observed) in enumerate(zip(forces, native)):
        delta = tuple(a - b for a, b in zip(predicted, observed))
        max_vector = max(max_vector, math.hypot(*delta))
        sum_squared += sum(v * v for v in delta)
        for axis, (a, b, d) in enumerate(zip(predicted, observed, delta)):
            if struct.pack('<d', a) == struct.pack('<d', b):
                exact += 1
            if abs(d) > max_component:
                max_component = abs(d)
                section, rem = divmod(i, 138)
                layer, node = divmod(rem, 69)
                first_worst = dict(index=i, section=section, layer=layer, node=node,
                                   axis='xyz'[axis], predicted_n=a, native_n=b,
                                   error_n=d)
    return dict(source_sha256=native_report['source_sha256'],
                tgm_sha256=native_report['tgm_sha256'],
                raw_sha256=native_report['raw_sha256'],
                qsa_controls=native_report['qsa_controls'],
                prepared_temperature_k=target_temperature[0],
                idle_temperature_k=before['settings_f64']['0x60'],
                coefficient_provenance='native_step24_profile' if raw_profile else 'source_348.15_K',
                source_vs_native_profile=coefficient_parity,
                native_topology=dict(nonnull_pointer_matches=pointer_matches,
                                     null_pointer_matches=null_matches),
                applied_links=applied, compared_force_components=COUNT * 3,
                exact_components=exact, max_component_error_n=max_component,
                max_vector_error_n=max_vector,
                rms_component_error_n=math.sqrt(sum_squared / (COUNT * 3)),
                first_worst_component=first_worst,
                native_link_delta=native_report['link_delta'],
                limitation=('One same-call force stage. Link coefficients are '
                            + ('from captured step-24 native profile; ' if raw_profile else
                               'source-prepared at selected 348.15 K, without live step-24 profile bytes; ')
                            + 'transition controls are from virgin idle QSA snapshot. '
                            'No convergence or completed lookup claim.'))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('--tgm', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    if args.out.exists():
        parser.error('Choose a fresh output path')
    report = compare(args.capture, args.tgm)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    print(json.dumps({k: report[k] for k in
                      ('applied_links', 'exact_components', 'compared_force_components',
                       'max_component_error_n', 'max_vector_error_n')}, indent=2))


if __name__ == '__main__':
    main()
