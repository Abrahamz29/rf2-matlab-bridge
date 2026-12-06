"""Durable bounded fresh-source continuation, retaining each completed segment.

One Python process; no background worker pool. A failed/interrupted segment
leaves the preceding committed checkpoint available for an explicit restart.
"""
import argparse
import json
import os
from pathlib import Path
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tyres.tools.tyre_build_backend import run
from tyres.tools.tyre_build_cli import write_report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tgm', type=Path, required=True)
    parser.add_argument('--resume', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--segment-steps', type=int, default=5000)
    parser.add_argument('--segment-seconds', type=float, default=120.)
    parser.add_argument('--total-seconds', type=float, default=3600.)
    parser.add_argument('--patch-start-steps', type=int, default=100,
                        help='First Patch Test0 steps after genuine five-case completion; 0 disables')
    parser.add_argument('--axisymmetric-engine', choices=('python', 'native'), default='python')
    parser.add_argument('--axisymmetric-library', type=Path)
    parser.add_argument('--full-structural-engine', choices=('step', 'block'), default='step')
    args = parser.parse_args()
    if not 1 <= args.total_seconds <= 86400:
        raise ValueError('total-seconds must be in 1..86400')
    if not 0 <= args.patch_start_steps <= 60000:
        raise ValueError('patch-start-steps must be in 0..60000')
    args.out.mkdir(parents=True, exist_ok=False)
    checkpoint = args.resume.resolve()
    started = monotonic()
    rows = []
    print(json.dumps(dict(event='continuation_started', processId=os.getpid(),
                          outputDirectory=str(args.out.resolve()))), flush=True)
    while monotonic() - started < args.total_seconds:
        segment = args.out / f'segment-{len(rows):04d}'
        segment.mkdir()
        remaining = args.total_seconds - (monotonic() - started)
        if remaining < 1:
            break
        request = dict(tgm=str(args.tgm.resolve()), kind='qsa_structure',
            resumeCheckpoint=str(checkpoint), maxSteps=args.segment_steps,
            maxSeconds=min(args.segment_seconds, remaining), axisymmetricEngine=args.axisymmetric_engine,
            fullStructuralEngine=args.full_structural_engine)
        if args.axisymmetric_library is not None:
            request['axisymmetricLibrary'] = str(args.axisymmetric_library.resolve())
        (segment / 'request.json').write_text(json.dumps(request, indent=2) + '\n')
        report = run(request, checkpoint_dir=segment / 'state.checkpoint')
        report_path = segment / 'result.json'
        write_report(report_path, report)
        checkpoint = Path(report['checkpointDirectory'])
        row = dict(segment=len(rows), status=report['status'],
            structuralSteps=report['structuralSteps'], invocationSteps=report['invocationSteps'],
            currentTestIndex=report['currentTestIndex'], currentTestSteps=report['currentTestSteps'],
            completedTestCount=len(report['completedTests']), elapsedSeconds=report['elapsedSeconds'],
            resultFile=str(report_path.resolve()), checkpointDirectory=str(checkpoint))
        rows.append(row)
        progress = dict(runtimeReady=False, origin='fresh_tgm_source', processId=os.getpid(), segments=rows,
            latestCheckpoint=str(checkpoint), structureComplete=report['status']=='structure_complete',
            elapsedSeconds=monotonic() - started)
        temporary = args.out / 'progress.json.tmp'
        temporary.write_text(json.dumps(progress, indent=2) + '\n')
        temporary.replace(args.out / 'progress.json')
        print(json.dumps(row), flush=True)
        if progress['structureComplete'] and args.patch_start_steps:
            from tyres.tools.tyre_build_patch_start import run_start
            patch = run_start(structural_result=report_path, tgm=args.tgm,
                out=args.out / 'first-patch', max_steps=args.patch_start_steps,
                max_seconds=args.segment_seconds)
            progress['firstPatchResult'] = str((args.out / 'first-patch/result.json').resolve())
            progress['firstPatchComplete'] = patch['complete']
            temporary.write_text(json.dumps(progress, indent=2) + '\n')
            temporary.replace(args.out / 'progress.json')
            print(json.dumps(dict(event='first_patch_started', patchSteps=patch['patchSteps'],
                                  complete=patch['complete'], runtimeReady=False)), flush=True)
        if progress['structureComplete'] or not report['invocationSteps']:
            break


if __name__ == '__main__':
    main()
