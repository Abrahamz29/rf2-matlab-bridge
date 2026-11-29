"""Offline complete candidate-set replay from a bounded full-tree capture."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from capture_full_triangle_bvh import validate_directory,EXPECTED_SOURCE
from rf2_full_triangle_bvh_schema import compact_observation
from tyres.reconstruction.runtime_triangle_bvh import candidates_from_bvh


FIELDS=('pool_index','depth','point.x','point.y','point.z','normal.x','normal.y','normal.z')


def _bits(value):return struct.pack('<d',value).hex()


def compare_records(decoded):
    if decoded['result']=='empty_triangle_list':
        return dict(status='empty_observation',candidate_count=0,exact_candidates=0,
                    compared_fields=0,exact_fields=0,first_divergence=None,
                    traversal=dict(visited_nodes=0,visited_leaves=0,visited_segments=0))
    inp=decoded['input'];native=decoded['output']['candidates']
    replay=candidates_from_bvh(inp['vertices'],inp['nodes'],inp['segments'],inp['pool_ids'])
    expected=replay['candidates'];trace=replay['trace']
    counts={name:sum(action==name for _,action in trace) for name in
            ('internal','leaf','aabb_reject','plane_min_reject','plane_max_reject')}
    traversal=dict(visited_nodes=len(trace),visited_leaves=counts['leaf'],
                   visited_segments=len(replay['segment_indices']),culling=counts)
    first=None;exact=0;fields_exact=0;fields_total=0;rows=[]
    if len(expected)!=len(native):
        first=dict(kind='candidate_count',predicted=len(expected),native=len(native))
    for ordinal,(calculated,observed) in enumerate(zip(expected,native)):
        a=(calculated['pool_index'],calculated['depth'],*calculated['point'],*calculated['normal'])
        b=(observed['pool_index'],observed['depth'],*observed['point'],*observed['normal'])
        differences=[]
        for name,x,y in zip(FIELDS,a,b):
            same=x==y if name=='pool_index' else _bits(x)==_bits(y)
            fields_total+=1;fields_exact+=same
            if not same:
                diff=dict(field=name,predicted=x,native=y)
                if name!='pool_index':diff.update(predicted_bits=_bits(x),native_bits=_bits(y))
                differences.append(diff)
                if first is None:first=dict(kind='candidate_field',ordinal=ordinal,**diff)
        exact+=not differences
        rows.append(dict(ordinal=ordinal,pool_index=observed['pool_index'],exact=not differences,differences=differences))
    return dict(status='exact' if first is None else 'divergent',candidate_count=len(native),
                predicted_candidate_count=len(expected),exact_candidates=exact,
                compared_fields=fields_total,exact_fields=fields_exact,
                first_divergence=first,traversal=traversal,rows=rows,
                limitation='One captured prepared BVH/segment epoch, not source-only segment construction or contact persistence')


def run(directory,tgm,out):
    directory=Path(directory);tgm=Path(tgm);out=Path(out)
    if out.exists():raise ValueError('Fresh report path required')
    manifest=json.loads((directory/'manifest.json').read_text())
    before=json.loads((directory/'before.json').read_text())
    tgm_hash=hashlib.sha256(tgm.read_bytes()).hexdigest()
    if (manifest['source_sha256']!=EXPECTED_SOURCE or before['source_sha256']!=EXPECTED_SOURCE or
        manifest['configuration'].get('full_tree') is not True):
        raise ValueError('EXE/full-tree gate')
    if manifest['tgm_sha256']!=tgm_hash or before['tgm_sha256']!=tgm_hash:
        raise ValueError('TGM identity gate')
    runtime=manifest['configuration']['runtime']
    if before['runtime_contacts']['runtime']!=runtime:raise ValueError('Runtime identity')
    decoded=validate_directory(directory,runtime)
    compact=compact_observation(decoded)
    if compact!=manifest['observation'] or compact!=json.loads((directory/'observation.json').read_text()):
        raise ValueError('Fresh raw decode differs from saved observation')
    result=compare_records(decoded)
    result.update(capture=str(directory.resolve()),source_sha256=EXPECTED_SOURCE,tgm_sha256=tgm_hash,
                  files_sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest()
                                for p in sorted(directory.iterdir()) if p.is_file()})
    temporary=out.with_name(out.name+'.tmp')
    with temporary.open('x',encoding='utf-8') as handle:
        json.dump(result,handle,indent=2,allow_nan=False);handle.write('\n')
    temporary.rename(out)
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('capture_dir',type=Path)
    parser.add_argument('--tgm',required=True,type=Path);parser.add_argument('--out',required=True,type=Path)
    args=parser.parse_args();report=run(args.capture_dir,args.tgm,args.out)
    print(json.dumps({key:report[key] for key in ('status','candidate_count','exact_candidates','exact_fields','compared_fields','first_divergence')}))
    if report['status']=='divergent':sys.exit(1)
