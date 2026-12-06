"""Kernel-boundary timings on real source caller inputs; not whole-solver speed."""
from __future__ import annotations
import argparse
import ctypes as ct
import json
from pathlib import Path
import statistics
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'tyres/tools')]
from runtime_c_heat_wear import CHeatWear,PreResult,PostResult
from tyres.reconstruction.runtime_thermal_contact import pre_bristle_thermal,post_bristle_thermal
from tyre_test_runtime import run

class CapturingHeat(CHeatWear):
    def __init__(self,dll): super().__init__(dll);self.prepared={};self.python_inputs={}
    def _checked(self,name,*args):
        super()._checked(name,*args)
        if name in ('pre_bristle_thermal','post_bristle_thermal'):
            source=args[0]._obj
            if name=='pre_bristle_thermal' or source.sliding_power*source.energy_multiplier>0.:
                self.prepared[name]=source
    def pre_bristle_thermal(self,*args,**kwargs):
        result=super().pre_bristle_thermal(*args,**kwargs)
        self.python_inputs['pre_bristle_thermal']=(args,kwargs)
        return result
    def post_bristle_thermal(self,*args,**kwargs):
        result=super().post_bristle_thermal(*args,**kwargs)
        if result.used_removal>0.: self.python_inputs['post_bristle_thermal']=(args,kwargs)
        return result

def benchmark(dll,out,iterations):
    adapter=CapturingHeat(dll)
    with adapter.installed():
        run(dict(model=str(ROOT/'tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm'),programme=dict(steps=16)))
    plain=CHeatWear(dll)
    report={}
    for name,result_type,reference in (('pre_bristle_thermal',PreResult,pre_bristle_thermal),
                                       ('post_bristle_thermal',PostResult,post_bristle_thermal)):
        args,kwargs=adapter.python_inputs[name]
        # Freeze matching Python and C inputs explicitly before timing.
        getattr(adapter,name)(*args,**kwargs)
        source=adapter.prepared[name];result=result_type()
        function=getattr(adapter.lib,'rf2_rt_'+name)
        source_pointer,result_pointer=ct.byref(source),ct.byref(result)
        calls=dict(python=lambda:reference(*args,**kwargs),
            prepared_c=lambda:function(source_pointer,result_pointer),
            python_adapter=lambda:getattr(plain,name)(*args,**kwargs))
        measurements={}
        for label,call in calls.items():
            for _ in range(100): call()
            samples=[]
            for _ in range(5):
                start=time.perf_counter()
                for _ in range(iterations): call()
                samples.append((time.perf_counter()-start)/iterations)
            measurements[label+'_seconds_per_call']=statistics.median(samples)
        measurements['python_over_prepared_c']=measurements['python_seconds_per_call']/measurements['prepared_c_seconds_per_call']
        measurements['python_over_adapter']=measurements['python_seconds_per_call']/measurements['python_adapter_seconds_per_call']
        report[name]=measurements
    result=dict(iterations=iterations,repeats=5,median=True,measurements=report,dll_sha256=adapter.sha256,
        scope='Repeated real cold16 prepared inputs. C timing includes ctypes boundary, excludes packing and result reconstruction. Adapter timing includes these. Not end-to-end solver speed; other concurrent tasks may affect timings.')
    out.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--dll',required=True,type=Path)
    p.add_argument('--out',required=True,type=Path);p.add_argument('--iterations',type=int,default=20000)
    args=p.parse_args();benchmark(args.dll.resolve(),args.out.resolve(),args.iterations)
