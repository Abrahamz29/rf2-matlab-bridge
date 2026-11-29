"""Replay one freshly decoded late-triangle admission against Mod Mode fields."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from capture_late_triangle import validate_directory
from capture_rf2_qsa_snapshot import EXPECTED_SOURCE
from tyres.reconstruction.runtime_collision_admission import CollisionCandidate,admit_prepared_candidates
from tyres.reconstruction.runtime_collision_prune import UNVISITED_DEPTH


FIELDS=('depth','normal_x','normal_y','normal_z','plane_constant','primitive_pointer')


def bits(value):
    return struct.unpack('<Q',struct.pack('<d',value))[0]


def number(raw_bits):
    return struct.unpack('<d',struct.pack('<Q',raw_bits))[0]


def compare(decoded,primitive):
    if decoded['result']!='nonempty_triangle' or 'admission' not in decoded:
        raise ValueError('Nonempty admission observation required')
    candidates=decoded['epochs'][-1]['candidates'];observed=decoded['admission']
    pre=observed['pre'];post=observed['post']
    pre_rows={r['pool_index']:r for r in pre['candidate_records']}
    post_rows={r['pool_index']:r for r in post['candidate_records']}
    active=pre['active_pool_indices']
    pool={index:dict(active_index=i,depth=0.) for i,index in enumerate(active) if index not in pre_rows}
    for index,row in pre_rows.items():
        pool[index]=dict(active_index=row['active_index'],depth=number(row['fields_bits'][0]))
    events=[CollisionCandidate(c['pool_index'],c['depth'],tuple(c['point']),tuple(c['normal']),primitive)
            for c in candidates]
    replay=admit_prepared_candidates(active,pool,events)
    selected={r['pool_index'] for r in replay['trace'] if r['selected']}
    admitted={r['pool_index'] for r in replay['trace'] if r['admitted']}
    expected_active=list(replay['active_pool_indices']);actual_active=post['active_pool_indices']
    first=None;exact_active=0
    for i in range(max(len(expected_active),len(actual_active))):
        a=expected_active[i] if i<len(expected_active) else None
        b=actual_active[i] if i<len(actual_active) else None
        if a==b:exact_active+=1
        elif first is None:first=dict(kind='active_list',ordinal=i,expected=a,native=b)
    exact_indices=0;exact_qwords=0;rows=[]
    for index,before in pre_rows.items():
        after=post_rows[index];state=replay['pool'][index]
        predicted=list(before['fields_bits'])
        if index in selected or index in admitted:predicted[0]=bits(state['depth'])
        if index in selected:
            predicted[1:4]=[bits(v) for v in state['normal']]
            predicted[4]=bits(state['plane_constant'])
            predicted[5]=state['primitive_pointer']
        if state['active_index']==after['active_index']:exact_indices+=1
        elif first is None:first=dict(kind='active_index',pool_index=index,expected=state['active_index'],native=after['active_index'])
        differences=[]
        for name,a,b in zip(FIELDS,predicted,after['fields_bits']):
            if a==b:exact_qwords+=1
            else:
                difference=dict(field=name,expected_bits=f'{a:016x}',native_bits=f'{b:016x}')
                differences.append(difference)
                if first is None:first=dict(kind='candidate_field',pool_index=index,**difference)
        rows.append(dict(pool_index=index,admitted=index in admitted,selected=index in selected,
                         pre_sentinel_bits=before['fields_bits'][0]==bits(UNVISITED_DEPTH),
                         exact_index=state['active_index']==after['active_index'],
                         exact_qwords=6-len(differences),differences=differences))
    return dict(status='exact' if first is None else 'divergent',candidate_count=len(candidates),
                unique_candidate_count=len(pre_rows),pre_active_count=len(active),
                native_post_active_count=len(actual_active),predicted_post_active_count=len(expected_active),
                exact_active_slots=exact_active,compared_active_slots=max(len(expected_active),len(actual_active)),
                exact_candidate_indices=exact_indices,compared_candidate_indices=len(pre_rows),
                exact_qwords=exact_qwords,compared_qwords=6*len(pre_rows),
                sentinel_pre_count=sum(r['pre_sentinel_bits'] for r in rows),
                admitted_count=sum(r['admitted'] for r in rows),selected_count=sum(r['selected'] for r in rows),
                first_divergence=first,rows=rows,
                limitation='Prepared aab010 candidates only; no independent BVH, inactive admission, or later contact lifecycle proof')


def run(directory,tgm,out):
    directory=Path(directory);tgm=Path(tgm);out=Path(out)
    if out.exists():raise ValueError('Fresh report required')
    manifest=json.loads((directory/'manifest.json').read_text())
    before=json.loads((directory/'before.json').read_text())
    runtime=manifest['configuration']['runtime']
    if manifest['source_sha256']!=EXPECTED_SOURCE or before['source_sha256']!=EXPECTED_SOURCE or not manifest['configuration'].get('admission'):
        raise ValueError('Source/admission gate')
    tgm_hash=hashlib.sha256(tgm.read_bytes()).hexdigest()
    if manifest['tgm_sha256']!=tgm_hash or before['tgm_sha256']!=tgm_hash or before['runtime_contacts']['runtime']!=runtime:
        raise ValueError('TGM/runtime gate')
    observed=validate_directory(directory,runtime,admission=True)
    canonical=json.loads(json.dumps(observed,allow_nan=False))
    if json.loads((directory/'observation.json').read_text())!=canonical or manifest['observation']!=canonical:
        raise ValueError('Saved observation differs from fresh decode')
    input_meta=json.loads((directory/'triangle_input-ranges.json').read_text())
    primitive=int(input_meta['primitive'],16)
    result=compare(observed,primitive)
    result.update(source_sha256=EXPECTED_SOURCE,tgm_sha256=tgm_hash,
                  capture=str(directory.resolve()),primitive_pointer=f'0x{primitive:x}',
                  files_sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest()
                                for p in sorted(directory.iterdir()) if p.is_file()})
    temp=out.with_name(out.name+'.tmp')
    with temp.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2,allow_nan=False);f.write('\n')
    temp.rename(out)
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('capture_dir',type=Path)
    parser.add_argument('--tgm',required=True,type=Path);parser.add_argument('--out',required=True,type=Path)
    args=parser.parse_args();report=run(args.capture_dir,args.tgm,args.out)
    print(json.dumps({k:report[k] for k in ('status','candidate_count','exact_active_slots','exact_candidate_indices','exact_qwords','first_divergence')}))
