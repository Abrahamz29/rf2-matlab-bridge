from assay import *
from tyres.reconstruction.qsa_preparation import _field
import hashlib
import argparse
from types import SimpleNamespace

def run(ref,ordinal,steps,mode,sub):
    pipeline,opts=obtain(ordinal,ref);production=PatchWorkspaceLibrary(CORE)
    instrumented=mode not in ('current','regular-local')
    if mode=='current':
        library=production
    else:
        # Isolated DLL with separately recorded source and binary identity.
        path=HERE/('spatial.dll' if instrumented else 'regular-local.dll')
        dll=ct.CDLL(str(path))
        for name in ('create','reset','set_worker_count','advance','get_view','destroy'):
            k='rf2_patch_'+name;base=getattr(production.dll,k);fn=getattr(dll,k)
            fn.argtypes=base.argtypes;fn.restype=base.restype
        library=SimpleNamespace(path=path,dll=dll)
    if instrumented:
        ip=ct.POINTER(ct.c_int);dp=ct.POINTER(ct.c_double);up=ct.POINTER(ct.c_uint64)
        dll.lab_begin.argtypes=[ct.c_int]*3+[ip,dp,ip,dp,dp,ct.c_int];dll.lab_begin.restype=None
        dll.lab_close.argtypes=[up,dp];dll.lab_close.restype=None
        dll.lab_compact_stats.argtypes=[up];dll.lab_compact_stats.restype=None
    with ResidentPatch(library,**opts) as a:
        S,N,L=a.config.S,a.config.N,a.config.L;a.set_worker_count(6)
        ix,ww,chosen=weights(S,sub);ix=np.asarray(ix,np.int32);chosen=np.asarray(chosen,np.int32)
        angles=np.arange(S)*2*np.pi/S;c=np.cos(angles);s=np.sin(angles)
        if instrumented:dll.lab_begin(S,3*N*L,len(chosen),ix.ctypes.data_as(ip),ww.ctypes.data_as(dp),
                      chosen.ctypes.data_as(ip),c.ctypes.data_as(dp),s.ctypes.data_as(dp),dict(control=0,unsafe=1,guarded=2,kinematic=3,compact=4)[mode])
        trajectory=[];t=perf_counter();failed=None;end=None
        try:
            while a.steps<steps:
                try:r=a.advance(min(100,steps-a.steps))
                except ValueError as ex:failed=str(ex);break
                if r.completion:
                    trajectory.append(dict(at=r.steps,ramp=a.view.control[0],mean=r.completion.mean_force_norm,
                        force=r.completion.combined_error,limit=r.completion.threshold,complete=r.completion.complete))
                    if r.completion.complete:break
            elapsed=perf_counter()-t
            if not failed:
                xyz=np.ctypeslib.as_array(a.view.positions,shape=(a.view.count*3,)).reshape(-1,3)
                ring=asdict(observe_ring(xyz,pipeline.state.masses,tuple(_field(n,'RingAndRim')[0] for n in pipeline.model.nodes),
                    pipeline.prepared.assembly_inputs['inner_geometry'],pipeline.prepared.assembly_inputs['outer_geometry'],section_count=S,layer_count=L))
                h=a.view.history
                end=dict(ring=ring,positionsSha256=hashlib.sha256(xyz.tobytes()).hexdigest(),
                         ramp=float(a.view.control[0]),damping=float(a.view.control[1]),
                         adaptiveHistory=dict(counter=int(h[0]),previous_mean=h[1],previous_previous_mean=h[2],
                                              reference_mean=h[3],stagnant_samples=int(h[4])),
                         velocitiesSha256=hashlib.sha256(ct.string_at(a.view.velocities,24*a.view.count)).hexdigest())
        finally:
            counters=(ct.c_uint64*5)();err=(ct.c_double*2)();sparse=(ct.c_uint64*2)()
            if instrumented:dll.lab_compact_stats(sparse);dll.lab_close(counters,err)
        return dict(case=ordinal,source=ref['sourceTgm'],shape=[S,L,N],mode=mode,subsample=sub,sampledSectors=len(chosen),
                    enteredSteps=a.steps,wallSeconds=elapsed,failure=failed,end=end,trajectory=trajectory,
                    compactCalls=int(sparse[0]),compactProcessedHexes=int(sparse[1]),meshHexes=int(a.view.cell_count),
                    regular=int(counters[0]),projected=int(counters[1]),rejectedBlocks=int(counters[2]),
                    acceptedWithExceededFullOracle=int(counters[3]),worstSentinelRatio=err[0],worstGlobalRatio=err[1])

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--mode',choices=('current','unsafe','guarded','control','kinematic','compact'),required=True)
    parser.add_argument('--steps',type=int,required=True);parser.add_argument('--cases',nargs='+',type=int,default=[3,4])
    parser.add_argument('--source',choices=('grid','r1'),default='grid');parser.add_argument('--sub',type=int,default=4)
    args=parser.parse_args()
    ref=load(REF if args.source=='grid' else ALT)
    for ordinal in args.cases:
        row=run(ref,ordinal,args.steps,args.mode,args.sub)
        save(HERE/f'{args.source}-{args.mode}-s{args.sub}-{ordinal}-{args.steps}.json',row)
        print(ordinal,row['enteredSteps'],row['regular'],row['projected'],row['trajectory'][-1:] or row['failure'],round(row['wallSeconds'],2),flush=True)
