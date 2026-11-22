"""Compare a complete, bounded native989870 enter/leave recording."""
import argparse
from dataclasses import asdict,is_dataclass
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from capture_runtime_force_phase import decode_epoch
from capture_rf2_qsa_snapshot import EXPECTED_SOURCE
from tyres.reconstruction.tgm_input import load_tgm
from tyres.reconstruction.native_sse import load_rsqrtss
from tyres.reconstruction.runtime_force_phase import compare_force_phase


def compare(source,directory,dll):
    model=load_tgm(source)
    before=json.loads((directory/'before.json').read_bytes())
    manifest=json.loads((directory/'manifest.json').read_bytes())
    if before['source_sha256']!=EXPECTED_SOURCE or manifest['source_sha256']!=EXPECTED_SOURCE:
        raise ValueError('Executable identity mismatch')
    if model.sha256!=before['tgm_sha256'] or model.sha256!=manifest['tgm_sha256']:
        raise ValueError('TGM identity mismatch')
    controller=before['realtime_controller'];dt=controller['single_step_dt']
    if controller['test_mode']>-2 or dt is None or controller['pending_single_step']!=0:
        raise ValueError('Idle normal SingleTimestep controller required')
    epochs=[];artifacts={}
    for phase in ('989870_enter','989870_leave'):
        path=directory/(phase+'.bin');raw=path.read_bytes()
        metadata=json.loads((directory/(phase+'-ranges.json')).read_bytes())
        digest=hashlib.sha256(raw).hexdigest();artifacts[path.name]=digest
        if digest!=metadata['sha256']:raise ValueError('Raw epoch hash mismatch')
        if metadata['phase']!=phase or metadata['runtime']!=before['runtime_contacts']['runtime'] or metadata['runtime']!=manifest['runtime']:
            raise ValueError('Boundary runtime/phase mismatch')
        epochs.append(decode_epoch(metadata,raw,extra_pool_indices=() if not epochs else epochs[0]['active_pool_indices']))
    records={c['pool_index']:c for c in epochs[1]['all_pool_records']}
    epochs[1]['runtime_contacts']['contacts']=[records[p] for p in epochs[0]['active_pool_indices']]
    result=compare_force_phase(model,before['runtime_contacts'],*epochs,dt=dt,rsqrtss=load_rsqrtss(dll))
    result.update(source_sha256=model.sha256,executable_sha256=EXPECTED_SOURCE,artifacts=artifacts,dt=dt)
    result['summary']=dict(contacts=len(result['contacts']),active_list_equal=result['active_list_equal'],
        force_errors=result['force_errors'],torque_errors=result['torque_comparison']['errors'],
        packed_states_equal=all(c['packed_states_equal'] for c in result['contacts']),
        active_indices_equal=all(c['active_index_equal'] for c in result['contacts']))
    for key in ('anchor_errors','history_velocity_errors','micro_history_errors','temperature_errors','coupling_errors'):
        result['summary']['max_'+key]=max((abs(v) for c in result['contacts'] for v in c[key]),default=0.)
    for key in ('thickness_error','reciprocal_error','remaining_time_error','wear_grip_error'):
        result['summary']['max_'+key]=max((abs(c[key]) for c in result['contacts']),default=0.)
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('source','directory','dll'):p.add_argument(name,type=Path)
    p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    if a.out.exists():p.error('Choose a new report path')
    result=compare(a.source,a.directory,a.dll)
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(result,indent=2,allow_nan=False,default=lambda v:asdict(v) if is_dataclass(v) else str(v)))
    print(json.dumps(result['summary'],indent=2))
