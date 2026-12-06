"""Durable bounded fresh-source continuation, retaining each completed segment.

One Python process; no background worker pool. A failed/interrupted segment
leaves the preceding committed checkpoint available for an explicit restart.
"""
import argparse
import json
from pathlib import Path
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tyres.tools.tyre_build_backend import run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tgm', type=Path, required=True)
    parser.add_argument('--resume', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--segment-steps', type=int, default=5000)
    parser.add_argument('--segment-seconds', type=float, default=120.)
    parser.add_argument('--total-seconds', type=float, default=3600.)
    args = parser.parse_args()
    if not 1 <= args.total_seconds <= 86400:
        raise ValueError('total-seconds must be in 1..86400')
    args.out.mkdir(parents=True, exist_ok=False)
    checkpoint = args.resume.resolve()
    started = monotonic()
    rows = []
    while monotonic() - started < args.total_seconds:
        segment = args.out / f'segment-{len(rows):04d}'
        segment.mkdir()
        remaining = args.total_seconds - (monotonic() - started)
        if remaining < 1:
            break
        request = dict(tgm=str(args.tgm.resolve()), kind='qsa_structure',
            resumeCheckpoint=str(checkpoint), maxSteps=args.segment_steps,
            maxSeconds=min(args.segment_seconds, remaining))
        (segment / 'request.json').write_text(json.dumps(request, indent=2) + '\n')
        report = run(request, checkpoint_dir=segment / 'state.checkpoint')
        report_path = segment / 'result.json'
        report_path.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
        checkpoint = Path(report['checkpointDirectory'])
        row = dict(segment=len(rows), status=report['status'],
            structuralSteps=report['structuralSteps'], invocationSteps=report['invocationSteps'],
            currentTestIndex=report['currentTestIndex'], currentTestSteps=report['currentTestSteps'],
            completedTestCount=len(report['completedTests']), elapsedSeconds=report['elapsedSeconds'],
            resultFile=str(report_path.resolve()), checkpointDirectory=str(checkpoint))
        rows.append(row)
        progress = dict(runtimeReady=False, origin='fresh_tgm_source', segments=rows,
            latestCheckpoint=str(checkpoint), structureComplete=report['status']=='structure_complete',
            elapsedSeconds=monotonic() - started)
        temporary = args.out / 'progress.json.tmp'
        temporary.write_text(json.dumps(progress, indent=2) + '\n')
        temporary.replace(args.out / 'progress.json')
        print(json.dumps(row), flush=True)
        if progress['structureComplete'] or not report['invocationSteps']:
            break


if __name__ == '__main__':
    main()
