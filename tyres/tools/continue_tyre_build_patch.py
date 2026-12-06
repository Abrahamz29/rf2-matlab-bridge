"""Durable serial 11x10 source-only Patch sweep; no inferred completions."""
import argparse
import json
import os
from pathlib import Path
import sys
from time import monotonic

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from tyres.tools.tyre_build_patch_warm import run_successor


def ancestry(path):
    result=[];seen=set()
    while path is not None:
        path=Path(path).resolve()
        if path in seen or len(result)>=110:
            raise ValueError('Cyclic or overlong completed Patch ancestry')
        seen.add(path);report=json.loads(path.read_text())
        if report.get('complete') is not True or report.get('sourceOnly') is not True:
            raise ValueError('Completed source-only previous report required')
        result.append(dict(case=report['case'],test=report['test'],report=str(path),patchSteps=report['patchSteps']))
        path=report['provenance'].get('previousReport')
    result.reverse()
    if [(r['case'],r['test']) for r in result] != [(i//10,i%10) for i in range(len(result))]:
        raise ValueError('Completed ancestry is not the native serial Patch schedule')
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--structural-result',type=Path,required=True)
    p.add_argument('--tgm',type=Path,required=True)
    p.add_argument('--previous-report',type=Path,required=True)
    p.add_argument('--resume-report',type=Path)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--engine',choices=('block','resident'),default='block')
    p.add_argument('--library',type=Path)
    p.add_argument('--segment-steps',type=int,default=10000)
    p.add_argument('--segment-seconds',type=float,default=120.)
    p.add_argument('--total-seconds',type=float,default=3600.)
    a=p.parse_args()
    if not 1<=a.total_seconds<=86400 or not 1<=a.segment_steps<=60000 or not 1<=a.segment_seconds<=7200:
        raise ValueError('Bounded sweep limits required')
    library=None
    if a.engine=='resident':
        if a.library is None:raise ValueError('Explicit verified workspace library required')
        from tyres.reconstruction.qsa_patch_resident import PatchWorkspaceLibrary
        from tyres.tools.tyre_build_patch_resident_runner import run_successor_resident
        library=PatchWorkspaceLibrary(a.library)
    elif a.library is not None:raise ValueError('Workspace library only applies to resident engine')
    completed=ancestry(a.previous_report)
    previous=a.previous_report.resolve();resume=None
    if a.resume_report is not None:
        partial=json.loads(a.resume_report.read_text())
        if partial.get('complete') is not False or Path(partial['provenance']['previousReport']).resolve()!=previous:
            raise ValueError('Partial resume must belong to the next test after previous-report')
        resume=Path(partial['stateCheckpoint'])
    a.out.mkdir(parents=True,exist_ok=False)
    started=monotonic();segments=[]
    print(json.dumps(dict(event='patch_sweep_started',processId=os.getpid(),engine=a.engine,
        completedTestCount=len(completed),outputDirectory=str(a.out.resolve()))),flush=True)
    while len(completed)<110 and monotonic()-started<a.total_seconds:
        remaining=a.total_seconds-(monotonic()-started)
        if remaining<1:break
        folder=a.out/f'segment-{len(segments):04d}'
        kwargs=dict(structural_result=a.structural_result,tgm=a.tgm,previous_report=previous,
            out=folder,resume=resume,max_steps=a.segment_steps,max_seconds=min(a.segment_seconds,remaining))
        report=(run_successor_resident(**kwargs,library=library) if library is not None else run_successor(**kwargs))
        report_path=(folder/'result.json').resolve()
        row={k:report[k] for k in ('case','test','patchSteps','invocationSteps','complete','elapsedSeconds')}
        row.update(report=str(report_path),checkpoint=report['stateCheckpoint'])
        segments.append(row)
        if report['complete']:
            expected=(len(completed)//10,len(completed)%10)
            if (report['case'],report['test'])!=expected:raise ValueError('Completed test order differs')
            completed.append(dict(case=report['case'],test=report['test'],patchSteps=report['patchSteps'],report=str(report_path)))
            previous=report_path;resume=None
        else:resume=Path(report['stateCheckpoint'])
        progress=dict(runtimeReady=False,sourceOnly=True,nativeSolvedInputUsed=False,engine=a.engine,
            processId=os.getpid(),patchSweepComplete=len(completed)==110,completedTests=completed,
            segments=segments,previousCompletedReport=str(previous),
            resumeReport=None if resume is None else str(report_path),elapsedSeconds=monotonic()-started)
        if not report['complete'] and report['patchSteps']>=60000:
            progress['stopReason']='unconverged_test_reached_60000_step_backend_limit'
        temporary=a.out/'progress.json.tmp';temporary.write_text(json.dumps(progress,indent=2)+'\n')
        temporary.replace(a.out/'progress.json')
        print(json.dumps(row),flush=True)
        if 'stopReason' in progress:break


if __name__=='__main__':main()
