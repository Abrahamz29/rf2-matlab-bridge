"""Offline hub drift check from optional retained native coupling snapshots.

Cold16 fixture has GoalLoad=-1 and FreeRolling=0. It can verify hub inertial
state/drift, not active target-load or free-rolling trajectory equivalence.
"""
from __future__ import annotations
import argparse
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import struct
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'tyres/tools')]
from analyze_r1_linked_wear_motion import load
from tyres.reconstruction.runtime_rigid_ring import RigidRingState
from tyres.reconstruction.runtime_ring_coupling import CoupledBody
from tyres.reconstruction.runtime_ttool_hub_controller import initial_hub_state,advance_hub_controller

def decode(data):
    if len(data)!=0x150: raise ValueError('Expected native 0x150-byte coupled-body snapshot')
    values=lambda offset,n=3:struct.unpack_from('<'+str(n)+'d',data,offset)
    # Recorder omitted the last principal inertia; constructor source is .35.
    return RigidRingState(values(0x40),values(0x28),values(0x90,9),values(0x110),values(0xe0),
        values(0x58,1)[0],(*values(0x140,2),.35),values(0xf8),values(0x60,6),struct.unpack_from('<I',data,0xd8)[0])

def equal(actual,expected):
    a,b=asdict(actual),asdict(expected)
    fields={}
    for key in a:
        x=a[key] if isinstance(a[key],tuple) else (a[key],)
        y=b[key] if isinstance(b[key],tuple) else (b[key],)
        fields[key]=all(struct.pack('<d',u)==struct.pack('<d',v) for u,v in zip(x,y))
    return fields

def verify(capture,out):
    manifest=json.loads((capture/'manifest.json').read_text())
    if manifest['motion']['runtime_steps']!=16: raise ValueError('Expected bounded cold16 capture')
    runtime,thread=manifest['runtime'],manifest['thread']
    _,ranges=load(capture,1,'coupling_enter',runtime,thread)
    first=decode(ranges['coupled_body'])
    motion=CoupledBody(first.position,first.velocity,first.orientation,first.angular_velocity,(0.,0.,0.),(0.,0.,0.))
    state=initial_hub_state(motion,rotation_counter=first.rotation_counter)
    initial_fields=equal(state,first)
    assert all(initial_fields.values()),initial_fields
    rows=[]
    for step in range(1,16):
        _,leave=load(capture,step,'coupling_leave',runtime,thread)
        data=leave['coupled_body']
        result=advance_hub_controller(state,reaction_force=struct.unpack_from('<3d',data,0x10),
            reaction_torque=struct.unpack_from('<3d',data,0x128),goal_load_n=-1.,free_rolling=False)
        state=result.state
        _,following=load(capture,step+1,'coupling_enter',runtime,thread)
        expected=decode(following['coupled_body']);fields=equal(state,expected)
        assert all(fields.values()),(step,fields)
        rows.append(dict(from_step=step,to_step=step+1,all_hub_state_fields_bitwise_exact=True))
    report=dict(initial_hub_fields_exact=initial_fields,transitions=rows,initial_rotation_counter=first.rotation_counter,
        captured_hub_mass_kg=struct.unpack_from('<d',ranges['coupled_body'],8)[0],
        source_principal_inertia_z=.35,active_target_load_native_validated=False,
        active_free_rolling_native_validated=False,
        source_hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in
            (Path(__file__),ROOT/'tyres/reconstruction/runtime_ttool_hub_controller.py')},
        scope='Initial kinematics/repair phase from native; source constructor hub mass/inertia; hub state carried through fifteen disabled-control transitions. No native active-control parity claim.')
    out.write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--capture',required=True,type=Path);p.add_argument('--out',required=True,type=Path)
    args=p.parse_args();verify(args.capture.resolve(),args.out.resolve())
