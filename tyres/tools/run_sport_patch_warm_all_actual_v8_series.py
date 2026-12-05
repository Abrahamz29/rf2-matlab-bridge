"""Continue genuine native-order warm Patch integration from Case2 to Case10.

Case2/Test0 may be solved here or supplied as a separately converged, fully
validated V7 crosscheck. Every following test has its own real integration,
report, checkpoint and warm-position handoff. No equivalence jump is used.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))

from tyres.reconstruction.qsa_geometry import geometry_from_tgm
from tyres.reconstruction.tgm_input import load_tgm
from tyres.tools.build_sport225_source_lookup_precursor import rim_volume_from_tgm
from tyres.tools.build_sport225_source_patch_volume import source_sample
from tyres.tools.prepare_sport_patch_next_warm_v7 import prepare as prepare_next
from tyres.tools.solve_patch_contact_bounded import sha
from tyres.tools.solve_patch_contact_warm_v7_bounded import solve as v7_solve, v7_provenance

BACKEND='fast_block_v7_warm'


def _write(path:Path,value:dict)->None:
    raw=json.dumps(value,indent=2,allow_nan=False)+'\n'
    temp=path.with_suffix(path.suffix+'.tmp')
    temp.write_text(raw)
    temp.replace(path)


def _root(path:Path|str)->Path:
    value=Path(path)
    result=(ROOT/value).resolve() if not value.is_absolute() else value.resolve()
    if not result.is_relative_to(ROOT):
        raise ValueError(f'Warm series path outside workspace: {value}')
    return result


def _completion(report_path:Path,entry:Path,*,case:int,test:int,
                tgm:Path,grid:Path,model,inner_x,rim)->tuple[dict,dict]:
    report_path,entry=_root(report_path),_root(entry)
    report=json.loads(report_path.read_text())
    if ((report.get('case'),report.get('test'),report.get('backend'),
         report.get('complete'),report.get('stopped')) !=
            (case,test,BACKEND,True,'converged_block') or
            report.get('source_only') is not False or
            report['provenance'].get('entry_manifest_sha256') !=
                sha(entry/'manifest.json')):
        raise ValueError('Genuine completed V7 warm test required')
    expected=v7_provenance(tgm=tgm,grid=grid,entry=entry,case=case,test=test,
                           plane_offset_m=report['plane_offset_m'])
    if expected != report['provenance']:
        raise ValueError('Warm test source/entry provenance differs')
    sample=source_sample(report_path,case=case,test=test,model=model,
                         inner_x=inner_x,rim_volume=rim)
    if sample['steps']!=report['steps']:
        raise ValueError('Warm test source completion differs')
    return report,sample


def _row(report_path:Path,entry:Path,sample:dict,*,case:int,test:int)->dict:
    checkpoint=report_path.with_suffix('.checkpoint')
    return dict(case=case,test=test,report=str(report_path.resolve()),
        report_sha256=sample['report_sha256'],
        checkpoint=str(checkpoint.resolve()),
        checkpoint_manifest_sha256=sample['checkpoint_manifest_sha256'],
        entry=str(entry.resolve()),entry_manifest_sha256=sha(entry/'manifest.json'),
        controls=str((entry/'controls.json').resolve()),
        history=str((entry/'history.json').resolve()),
        positions=str((entry/'positions.f64le').resolve()),
        selected_positions_sha256=sha(entry/'positions.f64le'),
        steps=sample['steps'],residual_n=sample['residual_n'])


def run(*,tgm:Path,grid:Path,initial_entry:Path,out_dir:Path,
        seeded_test0_report:Path|None=None,end_case:int=10,
        segment_steps:int=2000,max_test_steps:int=60000,
        deadline_seconds:float=300.,max_wall_seconds:float=3600.)->dict:
    tgm,grid,initial_entry,out_dir=map(_root,(tgm,grid,initial_entry,out_dir))
    if (type(end_case) is not int or end_case != 10 or
            not 100<=segment_steps<=5000 or segment_steps%100 or
            not 100<=max_test_steps<=60000 or max_test_steps%100 or
            not 30<=deadline_seconds<=600 or
            max_wall_seconds<deadline_seconds):
        raise ValueError('Bounded Case2..10 V8 series limits required')
    meta=json.loads((initial_entry/'manifest.json').read_text())
    if ((meta.get('next_case'),meta.get('next_test'),
         meta.get('entry_derivation'),meta.get('previous_case'),
         meta.get('previous_test'),meta.get('position_branch')) !=
            (2,0,'real_v7_warm_predecessor',1,9,'fresh_test0') or
            meta.get('tgm_sha256')!=sha(tgm) or
            meta.get('grid_sha256')!=sha(grid) or
            meta.get('selected_positions_sha256')!=
                sha(initial_entry/'positions.f64le')):
        raise ValueError('Actual V7 Case1/Test9 to Case2/Test0 entry required')
    model=load_tgm(tgm).require_valid()
    inner_x=tuple(node.inner[0] for node in geometry_from_tgm(model))
    rim=rim_volume_from_tgm(model)
    parent_path=_root(meta['previous_report'])
    parent_report,parent_sample=_completion(parent_path,
        _root(meta['previous_entry']),case=1,test=9,tgm=tgm,grid=grid,
        model=model,inner_x=inner_x,rim=rim)
    if (meta.get('previous_report_sha256')!=parent_sample['report_sha256'] or
            meta.get('previous_checkpoint_manifest_sha256')!=
                parent_sample['checkpoint_manifest_sha256']):
        raise ValueError('Initial Case2 entry parent differs')
    initial_expected=v7_provenance(tgm=tgm,grid=grid,entry=initial_entry,
        case=2,test=0,plane_offset_m=meta['next_plane_offset_m'])
    if initial_expected.get('entry_manifest_sha256')!=sha(initial_entry/'manifest.json'):
        raise ValueError('Case2 initial warm handoff differs')
    seeded=_root(seeded_test0_report) if seeded_test0_report is not None else None
    args=dict(tgm=str(tgm),tgm_sha256=sha(tgm),
        grid=str(grid),grid_sha256=sha(grid),
        initial_entry=str(initial_entry),
        initial_entry_manifest_sha256=sha(initial_entry/'manifest.json'),
        initial_positions_sha256=sha(initial_entry/'positions.f64le'),
        initial_parent_report=str(parent_path),
        initial_parent_report_sha256=parent_sample['report_sha256'],
        initial_parent_checkpoint_manifest_sha256=
            parent_sample['checkpoint_manifest_sha256'],
        seeded_test0_report=str(seeded) if seeded else None,
        seeded_test0_report_sha256=sha(seeded) if seeded else None,
        seeded_test0_checkpoint_manifest_sha256=sha(
            seeded.with_suffix('.checkpoint')/'manifest.json') if seeded else None,
        start_case=2,start_test=0,end_case=end_case,
        segment_steps=segment_steps,
        max_test_steps=max_test_steps,deadline_seconds=deadline_seconds,
        runner_source_sha256=sha(Path(__file__)),
        handoff_source_sha256=sha(ROOT/
            'tyres/tools/prepare_sport_patch_next_warm_v7.py'),
        solver_source_sha256=sha(ROOT/
            'tyres/tools/solve_patch_contact_warm_v7_bounded.py'),
        selector_source_sha256=sha(ROOT/
            'tyres/reconstruction/qsa_patch_warm_start_v1.py'))
    journal_path=out_dir/'journal.json'
    if journal_path.exists():
        journal=json.loads(journal_path.read_text())
        if (journal.get('schema'),journal.get('kind'),journal.get('args')) != (
                1,'sport225_patch_warm_all_actual_v8',args):
            raise ValueError('V8 journal/source/entry identity differs')
        order=[(case,test) for case in range(2,end_case+1)
               for test in range(10)]
        if (len(journal['completed'])>len(order) or
                [(row['case'],row['test']) for row in journal['completed']] !=
                    order[:len(journal['completed'])]):
            raise ValueError('V8 completed test order differs')
        next_expected=(order[len(journal['completed'])]
                       if len(journal['completed'])<len(order) else
                       (end_case+1,0))
        if (journal['next_case'],journal['next_test'])!=next_expected:
            raise ValueError('V8 next test differs from genuine completions')
        for row in journal['completed']:
            if (sha(_root(row['report']))!=row['report_sha256'] or
                    sha(_root(row['checkpoint'])/'manifest.json')!=
                        row['checkpoint_manifest_sha256'] or
                    sha(_root(row['entry'])/'manifest.json')!=
                        row['entry_manifest_sha256'] or
                    sha(_root(row['positions']))!=
                        row['selected_positions_sha256']):
                raise ValueError('V8 genuine completion changed')
        last=journal['completed'][-1] if journal['completed'] else None
        if last is not None and journal.get('previous') != dict(
                report=last['report'],checkpoint=last['checkpoint'],
                entry=last['entry']):
            raise ValueError('V8 predecessor differs from final completion')
        current=journal.get('current')
        if current is not None:
            if (current.get('case'),current.get('test'))!=next_expected:
                raise ValueError('V8 current test differs from next completion')
            latest=current.get('latest')
            if latest is not None and (
                    sha(_root(latest['report']))!=latest['report_sha256'] or
                    sha(_root(latest['checkpoint'])/'manifest.json')!=
                        latest['checkpoint_manifest_sha256']):
                raise ValueError('V8 current segment changed')
    else:
        if out_dir.exists():
            raise FileExistsError('Fresh V8 actual warm series directory required')
        if seeded is not None:
            report,sample=_completion(seeded,initial_entry,case=2,test=0,
                tgm=tgm,grid=grid,model=model,inner_x=inner_x,rim=rim)
            if report['steps']>max_test_steps:
                raise ValueError('Seeded real Case2/Test0 exceeds per-test cap')
            first=_row(seeded,initial_entry,sample,case=2,test=0)
            previous=dict(report=first['report'],checkpoint=first['checkpoint'],
                          entry=first['entry'])
            next_case,next_test,current=2,1,None
            completed=[first]
        else:
            previous=None
            next_case,next_test=2,0
            current=dict(case=2,test=0,entry=str(initial_entry),
                         latest=None,segment=0)
            completed=[]
        out_dir.mkdir(parents=True)
        journal=dict(schema=1,kind='sport225_patch_warm_all_actual_v8',
            args=args,completed=completed,previous=previous,
            next_case=next_case,next_test=next_test,current=current,
            initial_parent=dict(report=str(parent_path),
                checkpoint=str(parent_path.with_suffix('.checkpoint')),
                entry=meta['previous_entry'],
                derivation='real_v7_warm_predecessor'))
        _write(journal_path,journal)
    began=monotonic()
    while journal['next_case']<=end_case:
        if monotonic()-began+deadline_seconds>max_wall_seconds:
            break
        case,test=journal['next_case'],journal['next_test']
        current=journal['current']
        if current is None:
            previous=journal['previous']
            if previous is None:
                raise ValueError('Next V8 test needs genuine completed predecessor')
            entry=out_dir/f'case{case}-test{test}-entry-v8-warm'
            prepare_next(previous_report=_root(previous['report']),
                previous_entry=_root(previous['entry']),legacy_seed_entry=None,
                tgm=tgm,grid=grid,out=entry)
            current=dict(case=case,test=test,entry=str(entry),
                         latest=None,segment=0)
            journal['current']=current
            _write(journal_path,journal)
        if (current['case'],current['test'])!=(case,test):
            raise ValueError('V8 current test identity differs')
        entry=_root(current['entry'])
        while True:
            latest=current['latest']
            if latest is None:
                steps,resume=0,None
            else:
                last=json.loads(_root(latest['report']).read_text())
                if (last.get('case'),last.get('test'),last.get('backend')) != (
                        case,test,BACKEND):
                    raise ValueError('V8 latest report identity differs')
                if last['complete']:
                    break
                steps,resume=last['steps'],_root(latest['checkpoint'])
            if steps>=max_test_steps:
                raise ValueError(f'Case{case}/Test{test} did not converge by cap')
            if monotonic()-began+deadline_seconds>max_wall_seconds:
                return journal
            number=current['segment']+1
            stem=out_dir/f'case{case}-test{test}-v8-warm-seg{number:02d}'
            report_path=stem.with_suffix('.json')
            checkpoint=Path(str(stem)+'.checkpoint')
            if report_path.exists() or checkpoint.exists():
                raise FileExistsError('V8 segment destination already exists')
            result=v7_solve(tgm=tgm,grid=grid,entry=entry,case=case,test=test,
                resume=resume,step_limit=min(max_test_steps,steps+segment_steps),
                deadline_seconds=deadline_seconds,checkpoint=checkpoint)
            _write(report_path,result)
            if result['steps']<=steps:
                raise ValueError('V8 warm segment made no progress')
            current['segment']=number
            current['latest']=dict(report=str(report_path.resolve()),
                report_sha256=sha(report_path),
                checkpoint=str(checkpoint.resolve()),
                checkpoint_manifest_sha256=sha(checkpoint/'manifest.json'))
            _write(journal_path,journal)
            print(json.dumps(dict(case=case,test=test,steps=result['steps'],
                residual_n=result['combined_error_n'],complete=result['complete'])),
                flush=True)
            if result['complete']:
                break
        final=current['latest']
        final_path=_root(final['report'])
        report,sample=_completion(final_path,entry,case=case,test=test,
            tgm=tgm,grid=grid,model=model,inner_x=inner_x,rim=rim)
        row=_row(final_path,entry,sample,case=case,test=test)
        journal['completed'].append(row)
        journal['previous']=dict(report=row['report'],
            checkpoint=row['checkpoint'],entry=row['entry'])
        journal['next_case'],journal['next_test']=(
            (case+1,0) if test==9 else (case,test+1))
        journal['current']=None
        _write(journal_path,journal)
    return journal


def main()->None:
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('tgm','grid','initial-entry','out-dir'):
        p.add_argument('--'+key,type=Path,required=True)
    p.add_argument('--seeded-test0-report',type=Path)
    p.add_argument('--end-case',type=int,default=10)
    p.add_argument('--segment-steps',type=int,default=2000)
    p.add_argument('--max-test-steps',type=int,default=60000)
    p.add_argument('--deadline-seconds',type=float,default=300.)
    p.add_argument('--max-wall-seconds',type=float,default=3600.)
    a=p.parse_args()
    journal=run(tgm=a.tgm,grid=a.grid,initial_entry=a.initial_entry,
        out_dir=a.out_dir,seeded_test0_report=a.seeded_test0_report,
        end_case=a.end_case,segment_steps=a.segment_steps,
        max_test_steps=a.max_test_steps,
        deadline_seconds=a.deadline_seconds,max_wall_seconds=a.max_wall_seconds)
    print(json.dumps(dict(completed=len(journal['completed']),
        next_case=journal['next_case'],next_test=journal['next_test'])))


if __name__=='__main__':
    main()
