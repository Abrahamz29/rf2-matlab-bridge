"""Small deterministic full-state QSA profile; never loads a solver checkpoint."""
import cProfile,hashlib,json,pstats,time
from dataclasses import replace
from pathlib import Path
from tyres.tools.test_qsa_step import StepTests
from tyres.reconstruction.qsa_step import GasSettings,nonaxisymmetric_step
from tyres.reconstruction.native_bulk import NativeHexForce

def benchmark(repetitions=20):
    root=Path(__file__).resolve().parents[2]
    dll=root/'tyres/output/reconstruction/native/rf2_bulk.dll'
    state,inputs=StepTests().fixture()
    native=NativeHexForce(dll)
    kw=dict(gas=GasSettings(True,12.,0.,0.,0.),step_factor=.13,time_scale=1e-6,auto_damping=True,capture_stages=False)
    results=[]
    for counter in (0,31):
        s=replace(state,step_counter=counter)
        reference=nonaxisymmetric_step(s,assembly_inputs=inputs,**kw)
        accelerated=nonaxisymmetric_step(s,assembly_inputs={**inputs,'bulk_force_kernel':native},**kw)
        if reference!=accelerated:raise AssertionError('Existing native bulk parity failed')
        for label,extra in [('python',{}),('compiled',{'bulk_force_kernel':native})]:
            profile=cProfile.Profile();start=time.perf_counter();profile.enable()
            for _ in range(repetitions):nonaxisymmetric_step(s,assembly_inputs={**inputs,**extra},**kw)
            profile.disable();elapsed=time.perf_counter()-start
            stats=pstats.Stats(profile)
            rows=sorted(stats.stats.items(),key=lambda kv:kv[1][3],reverse=True)[:18]
            results.append(dict(counter=counter,backend=label,repetitions=repetitions,elapsed_seconds=elapsed,
                rows=[dict(function=f'{Path(k[0]).name}:{k[1]}:{k[2]}',primitive_calls=v[0],calls=v[1],self_seconds=v[2],cumulative_seconds=v[3]) for k,v in rows]))
    return dict(scope='Repeated identical small fixture; profiler overhead included; not full R1 timing',
                nodes=len(state.positions),dll_sha256=hashlib.sha256(dll.read_bytes()).hexdigest(),parity='exact complete step result',results=results)

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    result=benchmark()
    with a.out.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2)
    print(json.dumps(result,indent=2))
