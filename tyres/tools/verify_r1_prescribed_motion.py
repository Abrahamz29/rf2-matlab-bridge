"""Bounded source-only lateral/camber controls; no nonzero native parity claim."""
from __future__ import annotations
import argparse
from dataclasses import asdict,replace
import hashlib
import json
import math
from pathlib import Path
import pickle
import struct
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'tyres/tools')]
from runtime_r1_engine_v4 import from_tgm,advance,straight_hub_motion
from tyres.reconstruction.runtime_r1_scenario import R1OperatingPoint
from tyres.reconstruction.runtime_r1_prescribed_motion import prescribed_hub_motion

def orthogonality(o):
    return max(abs(sum(o[3*r+k]*o[3*s+k] for k in range(3))-(1. if r==s else 0.))
               for r in range(3) for s in range(3))

def run_case(tgm,point,steps=32):
    scene,state=from_tgm(tgm,scenario=point)
    initial=asdict(scene.hub_initial)
    rows=[];max_orthogonal=0.;max_spin_axis_error=0.
    for step in range(1,steps+1):
        hub=prescribed_hub_motion(scene,step,scene.force.dt)
        max_orthogonal=max(max_orthogonal,orthogonality(hub.orientation))
        spin=-(point.longitudinal_velocity_m_s*(1.+point.slip_ratio))/point.nominal_radius_m
        max_spin_axis_error=max(max_spin_axis_error,max(abs(hub.angular_velocity[i]-spin*hub.orientation[3*i]) for i in range(3)))
        assert hub.position[1]==point.nominal_radius_m-point.deflection_m
        state,row=advance(scene,state,hub,scene.force.dt)
        assert all(math.isfinite(v) for v in (*row['force'],*row['torque'],state.gas.temperature_k,state.gas.absolute_pressure_pa))
        rows.append(dict(step=step,hub=asdict(hub),force_N=row['force'],torque_Nm=row['torque'],
                         gas_pressure_Pa=state.gas.absolute_pressure_pa,active=row['active']))
    assert max_orthogonal<1e-14 and max_spin_axis_error<1e-12
    return dict(scenario=asdict(point),steps=steps,initial_hub=initial,rows=rows,
                maximum_orientation_orthogonality_error=max_orthogonal,
                maximum_spin_axis_error=max_spin_axis_error,
                status='source_only_controls_exercised_not_native_parity')

def verify(out):
    out.mkdir(parents=True,exist_ok=False)
    tgm=ROOT/'tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm'
    base=R1OperatingPoint(deflection_m=.045,slip_ratio=.25)
    scene,a=from_tgm(tgm,scenario=base)
    _,b=from_tgm(tgm,scenario=replace(base,lateral_velocity_m_s=0.,camber_deg=0.))
    assert pickle.dumps(a)==pickle.dumps(b)
    for step in range(1,17):
        old=straight_hub_motion(scene,step,scene.force.dt)
        new=prescribed_hub_motion(scene,step,scene.force.dt)
        assert pickle.dumps(old)==pickle.dumps(new)
        a,ra=advance(scene,a,old,scene.force.dt)
        b,rb=advance(scene,b,new,scene.force.dt)
        assert pickle.dumps((a,ra))==pickle.dumps((b,rb)),step
    # Saved earlier zero-control run gives an additional pre-change result gate.
    saved=json.loads((ROOT/'tyres/output/reconstruction/tyretest-bridge-parity-20261206-final/cold45-hybrid.json').read_text())
    assert struct.pack('<3d',*ra['force'])==struct.pack('<3d',*saved['result']['force_N'][-1])
    assert struct.pack('<3d',*ra['torque'])==struct.pack('<3d',*saved['result']['torque_Nm'][-1])
    cases={}
    for name,values in (
        ('baseline',{}),('lateral_plus',dict(lateral_velocity_m_s=2.)),
        ('lateral_minus',dict(lateral_velocity_m_s=-2.)),
        ('camber_plus',dict(camber_deg=3.)),('camber_minus',dict(camber_deg=-3.)),
        ('braking',dict(slip_ratio=-.25)),
        ('locked',dict(slip_ratio=-1.)),
        ('mixed',dict(lateral_velocity_m_s=2.,camber_deg=3.,slip_ratio=-.25))):
        result=run_case(tgm,replace(base,**values))
        (out/(name+'.json')).write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
        cases[name]=result
        print(name,result['rows'][-1]['force_N'],flush=True)
    # Qualitative physical checks, not imposed left/right force symmetry.
    assert cases['lateral_plus']['rows'][-1]['force_N'][0]<0.
    assert cases['lateral_minus']['rows'][-1]['force_N'][0]>0.
    assert cases['baseline']['rows'][-1]['force_N'][2]<0.
    assert cases['braking']['rows'][-1]['force_N'][2]>0.
    assert cases['locked']['rows'][-1]['force_N'][2]>0.
    assert cases['camber_plus']['rows'][-1]['force_N']!=cases['camber_minus']['rows'][-1]['force_N']
    invalid=[dict(lateral_velocity_m_s=3.01),dict(camber_deg=5.01),dict(camber_deg=float('nan')),
             dict(slip_ratio=-1.01),dict(slip_ratio=1.01),dict(longitudinal_velocity_m_s=-1.),
             dict(longitudinal_velocity_m_s=0.,lateral_velocity_m_s=1.)]
    for values in invalid:
        try: replace(base,**values)
        except ValueError: pass
        else: raise AssertionError(('invalid controls accepted',values))
    report=dict(zero_control_raw_exact_steps=16,zero_control_matches_prior_final_force_torque=True,
        source_only_cases={name:dict(steps=row['steps'],final_force_N=row['rows'][-1]['force_N'],
                                    final_torque_Nm=row['rows'][-1]['torque_Nm']) for name,row in cases.items()},
        invalid_controls_rejected=len(invalid),nonzero_controls_native_validated=False,
        tgm_sha256=hashlib.sha256(tgm.read_bytes()).hexdigest(),
        source_hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in
            (Path(__file__),ROOT/'tyres/reconstruction/runtime_r1_scenario.py',
             ROOT/'tyres/reconstruction/runtime_r1_prescribed_motion.py',ROOT/'tyres/tools/runtime_r1_engine_v3.py')})
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',required=True,type=Path)
    verify(p.parse_args().out.resolve())
