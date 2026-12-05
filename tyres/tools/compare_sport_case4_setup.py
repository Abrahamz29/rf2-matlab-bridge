"""Compare independent fresh Case-4 structure with linked native setup exit."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]

from capture_source_sport_case3_firststep import ENTRY, load_entry
from capture_rf2_sport_case3_boundary_success import BASE_BYTES, HEADER3, EXTRA
from compare_sport_case1_earlysteps import FIELDS, compare_vector
from compare_sport_case2_entry_partial import scalar_rows, sha
from predict_sport_case0_first4 import _settings
from solve_sport_case1_bounded import TGM
from tyres.reconstruction.qsa_automated import prepare_structural_test, structural_settings
from tyres.reconstruction.tgm_input import load_tgm

NATIVE = ROOT / 'tyres/output/reconstruction/sport225-case3-boundary-success-20261205-run1'


def compare(native_dir: Path) -> dict:
    before, _, _, _, _, entry_manifest, _ = load_entry(ENTRY)
    model = load_tgm(TGM).require_valid()
    if model.sha256 != entry_manifest['provenance']['tgm_sha256']:
        raise ValueError('Source Case-3 entry/TGM identity')
    base_settings = _settings(before, before['total_mass'], model.axes)
    condition = dict(gauge_pressure=model.axes['GaugePressure'][0],
                     temperature=model.axes['CarcassTemperature'][0],
                     rotation_squared=model.axes['RotationSquared'][0])
    settings, axisymmetric = structural_settings(
        base_settings, test_index=4, total_mass=before['total_mass'], **condition)
    if axisymmetric:
        raise ValueError('Case 4 must be full 3D')
    prepared = prepare_structural_test(model, settings, axisymmetric=False)
    native_before = json.loads((native_dir / 'before.json').read_text())
    meta = json.loads((native_dir / 'case4_setup_exit.json').read_text())
    raw = (native_dir / 'case4_setup_exit.bin').read_bytes()
    if (native_before['source_sha256'] != entry_manifest['provenance']['executable_sha256'] or
            native_before['tgm_sha256'] != model.sha256 or
            meta['sha256'] != sha(native_dir / 'case4_setup_exit.bin') or
            meta['test_id'] != 3 or meta['step'] != 0xffffffff or
            meta['display_counter'] != 101):
        raise ValueError('Native Case-4 setup identity/chronology')
    packet = raw[:0x2a0] + raw[HEADER3:BASE_BYTES + EXTRA]
    state = prepared.state
    vectors = {name: compare_vector(packet, [list(v) for v in getattr(state, key)], offset)
               for name, (offset, key) in FIELDS.items()}
    torque = struct.unpack_from('<3d', packet, 0xe0)
    force = struct.unpack_from('<3d', packet, 0xc8)
    return dict(schema=1, kind='sport225_case4_setup_native_source_comparison',
                native_manifest_sha256=sha(native_dir / 'manifest.json'),
                source_entry_manifest_sha256=sha(ENTRY / 'manifest.json'),
                native_test_id=meta['test_id'], native_step=meta['step'],
                native_display=meta['display_counter'],
                source_selected_force=prepared.assembly_inputs['selected_force'],
                native_selected_force=force,
                source_selected_torque=prepared.assembly_inputs['selected_torque'],
                native_selected_torque=torque,
                vectors=vectors,
                mass=scalar_rows(packet, 0x48, list(state.masses)))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--native', type=Path, default=NATIVE)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError('Fresh comparison path required')
    result = compare(args.native)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps({
        'position_exact_rows': result['vectors']['position']['bitwise_equal_rows'],
        'mass_exact_rows': result['mass']['exact'],
        'native_selected_torque': result['native_selected_torque'],
        'source_selected_torque': result['source_selected_torque']}))


if __name__ == '__main__':
    main()
