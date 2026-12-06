"""Post-computation trajectory comparison for the bounded fresh tyreBuild stage.

The reference is never passed into the build engine. This checks regression
against the separately verified source trajectory, not full native tTool parity.
"""
import argparse
import hashlib
import json
from pathlib import Path


def verify(result_path, reference_path):
    result = json.loads(result_path.read_text())
    reference = json.loads(reference_path.read_text())
    if (result.get('kind') != 'qsa_structure' or
            result.get('nativeSolvedInputUsed') is not False or
            result.get('runtimeReady') is not False or
            result.get('currentTestIndex') != 0):
        raise ValueError('Fresh bounded Case0 result required')
    step = result['structuralSteps']
    row = next(r for r in reference['selected_steps'] if r['step'] == step)
    state = result['stateDigest']
    comparisons = {key: state[key] == row[key + '_sha256']
                   for key in ('positions', 'velocities', 'forces')}
    comparisons.update(ramp=state['ramp'] == row['ramp'],
        damping=state['damping'] == row['damping'],
        adaptiveHistory=state['adaptiveHistory'] == row['adaptive_history'])
    if reference.get('steps') == step and 'latest' in reference:
        comparisons['completion'] = result['latestCompletion'] == reference['latest']
    report = dict(steps=step, comparisons=comparisons,
        allExact=all(comparisons.values()), nativeEndToEndParityClaim=False,
        resultSha256=hashlib.sha256(result_path.read_bytes()).hexdigest(),
        referenceSha256=hashlib.sha256(reference_path.read_bytes()).hexdigest())
    if not report['allExact']:
        raise AssertionError(report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--result', type=Path, required=True)
    parser.add_argument('--reference', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError(args.out)
    report = verify(args.result, args.reference)
    args.out.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report))


if __name__ == '__main__':
    main()
