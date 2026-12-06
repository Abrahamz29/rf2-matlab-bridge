"""Verify the executed tTool fixed-hub cases and compare MATLAB mean forces."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path

from compare_rf2_tyre_benchmark import ROOT, read_index, sha


INI = ROOT / 'tyres/scenarios/ttool/reconstruction/r1_fixed_hub_combined.ini'
TGM = ROOT / 'tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm'
TGM_SHA = 'df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1'
EXE_SHA = '0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460'


def read_cases(ini=INI):
    raw = ini.read_bytes().replace(b'\r\n', b'\n')
    setups = raw.decode('utf-8').split('[CustomRealtimeTest]')[1:]
    cases = [dict(line.split('=', 1) for line in setup.splitlines() if '=' in line)
             for setup in setups]
    return [{key: float(value) for key, value in case.items()} for case in cases], hashlib.sha256(raw).hexdigest()


def controls(case):
    return dict(steps=int(case['LastStep'] - case['FirstStep'] + 1),
                nominal_radius_m=case['NominalRadius'], deflection_m=case['Deflection'],
                longitudinal_velocity_m_s=case['LongVel'], lateral_velocity_m_s=case['LatVel'],
                camber_deg=case['Camber'], slip_ratio=case['RotAngular'] * case['NominalRadius'] / case['LongVel'] - 1,
                gauge_pressure_pa=case['PressurePa'], gas_temperature_k=case['TemperatureK'],
                thermal_enabled=True, wear_enabled=bool(case['Wear']), rigid_ring_enabled=True,
                goal_load_n=case['Load'], free_rolling=bool(case['FreeRolling']))


def check_native(row, case, point, folder, index):
    slip_angle = math.degrees(math.atan2(case['LatVel'], case['LongVel']))
    fields = {
        'Sample Rate': case['SampleRate'], 'Thermodynamics': 1, 'Wear': case['Wear'],
        'Rigid Ring Dynamics': 1, 'Free Rolling': case['FreeRolling'], 'Goal Load (N)': case['Load'],
        'Long Vel (m/s)': case['LongVel'], 'Lat Vel (m/s)': case['LatVel'],
        'Camber (deg)': case['Camber'], 'Nominal Radius (m)': case['NominalRadius'],
        'Slip Angle (deg)': slip_angle, 'Gauge Pressure (kPa)': case['PressurePa'] / 1000,
        'Temperature (C)': case['TemperatureK'] - 273.15, 'RealRoad Groove': case['RealRoadGroove'],
        'RealRoad Marbles': case['RealRoadMarbles'], 'RealRoad Water Depth': case['RealRoadWaterDepth'],
        'RealRoad Temperature (C)': case['RealRoadTemperatureK'] - 273.15,
        'Weather Ambient Temperature (C)': case['WeatherAmbientTemperatureK'] - 273.15,
    }
    if point['goal_load_n'] <= 0.:
        fields['Deflection (m)'] = case['Deflection']
    if not point['free_rolling']:
        fields['Slip Ratio (%)'] = 100 * point['slip_ratio']
    for key, target in fields.items():
        if not math.isclose(float(row[key]), target, rel_tol=0, abs_tol=1e-5):
            raise ValueError(f'Native case {index}: {key} readback {row[key]} differs from {target}.')
    last = case['LastStep']
    first = case['FirstStep']
    limits = [('Minimum', index + first / (last + 1)), ('Maximum', index + last / (last + 1))]
    for name, target in limits:
        observed = read_index(folder / f'CustomRealtime{name}{index:03d}.txt')
        if not math.isclose(observed, target, rel_tol=0, abs_tol=1e-6):
            raise ValueError(f'Native case {index}: unexpected sample range.')
    return slip_angle


def compare(native, matlab=None, *, ini=INI):
    csv_path = native / 'CustomRealtimeTable.csv'
    with csv_path.open(encoding='utf-8-sig', newline='') as file:
        rows = list(csv.DictReader(file))
    cases, ini_sha = read_cases(ini)
    if len(cases) != len(rows) or sha(TGM) != TGM_SHA:
        raise ValueError('Native row count or R1 model identity mismatch.')
    matlab_rows = json.loads(matlab.read_text(encoding='utf-8')) if matlab else None
    if matlab_rows is not None and len(rows) != len(matlab_rows):
        raise ValueError('MATLAB must run the full ordered native case list.')
    compared = []
    for index, (case, native_row) in enumerate(zip(cases, rows, strict=True)):
        point = controls(case)
        angle = check_native(native_row, case, point, native, index)
        xyz = [float(native_row['Lat Force (N)']), float(native_row['Vertical Force (N)']),
               -float(native_row['Long Force (N)'])]
        result = dict(ordinal=index, programme=point, nominal_slip_angle_deg=angle,
                      native_mean_forces_xyz_N=xyz,
                      native_mean_deflection_m=float(native_row['Deflection (m)']),
                      native_mean_angular_speed_rad_s=float(native_row['Rotation (rad/s)']),
                      native_export_torques_Nm={
                          key: float(native_row[key + ' Torque (Nm)'])
                          for key in ('Roll Resist', 'Aligning', 'Overturning')})
        if matlab_rows is not None:
            row = matlab_rows[index]
            programme = dict(goal_load_n=-1.,free_rolling=False)
            programme.update(row['programme'],steps=row['steps'])
            if row['tgmSha256'] != TGM_SHA:
                raise ValueError('MATLAB TGM identity mismatch.')
            window = row.get('samplePhysicalSteps')
            expected_window = [int(case['FirstStep'])+1,int(case['LastStep'])+1]
            if window is not None and (window != expected_window or row['steps'] != window[1]):
                raise ValueError(f'MATLAB case {index}: physical scoring window differs.')
            programme['steps'] = point['steps'] if window is not None else row['steps']
            for key, value in point.items():
                if not math.isclose(programme[key], value, rel_tol=0, abs_tol=1e-12):
                    raise ValueError(f'MATLAB case {index}: {key} differs.')
            if not math.isclose(row['nominal_slip_angle_deg'], angle, rel_tol=0, abs_tol=1e-12):
                raise ValueError(f'MATLAB case {index}: slip angle differs.')
            use_hub = 'meanHubForceNativeXYZ_N' in row
            force = row['meanHubForceNativeXYZ_N'] if use_hub else row['meanForceNativeXYZ_N']
            result.update(matlab_backend=row['backend'], matlab_mean_forces_xyz_N=force,
                          matlab_force_measure='hub_reaction' if use_hub else 'contact_resultant',
                          matlab_mean_physical_steps=window or [1,row['steps']],
                          native_mean_physical_steps=expected_window,
                          matlab_mean_torques_world_xyz_Nm=row['meanTorqueNativeXYZ_Nm'],
                          matlab_minus_native_force_xyz_N=[
                              actual - expected for actual, expected in zip(force, xyz, strict=True)])
            if use_hub:
                torques = result['native_export_torques_Nm']
                world = [torques['Roll Resist'],torques['Aligning'],-torques['Overturning']]
                hub = row['meanHubTorqueNativeXYZ_Nm']
                result.update(matlab_mean_hub_torques_xyz_Nm=hub,native_mean_hub_torques_xyz_Nm=world,
                              matlab_minus_native_hub_torque_xyz_Nm=[
                                  actual-expected for actual,expected in zip(hub,world,strict=True)])
            for key, name in (('meanHubDeflection_m','matlab_mean_deflection_m'),
                              ('meanHubAngularSpeed_rad_s','matlab_mean_angular_speed_rad_s')):
                if key in row:
                    result[name] = row[key]
        compared.append(result)
    return dict(schema=1, tgm_sha256=TGM_SHA, executable_sha256=EXE_SHA, ini_sha256=ini_sha,
                input_csv_sha256=sha(csv_path), cases=compared,
                scope='R1 mean forces. The native CSV records hub reactions. '
                      'MATLAB preserves contact and hub reactions as separate observables.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--native', type=Path, required=True)
    parser.add_argument('--matlab', type=Path)
    parser.add_argument('--ini', type=Path, default=INI)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    report = json.dumps(compare(args.native, args.matlab, ini=args.ini), indent=2, allow_nan=False)
    if args.out:
        with args.out.open('x', encoding='utf-8') as file:
            file.write(report + '\n')
    print(report)


if __name__ == '__main__':
    main()
