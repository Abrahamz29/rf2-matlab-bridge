from trajectory import *
from statistics import median
def main():
    ref=load(REF)
    if '--matched' in sys.argv:
        result=[]
        for i,kinds in [(3,('regular-local','compact','compact','regular-local')),(4,('compact','regular-local','regular-local','compact'))]:
            archived=run(ref,i,800,'current',4)
            times={'regular-local':[],'compact':[]};signatures={}
            for mode in kinds:
                w=run(ref,i,800,mode,4);times[mode].append(w['wallSeconds'])
                if mode in signatures:assert signatures[mode]==w['end']
                if mode=='regular-local':assert archived['end']==w['end'] and archived['trajectory']==w['trajectory']
                signatures[mode]=w['end']
            result.append(dict(case=i,steps=800,order=kinds,seconds=times,medianSeconds={m:median(t) for m,t in times.items()},
                               localAndArchivedRegularStateAndControllerIdentical=True,concurrentHostLoad=True))
            print('matched',i,times,flush=True)
        save(HERE/'matched.json',result)
    if '--timing' in sys.argv:
        rows=[]
        for i,kinds in [(3,('current','compact','compact','current')),(4,('compact','current','current','compact'))]:
            times={'current':[],'compact':[]};signatures={}
            for mode in kinds:
                w=run(ref,i,800,mode,4);times[mode].append(w['wallSeconds'])
                if mode in signatures:assert signatures[mode]==w['end']
                signatures[mode]=w['end']
            rows.append(dict(case=i,steps=800,order=kinds,seconds=times,medianSeconds={m:median(t) for m,t in times.items()},
                             source=ref['sourceTgm'],regularAndCandidateCoMeasuredWithAnotherCPUJob=True))
            print('timing',i,times,flush=True)
        save(HERE/'interleaved.json',rows)
    if '--chain' in sys.argv:
        saved=[]
        for i in (3,4):
            if i==4:
                t=ref['trace'][4];s=saved[-1]['end'];t['structuralSteps']=ref['trace'][3]['structuralSteps']+saved[-1]['enteredSteps']
                t.update({k:s[k] for k in ('ramp','damping','adaptiveHistory')})
            z=run(ref,i,17000,'compact',4);saved.append(z)
            assert z['failure'] is None and z['trajectory'][-1]['complete']
            save(HERE/f'chained-{i}.json',z)
            print('chained',i,z['enteredSteps'],z['trajectory'][-1],flush=True)
    if '--r1' in sys.argv:
        alt=load(ALT);row=run(alt,3,400,'current',4);save(HERE/'r1-current-400.json',row)
        print('r1 reference',row['trajectory'][-1],flush=True)
if __name__=='__main__':main()
