"""Read-only audit of linked sector/contact/gas persistent-state barriers."""
import argparse,hashlib,json,math,struct
from pathlib import Path
from capture_runtime_linked_phases import validate_directory
from capture_runtime_force_phase import EpochMemory
from capture_rf2_qsa_snapshot import EXPECTED_SOURCE

GAS_FIELDS=('volume_m3_12b0','amount_mol_12b8','gas_temperature_k_12c0','absolute_pressure_pa_12c8',
            'carcass_temperature_k_12d0','patch_load_sum_n_12d8','normal_load_sum_n_12e0','extra_12e8','extra_12f0')


def audit(directory):
    directory=Path(directory);manifest=json.loads((directory/'manifest.json').read_text());before=json.loads((directory/'before.json').read_text())
    if manifest['source_sha256']!=EXPECTED_SOURCE or before['source_sha256']!=EXPECTED_SOURCE:raise ValueError('Executable identity mismatch')
    if manifest['tgm_sha256']!=before['tgm_sha256']:raise ValueError('TGM identity mismatch')
    runtime=manifest['configuration']['runtime']
    if runtime!=before['runtime_contacts']['runtime']:raise ValueError('Runtime identity mismatch')
    records,thread=validate_directory(directory,runtime)
    if records!=manifest['records'] or thread!=manifest['thread']:raise ValueError('Manifest hash/order/thread mismatch')
    epochs=[];raws=[];base=int(runtime,16)
    for record in records:
        stem=f"{record['sequence']:03d}";meta=json.loads((directory/(stem+'-ranges.json')).read_text());raw=(directory/(stem+'.bin')).read_bytes();memory=EpochMemory(meta,raw)
        values=struct.unpack('<9d',memory.read(base+0x12b0,72,'gas block'))
        if not all(map(math.isfinite,values)):raise ValueError('Nonfinite gas observables')
        gas=dict(zip(GAS_FIELDS,values));sectors=[]
        for i in range(8):
            weighted,heat=struct.unpack('<2d',memory.read(base+0x400+i*0x60+0x50,16,'sector thermal observables'))
            sectors.append(dict(index=i,weighted_temperature_50=weighted,heat_58=heat))
        epochs.append(dict(**record,gas=gas,sectors=sectors,angular_velocity=struct.unpack('<3d',memory.read(base+0xef0,24,'angular velocity')),
            force=struct.unpack('<3d',memory.read(base+0xe20,24,'force')),torque=struct.unpack('<3d',memory.read(base+0xf38,24,'torque'))))
        raws.append(raw)
    transitions=[]
    for i,(a,b) in enumerate(zip(epochs,epochs[1:])):
        changes={k:b['gas'][k]-a['gas'][k] for k in GAS_FIELDS if b['gas'][k]!=a['gas'][k]}
        sector_changes=[dict(index=j,weighted_delta=b['sectors'][j]['weighted_temperature_50']-a['sectors'][j]['weighted_temperature_50'],heat_delta=b['sectors'][j]['heat_58']-a['sectors'][j]['heat_58']) for j in range(8) if a['sectors'][j]!=b['sectors'][j]]
        transitions.append(dict(from_sequence=i,to_sequence=i+1,from_phase=a['phase']+'_'+a['edge'],to_phase=b['phase']+'_'+b['edge'],
            all_captured_bytes_equal=raws[i]==raws[i+1],gas_deltas=changes,sector_changes=sector_changes))
    return dict(source_sha256=manifest['source_sha256'],tgm_sha256=manifest['tgm_sha256'],runtime=runtime,thread=thread,
        directory=str(directory),before_active_contacts=before['runtime_contacts']['active_count'],
        controller_dt_metadata=before['realtime_controller']['single_step_dt'],epochs=epochs,transitions=transitions,
        model_admission=dict(sector='not independently replayable from this capture',contacts='not independently replayable from this capture',gas='output and main dynamic inputs present; constant/flag admission incomplete'),
        missing_inputs=dict(sector=['Selected sector index/argument and thermal phase3f8','Ten selected cell states x9materials x5depths, thickness/transfer/timer/history','Prepared thermal materials or allsource construction inputs','thermal/wear flags13d0/13d1','Cp axis/value/boundary policy and1268','radius718,emissivity1250,historyb58/b60'],
            contacts=['Force-phase active list and fullcontactrecords','Current collision cache/terrain/primitive records','Patch/material tables and thermal flags'],
            gas=['thermal_enabled13d0','Prepared Cp axis/value/boundary policy','gas_factor1268','Volume lookup axes/inverse steps/boundary policies and coefficients; source table may substitute only after identity/producer admission']),
        limitations=['Same invocation and thread established by capture validation; bounded observable equality is not equality of unrecorded state',
            'before.json has no full thermal grid/Cp/volume table; earlier independent snapshots cannot fill dynamic gaps',
            'Controller dt is metadata; actual function arguments are not recorded','Before idle active count0 is not a force-phase active-list capture'])

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('directory',type=Path);p.add_argument('--out',required=True,type=Path);a=p.parse_args()
    if a.out.exists():p.error('Choose new output')
    r=audit(a.directory);a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(r,indent=2,allow_nan=False),encoding='utf-8')
    print(json.dumps({'barriers':len(r['epochs']),'before_active_contacts':r['before_active_contacts'],'model_admission':r['model_admission']}))
