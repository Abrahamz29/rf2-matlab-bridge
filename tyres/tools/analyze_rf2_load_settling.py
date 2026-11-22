"""Compare paired sampling windows in an appended tTool CSV with exact provenance."""
import argparse
import csv
import hashlib
import io
import json
import math
from pathlib import Path


def analyze(csv_path, baseline_path, manifest_path):
    data, baseline_bytes = csv_path.read_bytes(), baseline_path.read_bytes()
    rows = list(csv.DictReader(io.StringIO(data.decode('utf-8-sig'))))
    baseline = list(csv.DictReader(io.StringIO(baseline_bytes.decode('utf-8-sig'))))
    manifest = json.loads(manifest_path.read_text())
    if rows[:len(baseline)] != baseline:
        raise ValueError('Appended file prefix does not match baseline rows')
    tail = rows[len(baseline):]
    if len(tail) != len(manifest['cases']):
        raise ValueError('Appended row count does not match case manifest')
    groups, observations = {}, []
    for ordinal, (row, case) in enumerate(zip(tail, manifest['cases'])):
        goal = float(row['Goal Load (N)'])
        if not math.isfinite(goal) or goal <= 0 or goal != case['load_n'] or case['ordinal'] != ordinal:
            raise ValueError('Sequential case goal/ordinal mismatch')
        observation = {'source_row_ordinal': len(baseline)+ordinal, 'case_ordinal': ordinal,
                       'test_index_raw': row['Realtime Test Index'], 'duration': case['duration'],
                       'goal_load_n': goal, 'fz_n': float(row['Vertical Force (N)']),
                       'deflection_m': float(row['Deflection (m)']),
                       'dynamic_unloaded_radius_m': float(row['Dynamic Unloaded Radius (m)']),
                       'first_step': int(case['inputs']['FirstStep']),
                       'last_step': int(case['inputs']['LastStep'])}
        if not all(math.isfinite(observation[key]) for key in ('fz_n','deflection_m','dynamic_unloaded_radius_m')):
            raise ValueError('Nonfinite observation')
        observation['goal_error_n'] = observation['fz_n'] - goal
        observations.append(observation)
        group = groups.setdefault(goal, {})
        if case['duration'] in group:
            raise ValueError('Duplicate duration for load')
        group[case['duration']] = observation
    pairs = []
    for goal, group in groups.items():
        if set(group) != {'standard', 'extended'}:
            raise ValueError('Expected standard/extended pair for each load')
        a,b=group['standard'],group['extended']
        pairs.append({'goal_load_n':goal, 'fz_extended_minus_standard_n': b['fz_n']-a['fz_n'],
                      'deflection_extended_minus_standard_m': b['deflection_m']-a['deflection_m'],
                      'standard_error_percent':100*a['goal_error_n']/goal,
                      'extended_error_percent':100*b['goal_error_n']/goal})
    return {'schema_version':1, 'sources':[{'filename':p.name,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in (csv_path,baseline_path,manifest_path)],
            'baseline_prefix_rows':len(baseline),'baseline_prefix_rows_equal':True,
            'baseline_is_exact_byte_prefix':data.startswith(baseline_bytes),
            'mapping':'row order after verified baseline prefix, never rounded CSV test index',
            'observations':observations,'pairs':pairs,
            'convergence':'not established; paired exported windows are not a time history'}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv',type=Path)
    parser.add_argument('baseline',type=Path)
    parser.add_argument('manifest',type=Path)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    if args.out.resolve() in [p.resolve() for p in (args.csv,args.baseline,args.manifest)]:
        parser.error('Output must not overwrite input')
    result=analyze(args.csv,args.baseline,args.manifest)
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    print(json.dumps(result['pairs'],indent=2))


if __name__=='__main__':main()
