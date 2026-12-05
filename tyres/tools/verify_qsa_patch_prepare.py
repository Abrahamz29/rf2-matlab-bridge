"""Compile and verify C Patch preparation against source and retained actual110 data."""
from __future__ import annotations

import argparse
import ctypes as ct
import hashlib
import json
import math
import os
from pathlib import Path
import random
import struct
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from tyres.reconstruction.qsa_patch_test_area import patch_profile_area, patch_node_load_density_with_fallback
from tyres.reconstruction.qsa_patch_cross_fill import fill_patch_contact_records
from tyres.reconstruction.tgm_input import load_tgm


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def flatten(value):
    if isinstance(value,(list,tuple)):
        for item in value:
            yield from flatten(item)
    else:
        yield value


def packed(value):
    values=tuple(flatten(value))
    return struct.pack('<'+str(len(values))+'d',*values)


def array(value):
    values=tuple(flatten(value))
    return (ct.c_double*len(values))(*values)


def python_prepare(profile,raw,sections):
    nodes=len(profile)
    areas=patch_profile_area(profile,sections)
    processed=[[[list(s) for s in row] for row in test] for test in raw]
    for node in range(nodes):
        density=patch_node_load_density_with_fallback(
            [[raw[t][node][c][0] for c in range(13)] for t in range(10)],
            [[raw[t][node][c][2] for c in range(13)] for t in range(10)],areas[node])
        for t in range(10):
            for c in range(13):
                processed[t][node][c][3]=density[t][c]
    return areas,fill_patch_contact_records(processed)


def check(lib,profile,raw,sections,expected=None):
    nodes=len(profile)
    areas_py,processed_py=python_prepare(profile,raw,sections)
    raw_array=array(raw)
    areas=(ct.c_double*nodes)()
    processed=(ct.c_double*(10*nodes*13*4))()
    assert lib.rf2_patch_prepare_records(nodes,sections,array(profile),raw_array,areas,processed)==0
    assert bytes(areas)==packed(areas_py),'areas'
    assert bytes(processed)==packed(processed_py),'processed'
    if expected is not None:
        assert bytes(processed)==expected,'retained processed fixture'
    inplace=array(raw)
    assert lib.rf2_patch_prepare_records(nodes,sections,array(profile),inplace,areas,inplace)==0
    assert bytes(inplace)==bytes(processed),'in-place'
    materials=(ct.c_double*(nodes*10*13*2))()
    assert lib.rf2_patch_materials(nodes,processed,materials)==0
    material_py=[[[[processed_py[t][n][c][0],processed_py[t][n][c][3]]
                   for c in range(13)] for t in range(10)] for n in range(nodes)]
    assert bytes(materials)==packed(material_py),'material order'


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compiler',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    if args.out.exists():
        parser.error('Fresh output directory required')
    args.out.mkdir(parents=True)
    compiler=args.compiler.resolve()
    source=ROOT/'tyres/tools/native/rf2_qsa_patch_prepare.c'
    header=source.with_suffix('.h')
    dll=args.out.resolve()/'rf2_qsa_patch_prepare.dll'
    command=[str(compiler),'-O2','-fno-fast-math','-ffp-contract=off','-fno-tree-vectorize',
             '-msse2','-mno-avx','-shared',str(source),'-o',str(dll)]
    env=os.environ.copy()
    env['PATH']=str(compiler.parent)+os.pathsep+env.get('PATH','')
    subprocess.run(command,env=env,check=True,capture_output=True)
    lib=ct.CDLL(str(dll))
    pointer=ct.POINTER(ct.c_double)
    lib.rf2_patch_prepare_records.argtypes=[ct.c_int,ct.c_int,*([pointer]*4)]
    lib.rf2_patch_materials.argtypes=[ct.c_int,pointer,pointer]
    lib.rf2_patch_raw_samples.argtypes=[ct.c_int,*([pointer]*6)]
    for name in ('rf2_patch_prepare_records','rf2_patch_materials','rf2_patch_raw_samples'):
        getattr(lib,name).restype=ct.c_int
    rng=random.Random(58239)
    for index in range(32):
        nodes=(3,4,5,49)[index%4]
        profile=[(n*.003,-.2-rng.random()*.1) for n in range(nodes)]
        if index==0:
            profile=[(0.,0.)]*nodes
        raw=[[[[float(t) if index%2 else 0.,rng.uniform(-.01,.04),
                rng.choice((0.,-0.,rng.uniform(-10,30))),0.]
               for c in range(13)] for n in range(nodes)] for t in range(10)]
        check(lib,profile,raw,122)
    # Projection arithmetic with non-axis-aligned normals, signed coordinates,
    # and independent prepared coordinates (not inferred from solved positions).
    nodes=5
    coords=[rng.uniform(-.02,.08) for _ in range(10*nodes*13)]
    xyz=[rng.uniform(-.3,.3) for _ in range(len(coords)*3)]
    loads=[rng.uniform(-3.,20.) for _ in coords]
    heights=[rng.uniform(-.3,.3) for _ in range(10)]
    normals=[rng.uniform(-1.,1.) for _ in range(30)]
    expected=[]
    for i,coordinate in enumerate(coords):
        test=i//(nodes*13)
        x,y,z=xyz[i*3:i*3+3]
        nx,ny,nz=normals[test*3:test*3+3]
        expected.extend((coordinate,heights[test]-((y*ny+nx*x)+z*nz),loads[i],0.))
    raw=(ct.c_double*len(expected))()
    assert lib.rf2_patch_raw_samples(nodes,array(coords),array(xyz),array(loads),
                                      array(heights),array(normals),raw)==0
    assert bytes(raw)==packed(expected)
    # Invalid inputs and arithmetic overflow must never produce a success.
    area=(ct.c_double*nodes)()
    assert lib.rf2_patch_prepare_records(2,122,array([0.]*4),raw,area,raw)==-401
    assert lib.rf2_patch_prepare_records(nodes,0,array([0.]*(nodes*2)),raw,area,raw)==-401
    bad=array([0.]*(nodes*2));bad[0]=math.nan
    assert lib.rf2_patch_prepare_records(nodes,122,bad,raw,area,raw)==-401
    huge=[1e308,-1e308]*nodes
    assert lib.rf2_patch_prepare_records(nodes,122,array(huge),raw,area,raw)==-402
    fixtures=[]
    model=load_tgm(ROOT/'tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm').require_valid()
    sections=int(next(a.raw_value for section in model.sections if section.name=='QuasiStaticAnalysis'
                      for a in section.assignments if a.key=='NumSections'))
    output=ROOT/'tyres/output/reconstruction'
    for case in range(11):
        folder=output/(f'sport225-case{case}-source-patch-rd-warm-v7-20261205' if case<2 else
                       f'sport225-case{case}-source-patch-rd-warm-actual-v8-20261205')
        report=json.loads((folder/'report.json').read_text())
        raw_path=folder/'raw-source-records.f64le'
        processed_path=folder/'processed-10x49x13x4.f64le'
        assert report['complete'] and report['tgm_sha256']==model.sha256
        assert sha(raw_path)==report['raw_record_sha256']
        assert sha(processed_path)==report['processed_record_sha256']
        values=struct.unpack('<25480d',raw_path.read_bytes())
        raw=[[[values[((t*49+n)*13+c)*4:((t*49+n)*13+c)*4+4]
               for c in range(13)] for n in range(49)] for t in range(10)]
        check(lib,report['load_density_reference_profile_xy_m'],raw,sections,processed_path.read_bytes())
        fixtures.append(dict(case=case,processed_words=25480,all_exact=True,
                             raw_sha256=sha(raw_path),processed_sha256=sha(processed_path)))
    report=dict(schema=1,all_exact=True,synthetic_cases=32,projection_exact=True,
        invalid_inputs_checked=True,fixtures=fixtures,source_sha256=sha(source),
        header_sha256=sha(header),dll_sha256=sha(dll),compiler=str(compiler),command=command,
        scope='C-to-Python and retained source actual110 processed-record parity; does not execute contact solver or claim a new native comparison.')
    (args.out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    main()
