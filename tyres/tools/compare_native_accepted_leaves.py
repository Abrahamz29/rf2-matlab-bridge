"""Independent accepted-leaf replay. No process access or capture mutation."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from capture_late_triangle import validate_directory, EXPECTED_SOURCE
from tyres.reconstruction.runtime_triangle_segment import triangle_segment_candidate


def bits(value):
    return struct.pack('<d',value).hex()


def compare_records(vertices,leaves,candidates):
    if len(leaves)!=len(candidates) or len(leaves)>504:
        raise ValueError('Complete bounded leaf/candidate pairing required')
    rows=[];matched=0;total=0;first=None
    for ordinal,(leaf,native) in enumerate(zip(leaves,candidates)):
        if len(native['point'])!=3 or len(native['normal'])!=3:
            raise ValueError('Native xyz shape')
        values=[native['depth'],*native['point'],*native['normal']]
        if not all(math.isfinite(v) for v in values):raise ValueError('Finite native values required')
        predicted=triangle_segment_candidate(vertices,leaf['start'],leaf['end'],leaf['pool_index'])
        row=dict(ordinal=ordinal,segment_index=leaf['segment_index'],pool_index=native['pool_index'])
        if predicted is None:
            row.update(exact=False,error='Captured accepted segment rejected by reconstructed leaf kernel')
        else:
            names=['depth','point.x','point.y','point.z','normal.x','normal.y','normal.z']
            computed=[predicted['depth'],*predicted['point'],*predicted['normal']]
            errors=[]
            for name,actual,expected in zip(names,computed,values):
                same=bits(actual)==bits(expected);matched+=same;total+=1
                if not same:errors.append(dict(field=name,computed=actual,native=expected,
                    computed_bits=bits(actual),native_bits=bits(expected),difference=actual-expected))
            id_equal=predicted['pool_index']==native['pool_index'];matched+=id_equal;total+=1
            if not id_equal:errors.insert(0,dict(field='pool_index',computed=predicted['pool_index'],native=native['pool_index']))
            row.update(exact=not errors,differences=errors)
        if not row['exact'] and first is None:first=row
        rows.append(row)
    return dict(candidate_count=len(rows),exact_candidates=sum(r['exact'] for r in rows),
                compared_fields=total,exact_fields=matched,first_divergence=first,rows=rows,
                status='empty_observation' if not rows else ('exact' if first is None else 'divergence'),
                limitation='Accepted leaf arithmetic only; does not validate BVH traversal or omitted candidates')


def compare(directory,tgm):
    directory=Path(directory);tgm=Path(tgm)
    manifest=json.loads((directory/'manifest.json').read_text())
    before=json.loads((directory/'before.json').read_text())
    tgm_hash=hashlib.sha256(tgm.read_bytes()).hexdigest()
    if manifest['source_sha256']!=EXPECTED_SOURCE or before['source_sha256']!=EXPECTED_SOURCE:
        raise ValueError('EXE identity mismatch')
    if manifest['tgm_sha256']!=tgm_hash or before['tgm_sha256']!=tgm_hash:
        raise ValueError('TGM identity mismatch')
    config=manifest['configuration']
    if config.get('accepted_leaves') is not True:raise ValueError('Accepted-leaf option not attested')
    if before['runtime_contacts']['runtime']!=config['runtime']:raise ValueError('Runtime identity mismatch')
    observation=json.loads(json.dumps(validate_directory(directory,config['runtime'],accepted_leaves=True)))
    if observation!=manifest['observation'] or observation!=json.loads((directory/'observation.json').read_text()):
        raise ValueError('Fresh raw decoding differs from saved observation')
    if observation['result']=='empty_triangle_list':
        report=compare_records([],[],[])
    else:
        inp,out=observation['epochs']
        report=compare_records(inp['vertices'],observation['accepted_leaves'],out['candidates'])
    names=['before.json','manifest.json','observation.json','completion.json']
    for phase in observation['raw_sha256']:
        names.extend([phase+'.bin',phase+'-ranges.json'])
    report.update(capture=str(directory.resolve()),source_sha256=EXPECTED_SOURCE,tgm_sha256=tgm_hash,
                  files_sha256={n:hashlib.sha256((directory/n).read_bytes()).hexdigest() for n in names})
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('directory',type=Path)
    parser.add_argument('--tgm',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    report=compare(args.directory,args.tgm)
    with args.out.open('x',encoding='utf-8') as f:
        json.dump(report,f,indent=2,allow_nan=False);f.write('\n')
    print(json.dumps({k:report[k] for k in ('status','candidate_count','exact_candidates','exact_fields','compared_fields')}))
    if report['status']=='divergence':sys.exit(1)
