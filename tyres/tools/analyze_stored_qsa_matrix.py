"""Read-only structural-pattern interpretation of stored LookupV2 inverse fields."""
import argparse,hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from tgm_container_schema import inspect
from tyres.reconstruction.qsa_compliance import invert_compliance,PACKED_INVERSE_INDICES


def complete_pattern(values):
    if len(values)!=12:raise ValueError('Twelve packed inverse entries required')
    a,b,c,d,e,f,g,h,i,j,k,l=values
    return [[a,0.,0.,b,0.,0.],[0.,c,d,0.,e,f],[0.,-d,c,0.,-f,e],
            [g,0.,0.,h,0.,0.],[0.,i,j,0.,k,l],[0.,-j,i,0.,-l,k]]


def infnorm(matrix):return max(sum(abs(v) for v in row) for row in matrix)


def conditioning(matrix):
    result=invert_compliance(matrix)
    if result['status']!='solved':return {'status':'singular'}
    return dict(status='solved',condition_inf=infnorm(matrix)*infnorm(result['inverse']),
                inverse=result['inverse'],residual_max=result['diagnostic_max_identity_residual'])


def analyze(path,record_index=28):
    path=Path(path);data=inspect(path);lookup=data['lookup']
    if not lookup['length_matches'] or lookup['checksum_computed']!=lookup['checksum_stored']:
        raise ValueError('Lookup length/checksum not admitted')
    header=lookup['records'][record_index]['header_f64'];matrix=complete_pattern(header[12:])
    raw=conditioning(matrix)
    rows=[max(abs(v) for v in row) for row in matrix]
    if any(v==0 for v in rows):raise ValueError('Zero row')
    normalized=[[v/rows[r] for v in row] for r,row in enumerate(matrix)]
    cols=[max(abs(normalized[r][c]) for r in range(6)) for c in range(6)]
    if any(v==0 for v in cols):raise ValueError('Zero column')
    normalized=[[v/cols[c] for c,v in enumerate(row)] for row in normalized]
    return dict(source_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),record_index=record_index,
                header=header,stored_inverse_indices=list(PACKED_INVERSE_INDICES),
                interpretation='36-field completion is conditional on proven structural block pattern; only12 fields directly stored',
                completed_inverse=matrix,raw_numeric=raw,equilibrated=conditioning(normalized),
                row_scales=rows,column_scales=cols,
                caution='Raw condition number mixes units. Equilibration is a disclosed numerical diagnostic, not a physical normalization or native algorithm.')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('tgm',type=Path);p.add_argument('--record',type=int,default=28);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    result=analyze(a.tgm,a.record)
    with a.out.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2,allow_nan=False)
    print(json.dumps({'raw_condition_inf':result['raw_numeric']['condition_inf'],'equilibrated_condition_inf':result['equilibrated']['condition_inf'],'header12_23':result['header'][12:]}))
