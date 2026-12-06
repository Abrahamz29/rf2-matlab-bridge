"""Exercise bounded prescribed controls through the coupled C hybrid for 480 steps."""
from __future__ import annotations
import argparse
import json
import math
from pathlib import Path
import struct
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'tyres/tools')]
from tyre_test_runtime import run

def verify(dll,out,short):
    out.mkdir(parents=True,exist_ok=False)
    tgm=ROOT/'tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm'
    reports={}
    for name,controls in (
        ('camber_plus',dict(camber_deg=3.)),('camber_minus',dict(camber_deg=-3.)),
        ('lateral_plus',dict(lateral_velocity_m_s=2.)),('lateral_minus',dict(lateral_velocity_m_s=-2.)),
        ('braking',dict(slip_ratio=-.25)),
        ('mixed',dict(lateral_velocity_m_s=2.,camber_deg=3.,slip_ratio=-.25))):
        request=dict(model=str(tgm),programme=dict(steps=480,deflection_m=.045,**controls),
                     options=dict(backend='hybrid_c_contact',nativeLibrary=str(dll)))
        result=run(request)
        for field in ('force_N','torque_Nm','ring_position_m','ring_velocity_m_s','ring_angular_velocity_rad_s'):
            assert all(math.isfinite(x) for row in result['result'][field] for x in row),(name,field)
        for field in ('gas_absolute_pressure_Pa','gas_temperature_K','max_accumulated_wear_m'):
            assert all(math.isfinite(x) for x in result['result'][field]),(name,field)
        old=json.loads((short/(name+'.json')).read_text())
        for i,row in enumerate(old['rows']):
            for field in ('force_N','torque_Nm'):
                assert struct.pack('<3d',*row[field])==struct.pack('<3d',*result['result'][field][i]),(name,i+1,field)
        (out/(name+'.json')).write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
        reports[name]=dict(steps=480,finite=True,short_source_force_torque_bit_exact_steps=len(old['rows']),
                           final_force_N=result['result']['force_N'][-1],
                           final_torque_Nm=result['result']['torque_Nm'][-1],
                           elapsed_s=result['timing']['solve_and_collect_seconds'])
        print(name,reports[name],flush=True)
    report=dict(cases=reports,native_parity_claim=False,
                scope='Pinned R1 fixed-height dry flat scene; no native nonzero-control equality inferred.')
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dll',required=True,type=Path)
    parser.add_argument('--out',required=True,type=Path)
    parser.add_argument('--short',required=True,type=Path)
    args=parser.parse_args()
    verify(args.dll.resolve(),args.out.resolve(),args.short.resolve())
