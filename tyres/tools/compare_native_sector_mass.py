"""Compare98d510 removed-material sums from a bounded native single-step pair."""
from pathlib import Path
import argparse
import hashlib
import json
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from runtime_sector_mass import sector_removed_mass
from runtime_thermal_schedule import thermal_sector_schedule


def compare(before_path,after_path):
    paths=list(map(Path,(before_path,after_path)))
    before,after=[json.loads(p.read_text()) for p in paths]
    for key in ('pid','source_sha256','tgm_sha256','controller'):
        if before[key]!=after[key]:raise ValueError('Snapshot identity changed: '+key)
    cb,ca=before['realtime_controller'],after['realtime_controller']
    for key in ('sample_rate','single_step_dt','test_mode','pending_single_step'):
        if cb[key]!=ca[key]:raise ValueError('Controller changed: '+key)
    if cb['test_mode']>-2 or cb['pending_single_step'] or cb['sample_rate']<=0 or cb['single_step_dt']!=1./cb['sample_rate']:
        raise ValueError('Idle normal-mode single-step inputs required')
    rb,ra=before['runtime_contacts'],after['runtime_contacts']
    sb,sa=rb['sector_thermal_inputs'],ra['sector_thermal_inputs']
    for key in ('thermal_enabled','wear_enabled'):
        if rb['thermal_inputs'][key]!=ra['thermal_inputs'][key]:raise ValueError('Thermal/wear flag changed')
    for key in ('materials','circumferential_center_pairs'):
        if sb[key]!=sa[key]:raise ValueError('Prepared mass input changed: '+key)
    if [s['cells'] for s in sb['sectors']]!=[s['cells'] for s in sa['sectors']]:raise ValueError('Sector topology changed')
    schedule=thermal_sector_schedule(rb['thermal_inputs']['sector_phase'],cb['single_step_dt'],[s['cells'] for s in sb['sectors']])
    if schedule['final_phase']!=ra['thermal_inputs']['sector_phase']:raise ValueError('Unexpected phase increment')
    if len(schedule['selected_sectors'])!=1:raise ValueError('One selected sector required')
    rows=sb['states'];grid={(r['angular_cell'],r['material_index']):r for r in rows}
    if len(rows)!=648 or set(grid)!={(c,m) for c in range(72) for m in range(9)}:raise ValueError('Unique full648 input grid required')
    thickness=[[grid[c,m]['thickness_30'] for m in range(1,8)] for c in range(72)]
    materials=[{k.removeprefix('0x'):v for k,v in m.items()} for m in sb['materials'][1:8]]
    sector=schedule['selected_sectors'][0]
    result=sector_removed_mass(sb['sectors'][sector]['cells'],materials,thickness,sb['circumferential_center_pairs'])
    expected=sa['sectors'][sector]['fields'][:7]
    errors=[p-n for p,n in zip(result.fields_18_48,expected)]
    return dict(before=str(paths[0]),after=str(paths[1]),snapshot_sha256=[hashlib.sha256(p.read_bytes()).hexdigest() for p in paths],
                schedule=schedule,sector=sector,predicted=result.fields_18_48,native=expected,errors=errors,
                exact_fields=sum(e==0 for e in errors),nonzero_contributions=sum(c['removed_mass']!=0 for c in result.contributions),
                max_absolute_error=max(map(abs,errors)),contributions=result.contributions,
                limitations=['Validates removed mass/first moments/diagonal inertia for one native step',
                             'Uses incoming thickness before later contact abrasion; not total tyre inertia',
                             'Native center trig pairs captured explicitly; no host trigonometry substitution'])


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('before');parser.add_argument('after');parser.add_argument('--output',required=True)
    args=parser.parse_args();report=compare(args.before,args.after)
    Path(args.output).write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k not in ('contributions','limitations')},indent=2))
