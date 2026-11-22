"""Audit the seven-case lateral-velocity run after its verified twelve-row prefix."""
from __future__ import annotations
import argparse
import csv
import hashlib
import io
import json
import math
from pathlib import Path

CHANNELS = {
    'fz_n': 'Vertical Force (N)', 'fx_n': 'Long Force (N)', 'fy_n': 'Lat Force (N)',
    'mz_nm': 'Aligning Torque (Nm)', 'mx_nm': 'Overturning Torque (Nm)',
    'rolling_moment_nm': 'Roll Resist Torque (Nm)',
    'slip_angle_deg': 'Slip Angle (deg)', 'slip_ratio_percent': 'Slip Ratio (%)',
    'rotation_rad_s': 'Rotation (rad/s)', 'deflection_m': 'Deflection (m)',
    'free_rolling': 'Free Rolling', 'wear_enabled': 'Wear',
    'thermodynamics_enabled': 'Thermodynamics', 'gauge_pressure_kpa': 'Gauge Pressure (kPa)',
}


def finite(row, key):
    try:
        value = float(row[key])
    except (KeyError, ValueError, TypeError) as exc:
        raise ValueError(f'Missing or invalid channel: {key}') from exc
    if not math.isfinite(value):
        raise ValueError(f'Nonfinite channel: {key}')
    return value


def analyze(csv_path: Path, prefix_path: Path, manifest_path: Path) -> dict:
    data, prefix_bytes = csv_path.read_bytes(), prefix_path.read_bytes()
    rows = list(csv.DictReader(io.StringIO(data.decode('utf-8-sig'))))
    prefix = list(csv.DictReader(io.StringIO(prefix_bytes.decode('utf-8-sig'))))
    manifest = json.loads(manifest_path.read_text())
    if len(prefix) != 12 or rows[:12] != prefix:
        raise ValueError('Expected twelve unchanged prefix rows')
    if len(rows) != 19 or len(manifest['cases']) != 7:
        raise ValueError('Expected seven appended cases')
    observations = []
    for ordinal, (row, case) in enumerate(zip(rows[12:], manifest['cases'])):
        if case['ordinal'] != ordinal:
            raise ValueError('Nonsequential manifest ordinal')
        inputs = case['inputs']
        for key, channel in [('Load','Goal Load (N)'), ('LongVel','Long Vel (m/s)'),
                             ('LatVel','Lat Vel (m/s)')]:
            if not math.isclose(finite(row, channel), float(inputs[key]), rel_tol=0, abs_tol=1e-8):
                raise ValueError(f'Case {ordinal} does not match declared {key}')
        vx, vy = finite(row,'Long Vel (m/s)'), finite(row,'Lat Vel (m/s)')
        if not math.isclose(vy, float(case['lat_vel_ms']), rel_tol=0, abs_tol=1e-8):
            raise ValueError('Manifest lateral velocity and input disagree')
        channels = {name:finite(row,key) for name,key in CHANNELS.items()}
        thermal = {key:finite(row,key) for key in row if key and any(
            token in key for token in ('Temperature','Temp (','Power (','Heat History','WLF','Abrasion'))}
        item = {'source_row_ordinal':ordinal+12, 'case_ordinal':ordinal,
                'test_index_raw':row['Realtime Test Index'], 'long_vel_ms':vx,'lat_vel_ms':vy,
                'goal_load_n':finite(row,'Goal Load (N)'),
                'geometric_velocity_angle_deg':math.degrees(math.atan2(vy,vx)),
                **channels,'thermal_export_channels':thermal}
        item['goal_error_n'] = item['fz_n']-item['goal_load_n']
        item['fy_over_actual_fz'] = item['fy_n']/item['fz_n'] if item['fz_n'] else None
        item['exported_minus_geometric_angle_deg'] = item['slip_angle_deg']-item['geometric_velocity_angle_deg']
        observations.append(item)
    by_velocity = {item['lat_vel_ms']:item for item in observations}
    if len(by_velocity) != 7 or set(by_velocity) != {-3,-2,-1,0,1,2,3}:
        raise ValueError('Expected unique velocities -3,-2,-1,0,1,2,3 m/s')
    symmetry = []
    for velocity in (1,2,3):
        negative,positive = by_velocity[-velocity],by_velocity[velocity]
        errors = {}
        for key, parity in [('fy_n','odd'),('mz_nm','odd'),('mx_nm','odd'),
                            ('fz_n','even'),('fx_n','even'),('rolling_moment_nm','even')]:
            a,b = negative[key],positive[key]
            residual = b+a if parity == 'odd' else b-a
            scale = max(abs(a),abs(b))
            errors[key] = {'hypothesized_parity':parity,'signed_residual':residual,
                           'relative_residual':abs(residual)/scale if scale else None}
        symmetry.append({'absolute_lat_vel_ms':velocity,'channels':errors})
    return {'schema_version':1,'sources':[{'role':role,'filename':p.name,
             'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for role,p in (
                 ('run_csv',csv_path),('prefix_csv',prefix_path),('case_manifest',manifest_path))],
            'prefix_rows':12,'prefix_rows_equal':True,'prefix_bytes_equal':data.startswith(prefix_bytes),
            'mapping':'row order after verified prefix; raw indices are not rounded',
            'observations':observations,'symmetry':symmetry,
            'zero_lateral_velocity_observation':by_velocity[0],
            'limitations':['No convergence claim: one exported value per case, no time history',
                           'Parity is a comparison hypothesis, not assumed exact tyre symmetry',
                           'Thermal channels are exported observations/settings, not validated physical temperatures',
                           'FreeRolling may override input rotation; exported slip ratio is not forced to zero']}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv',type=Path);parser.add_argument('prefix',type=Path)
    parser.add_argument('manifest',type=Path);parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    if args.out.resolve() in [p.resolve() for p in (args.csv,args.prefix,args.manifest)]:
        parser.error('Output must not overwrite input')
    result=analyze(args.csv,args.prefix,args.manifest)
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    print(f"Verified twelve prefix rows and {len(result['observations'])} appended cases")


if __name__=='__main__':main()
