"""Compare the isolated native Fy-24 pressure increment with pressure_quad.

The recorder supplies same-call positions and pre/post pressure forces.
The selected inner pressure comes from the diagnostic TGM gauge point plus
captured external pressure. ModMode 9a3cd0 selects updated qsa+0x48 when
qsa+0x40 is set; 0b82e0 uses qsa+0x38 for the outer boundary. The virgin
qsa+0x48 value predates automatic point selection. This is one force stage.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from capture_rf2_onepoint_pressure_anchor import (COUNT, STATE_SIZE,
                                                   validate_capture)
from tyres.reconstruction.qsa_pressure import pressure_quad
from tyres.reconstruction.tgm_input import load_tgm


def compare(directory: Path, tgm: Path) -> dict:
    before = json.loads((directory / 'before.json').read_bytes())
    manifest = json.loads((directory / 'manifest.json').read_bytes())
    validated = validate_capture(directory, before, target_step=24)
    if (manifest['source_sha256'] != validated['source_sha256'] or
            manifest['tgm_sha256'] != validated['tgm_sha256'] or
            manifest['observation']['raw_sha256'] != validated['raw_sha256']):
        raise ValueError('Manifest/decoded native capture identity mismatch')
    model = load_tgm(tgm).require_valid()
    if model.sha256 != validated['tgm_sha256']:
        raise ValueError('Source TGM identity mismatch')
    gauge_axis = model.axes['GaugePressure']
    if len(gauge_axis) != 1:
        raise ValueError('One diagnostic gauge-pressure point required')
    if before['settings_u8']['0x40'] != 1:
        raise ValueError('Captured QSA is not in constant-pressure mode')
    settings = before['settings_f64']
    outer_pressure = settings['0x38']
    inner_pressure = outer_pressure + gauge_axis[0]
    if not all(math.isfinite(p) and p > 0 for p in (inner_pressure, outer_pressure)):
        raise ValueError('Finite positive QSA pressure controls required')
    native_before = (directory / 'pre_pressure.bin').read_bytes()
    native_after = (directory / 'pre_anchor.bin').read_bytes()
    if len(native_before) != COUNT * STATE_SIZE or len(native_after) != len(native_before):
        raise ValueError('Full native state vectors required')
    positions = [struct.unpack_from('<3d', native_before, i * STATE_SIZE + 0x30)
                 for i in range(COUNT)]
    forces = [struct.unpack_from('<3d', native_before, i * STATE_SIZE)
              for i in range(COUNT)]
    native = [struct.unpack_from('<3d', native_after, i * STATE_SIZE)
              for i in range(COUNT)]
    if not all(math.isfinite(v) for xyz in positions + forces + native for v in xyz):
        raise ValueError('Finite state position and force required')

    def index(section: int, layer: int, node: int) -> int:
        return ((section % 210) * 2 + layer) * 69 + node

    for section in range(210):
        for layer, pressure in ((0, -inner_pressure), (1, outer_pressure)):
            for node in range(68):
                quad = (index(section, layer, node),
                        index(section + 1, layer, node),
                        index(section + 1, layer, node + 1),
                        index(section, layer, node + 1))
                updated = pressure_quad(*(positions[i] for i in quad), pressure,
                                        [forces[i] for i in quad])
                for i, value in zip(quad, updated):
                    forces[i] = value

    exact = 0
    max_component = max_vector = sum_squared = 0.0
    worst = None
    for i, (predicted, observed) in enumerate(zip(forces, native)):
        delta = tuple(a - b for a, b in zip(predicted, observed))
        vector = math.hypot(*delta)
        max_vector = max(max_vector, vector)
        sum_squared += sum(v * v for v in delta)
        for axis, (a, b, d) in enumerate(zip(predicted, observed, delta)):
            if struct.pack('<d', a) == struct.pack('<d', b):
                exact += 1
            if abs(d) > max_component:
                max_component = abs(d)
                section, rem = divmod(i, 138)
                layer, node = divmod(rem, 69)
                worst = dict(index=i, section=section, layer=layer, node=node,
                             axis='xyz'[axis], predicted_n=a, native_n=b,
                             error_n=d)
    return dict(source_sha256=validated['source_sha256'],
                tgm_sha256=validated['tgm_sha256'],
                raw_sha256=validated['raw_sha256'],
                pressure_controls_pa=dict(inner=inner_pressure, outer=outer_pressure,
                                          source_gauge_axis=gauge_axis[0],
                                          virgin_qsa_inner=settings['0x48'],
                                          mode='constant; qsa+0x40=1'),
                quads=210 * 2 * 68, compared_force_components=COUNT * 3,
                exact_components=exact,
                max_component_error_n=max_component,
                max_vector_error_n=max_vector,
                rms_component_error_n=math.sqrt(sum_squared / (COUNT * 3)),
                first_worst_component=worst,
                native_pressure_delta=validated['delta']['pressure'],
                native_anchor_delta=validated['delta']['anchor'],
                limitation=('One same-call pressure stage. The selected Fy inner '
                            'pressure is inferred from one-point TGM gauge axis '
                            'plus captured external pressure, not separately saved '
                            'in each force-stage packet. No convergence or physical force claim'))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('--tgm', required=True, type=Path)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error('Choose a fresh output path')
    report = compare(args.capture, args.tgm)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n',
                        encoding='utf-8')
    print(json.dumps({key: report[key] for key in
                      ('exact_components', 'compared_force_components',
                       'max_component_error_n', 'max_vector_error_n')},
                     indent=2))


if __name__ == '__main__':
    main()
