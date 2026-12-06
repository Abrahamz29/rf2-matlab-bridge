"""Compare the C step prefix against Python; no nonlinear or runtime trajectory solve."""
import argparse
import ctypes as ct
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import random
import struct
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'tyres/tools'),str(ROOT/'tyres/reconstruction')]
from runtime_c_primitives_adapter import Axis,Lookup,Ring,Gas,_pack,_unpack
from runtime_r1_engine_v4 import from_tgm
from replay_r1_linked_force_from_pool import _pack_ring
from tyres.reconstruction.lookup_query import _query_axes,query_lookup,R1_BOUNDARY_POLICY
from tyres.reconstruction.runtime_caller_prepare import prepare_collision_ring


class Prepared(ct.Structure):
    _fields_=[('ring',Ring),('mass',ct.c_double),('carcass_temperature',ct.c_double),
              ('rotation_squared',ct.c_double),('cached_inertia',ct.c_double*3),
              ('force',ct.c_double*3),('torque',ct.c_double*3),('runtime52',ct.c_float*52),
              ('header',ct.c_uint8*0x1408)]


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def exact(a,b):
    a,b=tuple(a),tuple(b)
    assert len(a)==len(b)
    assert struct.pack(f'<{len(a)}d',*a)==struct.pack(f'<{len(b)}d',*b),(a,b)


def reference(scene,prior,gas,header):
    h=bytearray(header)
    mean=struct.unpack_from('<d',h,0x450)[0]
    for i in range(1,8):mean=mean+struct.unpack_from('<d',h,0x450+i*0x60)[0]
    mean=mean*struct.unpack_from('<d',h,0x3f0)[0]
    w=prior.angular_velocity;r2=(w[0]*w[0]+w[1]*w[1])+w[2]*w[2]
    row=scene.lookup((gas.absolute_pressure_pa-101325.,mean,r2))['runtime52']
    prepared=prepare_collision_ring(prior,row,
        old_cached_inertia=struct.unpack_from('<3d',h,0xf70),
        sector_inertias=tuple(struct.unpack_from('<3d',h,0x438+i*0x60) for i in range(8)),
        base_mass=scene.base_ring_mass,
        sector_removed_masses=tuple(struct.unpack_from('<d',h,0x418+i*0x60)[0] for i in range(8)))
    _pack_ring(h,prepared.state)
    for offset,values in ((0xe18,(prepared.mass,)),(0xf70,prepared.cached_inertia),
            (0xe20,prepared.force),(0xf38,prepared.torque),(0x12d0,(mean,))):
        struct.pack_into(f'<{len(values)}d',h,offset,*values)
    struct.pack_into('<52f',h,0x1020,*row)
    return prepared,mean,r2,row,bytes(h)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--tgm',type=Path,required=True);p.add_argument('--compiler',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=False)
    native=ROOT/'tyres/tools/native'
    sources=[native/(name+suffix) for name in ('rf2_runtime_step_prepare','rf2_runtime_step_finish','rf2_runtime_core') for suffix in ('.c','.h')]
    hashes={path.name:sha(path) for path in sources};compiler=a.compiler.resolve(strict=True)
    target=(a.out/'step_prepare.dll').resolve()
    command=[str(compiler),'-std=c11','-O2','-Wall','-Wextra','-Werror','-fno-fast-math',
        '-ffp-contract=off','-fno-tree-vectorize','-msse2','-mno-avx','-shared',
        *(str(path) for path in sources if path.suffix=='.c'),'-o',str(target)]
    env=os.environ.copy();env['PATH']=str(compiler.parent)+os.pathsep+env.get('PATH','')
    subprocess.run(command,env=env,check=True)
    assembly=subprocess.run([str(compiler.with_name('objdump.exe')),'-d',str(target)],env=env,
        check=True,text=True,capture_output=True).stdout
    assert not any(word in assembly for word in ('vfmadd','vfmsub','vfnmadd','vfnmsub'))
    assert hashes=={path.name:sha(path) for path in sources}
    dll=ct.CDLL(str(target));dll.rf2_rt_step_prepare.restype=ct.c_int
    dll.rf2_rt_step_prepare.argtypes=[ct.POINTER(Lookup),ct.c_double,ct.POINTER(Ring),
        ct.POINTER(Gas),ct.POINTER(ct.c_uint8),ct.c_size_t,ct.POINTER(Prepared)]
    dll.rf2_rt_lookup_validate.argtypes=[ct.POINTER(Lookup)]
    docs=[]
    def factory(doc):
        docs.append(doc)
        return lambda q:query_lookup(doc,q,boundary_policy=R1_BOUNDARY_POLICY)
    scene,state=from_tgm(a.tgm,lookup_factory=factory)
    axes,_=_query_axes(docs[0],R1_BOUNDARY_POLICY)
    kept=[(ct.c_double*len(axis.values))(*axis.values) for axis in axes]
    table=(ct.c_float*(52*len(docs[0]['table'])))(*(v for row in docs[0]['table'] for v in row))
    lookup=Lookup((Axis*3)(*(Axis(len(axis.values),values,axis.low_scale,axis.low_min,axis.high_scale,axis.high_max)
        for axis,values in zip(axes,kept))),len(docs[0]['table']),table)
    assert dll.rf2_rt_lookup_validate(ct.byref(lookup))==0
    rng=random.Random(9_770);result=Prepared()
    for case in range(129):
        prior=state.ring;gas=state.gas;header=bytearray(state.header)
        if case:
            # Declared varied arithmetic inputs, not asserted physical equilibria.
            prior=replace(prior,orientation=tuple(rng.uniform(-1,1) for _ in range(9)),
                momentum=tuple(rng.uniform(-30,30) for _ in range(3)),
                angular_velocity=tuple(rng.uniform(-170,170) for _ in range(3)),rotation_counter=rng.randrange(2**32))
            gas=replace(gas,absolute_pressure_pa=rng.uniform(90000,500000))
            header=bytearray(rng.randbytes(0x1408))
            struct.pack_into('<d',header,0x3f0,1./8.)
            struct.pack_into('<3d',header,0xf70,*(rng.uniform(0,.01) for _ in range(3)))
            for i in range(8):
                struct.pack_into('<d',header,0x418+i*0x60,rng.uniform(0,.001))
                struct.pack_into('<3d',header,0x438+i*0x60,*(rng.uniform(0,.001) for _ in range(3)))
                struct.pack_into('<d',header,0x450+i*0x60,rng.uniform(270,430))
        expected,mean,r2,row,h=reference(scene,prior,gas,header)
        cr=_pack(Ring,prior);cg=Gas(gas.volume_m3,gas.amount_mol,gas.temperature_k,gas.absolute_pressure_pa)
        raw=(ct.c_uint8*len(header)).from_buffer_copy(header)
        assert dll.rf2_rt_step_prepare(ct.byref(lookup),scene.base_ring_mass,ct.byref(cr),ct.byref(cg),raw,len(raw),ct.byref(result))==0
        assert bytes(result.header)==h
        for key,value in _unpack(result.ring).items():
            other=getattr(expected.state,key)
            exact(value,other) if isinstance(value,tuple) else exact([value],[other])
        exact([result.mass,result.carcass_temperature,result.rotation_squared],[expected.mass,mean,r2])
        exact(result.cached_inertia,expected.cached_inertia);exact(result.runtime52,row)
        exact(result.force,expected.force);exact(result.torque,expected.torque)
    # A bad remaining mass must not damage the last successful output.
    before=bytes(result)
    assert dll.rf2_rt_step_prepare(ct.byref(lookup),-1.,ct.byref(cr),ct.byref(cg),raw,len(raw),ct.byref(result))==-2
    assert bytes(result)==before
    report=dict(cases=129,sourceInitialCases=1,declaredRandomizedCases=128,
        allHeaderBytesExact=True,allRingAndResultScalarsExact=True,failedOutputPreserved=True,
        sourceSha256=scene.force.model.sha256,sources=hashes,command=command,
        compilerSha256=sha(compiler),binarySha256=sha(target),fmaInDisassembly=False,
        scope='Isolated step prefix against Python with actual R1 lookup; no complete runtime or native trajectory equivalence claim')
    (a.out/'verification.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report))


if __name__=='__main__':main()
