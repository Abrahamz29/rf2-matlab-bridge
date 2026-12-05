"""Build Sport225 Case0 controls/history without reading a native idle snapshot.

Numerical UI/start values are explicit scenario inputs. Native data are used
only by the optional, separate read-only comparison.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict
import hashlib
import json
import math
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.reconstruction.qsa_air_volume import air_volume
from tyres.reconstruction.qsa_automated import AdaptiveHistory, structural_settings
from tyres.reconstruction.qsa_convergence import native_total_mass
from tyres.reconstruction.qsa_geometry import geometry_from_tgm
from tyres.reconstruction.qsa_preparation import source_link_transition
from tyres.reconstruction.qsa_source_init import initialize_source
from tyres.reconstruction.tgm_input import load_tgm, strict_numbers
from sport_case0_calibration_provenance import inventory as calibration_inventory

TGM = ROOT / 'tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm'
SCENARIO = ROOT / 'tyres/scenarios/qsa_matrix_validation/sport225-case0-idle-scenario-source-20261205.json'
ORACLE = ROOT / 'tyres/output/reconstruction/sport225-onepoint-native-matrix-20261130/before.json'
R = 8.31447215


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rim_volume(model) -> float:
    rows = [assignment for section in model.sections
            if section.name == 'QuasiStaticAnalysis'
            for assignment in section.assignments if assignment.key == 'RimVolume']
    if len(rows) != 1:
        raise ValueError('One TGM RimVolume required')
    values = strict_numbers(rows[0].raw_value)
    if len(values) != 1 or values[0] <= 0:
        raise ValueError('Positive TGM RimVolume required')
    return values[0]


def build(tgm_path: Path, scenario_path: Path,
          calibration_path: Path | None = None) -> dict:
    model = load_tgm(tgm_path).require_valid()
    if model.sha256 != 'eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506':
        raise ValueError('Pinned Sport225 TGM required')
    scenario = json.loads(scenario_path.read_text())
    keys = ('initial_gauge_pressure_pa', 'initial_gas_temperature_k',
            'initial_carcass_temperature_k', 'ambient_pressure_pa',
            'time_scale_s', 'step_factor', 'initial_ramp', 'initial_damping')
    if (scenario.get('schema') != 1 or
            scenario.get('kind') != 'sport225_explicit_idle_scenario' or
            any(type(scenario.get(k)) not in (int, float) or
                not math.isfinite(scenario[k]) for k in keys) or
            any(scenario[k] <= 0 for k in
                ('initial_gas_temperature_k', 'initial_carcass_temperature_k',
                 'ambient_pressure_pa', 'time_scale_s', 'step_factor')) or
            not 0 <= scenario['initial_ramp'] <= 1 or
            not 0 <= scenario['initial_damping'] <= 1 or
            set(scenario['provenance']) != set(keys)):
        raise ValueError('Complete finite explicit idle scenario required')
    axes = model.axes
    if (tuple(len(axes[k]) for k in ('GaugePressure', 'CarcassTemperature',
                                    'RotationSquared')) != (1, 1, 1) or
            axes['RotationSquared'][0] < 0):
        raise ValueError('Sport225 one-point grid required')
    source = initialize_source(model, temperature=scenario['initial_carcass_temperature_k'])
    calibrated_time = scenario['time_scale_s']
    calibration_sha = None
    if calibration_path is not None:
        calibration = json.loads(calibration_path.read_text())
        if (calibration.get('kind') != 'sport225_source_time_calibration' or
                calibration.get('tgm_sha256') != model.sha256 or
                calibration.get('scenario_sha256') != sha(scenario_path) or
                calibration.get('native_idle_used_to_calculate') is not False or
                len(calibration.get('trials', [])) != 13 or
                calibration.get('calibrator_sha256') !=
                    sha(ROOT / 'tyres/tools/calibrate_sport_case0_source_time.py') or
                calibration.get('search_schedule_sha256') !=
                    sha(ROOT / 'tyres/reconstruction/qsa_calibration.py') or
                calibration.get('fast_backend_sha256') !=
                    sha(ROOT / 'tyres/reconstruction/qsa_fast_backend.py') or
                calibration.get('fast_binary_sha256') !=
                    sha(ROOT / 'tyres/output/reconstruction/native/rf2_qsa_fast.dll') or
                calibration.get('physics_provenance') != calibration_inventory(ROOT)):
            raise ValueError('Unverified source time calibration lineage')
        calibrated_time = calibration['source_calibrated_time_s']
        calibration_sha = sha(calibration_path)
    geometry = geometry_from_tgm(model)
    rim = rim_volume(model)
    volume = air_volume(source['positions'], tuple(g.inner[0] for g in geometry),
                        section_count=source['sections'], layer_count=source['layers'],
                        rim_volume=rim).volume
    if not math.isfinite(volume) or volume <= 0:
        raise ValueError('Positive source initial gas volume required')
    moles = volume * scenario['ambient_pressure_pa'] / (
        scenario['initial_gas_temperature_k'] * R)
    mass = native_total_mass(source['masses'])
    transition = source_link_transition(model)
    base = {
        'carcass_temperature_k': scenario['initial_carcass_temperature_k'],
        'anchor_stiffness': 'source_ring_and_rim',
        'plane_stiffness': 'source_tread',
        'plane_normal': [0., 1., 0.], 'plane_offset': -2.,
        'outer_pressure_pa': scenario['ambient_pressure_pa'],
        'gas': {'fixed_pressure': True,
                'pressure_pa': scenario['ambient_pressure_pa'] +
                               scenario['initial_gauge_pressure_pa'],
                'moles': moles,
                'temperature_k': scenario['initial_gas_temperature_k'],
                'rim_volume': rim},
        'compression_fraction': transition.compression_fraction,
        'tension_fraction': transition.tension_fraction,
        'transition_blend': transition.blend,
        'target_x': 0., 'target_z': 0.,
        'angular_speed_rad_s': 0., 'rotational_blend': 0.,
        'selected_force': [0., 0., 0.],
        'selected_torque': [0., 0., 0.],
        'reference_geometry': False, 'patch_force': [0., 0.],
        'width_parameter': -1., 'ramp': scenario['initial_ramp'],
        'step_counter': 0xffffffff, 'damping': scenario['initial_damping'],
        'step_factor': scenario['step_factor'],
        'time_scale_s': calibrated_time, 'auto_damping': True,
        'goal_load_n': -1.,
    }
    case0, axisymmetric = structural_settings(
        base, test_index=0, total_mass=mass,
        gauge_pressure=axes['GaugePressure'][0],
        temperature=axes['CarcassTemperature'][0],
        rotation_squared=axes['RotationSquared'][0])
    if not axisymmetric:
        raise ValueError('Case0 must be axisymmetric')
    return {
        'schema': 1, 'kind': 'sport225_source_case0_idle_controls',
        'tgm_sha256': model.sha256, 'scenario_sha256': sha(scenario_path),
        'source_time_calibration_report_sha256': calibration_sha,
        'generator_sha256': sha(Path(__file__)),
        'source_initial_gas_volume_m3': volume, 'source_total_mass_kg': mass,
        'idle_controls': base, 'case0_controls': case0,
        'constructor_default_unconsumed_f64': {'0x128': 1.0},
        'constructor_default_unconsumed_u8': {'0x0': 0, '0x20': 1,
                                               '0x40': 1, '0xf8': 0},
        'initial_adaptive_history': asdict(AdaptiveHistory(0, 0., 0., 0., 0)),
        'initial_display_counter': 0,
        'provenance': {'source_mesh_mass': 'TGM + qsa_source_init',
                       'gas_volume': 'source initial mesh + TGM RimVolume',
                       'moles': 'native 4f0350 gas formula using explicit ambient scenario',
                       'transition': 'TGM + source_link_transition',
                       'structural_condition': 'TGM QSA axes + structural_settings',
                       'user_defaults': scenario['provenance'],
                       'time_scale': 'verified source calibration' if calibration_sha
                                     else 'uncalibrated constructor/scenario value',
                       'native_idle_used_to_build': False},
    }


def compare_to_idle(result: dict, oracle_path: Path) -> dict:
    oracle = json.loads(oracle_path.read_text())
    if (oracle['tgm_sha256'] != result['tgm_sha256'] or
            oracle['step_counter'] != 0xffffffff or
            any(oracle['ui_flags'].values())):
        raise ValueError('Unexpected native idle oracle')
    b = result['idle_controls']
    values = {
        '0x8': b['time_scale_s'], '0x10': b['step_factor'],
        '0x18': b['ramp'], '0x28': b['damping'],
        '0x38': b['outer_pressure_pa'], '0x48': b['gas']['pressure_pa'],
        '0x50': b['gas']['moles'], '0x58': b['gas']['temperature_k'],
        '0x60': b['carcass_temperature_k'], '0x68': b['angular_speed_rad_s'],
        '0x70': b['plane_normal'][0], '0x78': b['plane_normal'][1],
        '0x80': b['plane_normal'][2], '0x88': b['plane_offset'],
        '0x90': b['goal_load_n'], '0x98': b['target_x'],
        '0xa0': b['target_z'], '0xb0': b['width_parameter'],
        '0xb8': b['patch_force'][0], '0xc0': b['patch_force'][1],
        '0x120': b['gas']['rim_volume'],
        '0x128': result['constructor_default_unconsumed_f64']['0x128'],
        '0x130': b['tension_fraction'],
        '0x138': b['compression_fraction'],
        '0x140': b['transition_blend'], '0x268': b['rotational_blend'],
    }
    for offset, vector in ((0xc8, b['selected_force']),
                           (0xe0, b['selected_torque'])):
        values.update({f'0x{offset+8*i:x}': value
                       for i, value in enumerate(vector)})
    fields = {key: {'source': value, 'native': oracle['settings_f64'][key],
                    'exact_f64': struct.pack('<d', value) ==
                                 struct.pack('<d', oracle['settings_f64'][key])}
              for key, value in values.items()}
    native_history = oracle['automatic_scheduler']['before']['adaptive_history']
    history = result['initial_adaptive_history']
    flags = result['constructor_default_unconsumed_u8']
    flag_matches = {key: value == oracle['settings_u8'][key]
                    for key, value in flags.items()}
    return {'native_idle_sha256': sha(oracle_path),
            'compared_f64': len(fields),
            'exact_f64': sum(row['exact_f64'] for row in fields.values()),
            'fields': fields,
            'history_exact': history == native_history,
            'constructor_u8_exact': flag_matches,
            'mass_exact_f64': struct.pack('<d', result['source_total_mass_kg']) ==
                              struct.pack('<d', oracle['total_mass']),
            'unmapped_idle_f64_offsets': sorted(set(oracle['settings_f64']) - set(fields))}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tgm', type=Path, default=TGM)
    parser.add_argument('--scenario', type=Path, default=SCENARIO)
    parser.add_argument('--calibration', type=Path,
                        help='Provenance-checked source time calibration report')
    parser.add_argument('--oracle', type=Path,
                        help='Optional read-only native idle comparison')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError('Fresh report required')
    result = build(args.tgm, args.scenario, args.calibration)
    if args.oracle is not None:
        result['idle_oracle_comparison'] = compare_to_idle(result, args.oracle)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    if args.oracle is not None:
        comparison = result['idle_oracle_comparison']
        print(json.dumps({key: comparison[key] for key in
                          ('compared_f64', 'exact_f64', 'history_exact',
                           'mass_exact_f64', 'unmapped_idle_f64_offsets')}))
    else:
        print(json.dumps({'native_idle_used': False,
                          'source_total_mass_kg': result['source_total_mass_kg']}))


if __name__ == '__main__':
    main()
