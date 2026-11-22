"""Compare source plane-stiffness preparation with all captured native profiles."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from tyres.reconstruction.tgm_input import load_tgm
from tyres.reconstruction.qsa_geometry import geometry_from_tgm
from tyres.reconstruction.qsa_initialization import build_mesh
from tyres.reconstruction.qsa_preparation import source_plane_coefficients


def compare(snapshot,tgm):
    data=snapshot.read_bytes();native=json.loads(data);model=load_tgm(tgm).require_valid()
    if native['tgm_sha256']!=model.sha256:raise ValueError('Source hash mismatch')
    if set(native['ui_flags'])!={'0x8','0x23a4','0x16a0'} or any(native['ui_flags'].values()):raise ValueError('All native idle flags must be verified')
    source=geometry_from_tgm(model)
    generated=build_mesh([g.inner for g in source],[g.outer for g in source],section_count=native['sections'],layer_count=native['layers'])
    reference=tuple(p['plane_stiffness_2c8'] for p in native['profile']);results={}
    for name,positions in (('native_positions',[p['position'] for p in native['states']]),('source_positions',[p.position for p in generated])):
        result=source_plane_coefficients(model,positions,temperature=native['settings_f64']['0x60'],sections=native['sections'],layers=native['layers'])
        actual=tuple(p.stiffness for p in result)
        errors=tuple(abs(a-b) for a,b in zip(actual,reference))
        results[name]={'count':len(actual),'binary64_equal_values':sum(struct.pack('<d',a)==struct.pack('<d',b) for a,b in zip(actual,reference)),
                       'max_absolute_error':max(errors),'max_relative_error':max(error/abs(value) if value else error for error,value in zip(errors,reference)),
                       'values':actual,'cross_norm_sums':[p.cross_norm_sum for p in result]}
    return {'source_sha256':model.sha256,'snapshot_sha256':hashlib.sha256(data).hexdigest(),
            'binary_sha256':native['source_sha256'],'temperature_k':native['settings_f64']['0x60'],
            'results':results,'limitations':['Idle snapshot is not atomic','Coefficient comparison only; no loaded trajectory validation']}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('snapshot',type=Path);p.add_argument('tgm',type=Path);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    if a.out.resolve() in (a.snapshot.resolve(),a.tgm.resolve()):p.error('Output must differ from inputs')
    report=compare(a.snapshot,a.tgm);a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    print(json.dumps({name:{k:v for k,v in result.items() if k not in ('values','cross_norm_sums')} for name,result in report['results'].items()},indent=2))


if __name__=='__main__':main()
