"""Compare a completed source-only Sport225 build with the full native grid run."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from audit_ttool_qsa_performance import audit
from compare_calculated_grid_native import _compare, compare
from tyre_build_backend import sha


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def bound(reference):
    path = Path(reference['path']).resolve(strict=True)
    if sha(path) != reference['sha256']:
        raise ValueError(f'Linked benchmark input changed: {path}')
    return path, read_json(path)


def compare_run(source_result, native_tgm, native_decoded, native_coverage, native_log,
                *, prefix_result=None, matlab_seconds=None):
    source_path = Path(source_result).resolve(strict=True)
    source = read_json(source_path)
    if (source['status'] != 'grid_lookup_complete' or source['completedPatchTestCount'] != 110 or
            not source.get('lookupReady') or source.get('nativeSolvedInputUsed') is not False):
        raise ValueError('A complete source-only Sport225 calculation is required')
    _, structure = bound(source['structuralResult'])
    _, calculated = bound(source['calculatedOutput'])
    if (structure['sourceSha256'] != source['sourceSha256'] or len(structure['completedTests']) != 40 or
            calculated['completedPatchTests'] != 110 or calculated.get('nativeSolvedInputUsed') is not False):
        raise ValueError('Source report does not verify its full structure and Patch ancestry')

    decoded = read_json(native_decoded)
    coverage = read_json(native_coverage)
    complete = coverage['nativeCompletion']
    if (not decoded['nativeComplete'] or decoded['completedLowerBound'] != 150 or complete['tests'] != 150 or
            decoded['packetSha256'] != complete['packetSha256'] or
            sha(Path(native_tgm)) != complete['finishedAutosaveSha256'] or
            sha(Path(native_log)) != coverage['internalTiming']['archivedLogSha256']):
        raise ValueError('Native packet, finished TGM or log do not match the recorded run')
    payload = compare(source['calculatedTgm'], native_tgm)
    if payload['candidateSha256'] != source['calculatedTgmSha256']:
        raise ValueError('Source calculated TGM changed')

    lineage = calculated['patchAncestry']
    if len(lineage) != 110 or len(decoded['patchTests']) != 110:
        raise ValueError('Both runs require all 110 ordered Patch tests')
    load, native_load, volume, native_volume, source_patch_steps = [], [], [], [], []
    previous = None
    for ordinal, (link, native) in enumerate(zip(lineage, decoded['patchTests'], strict=True)):
        path, report = bound(dict(path=link['report'], sha256=link['reportSha256']))
        observed_path = path.with_name('observation.json')
        observation = read_json(observed_path)
        if (report['ordinal'] != ordinal or not report['complete'] or
                report['provenance']['previous'] != previous or
                report['checkpointManifestSha256'] != link['manifestSha256'] or
                report['checkpointManifestSha256'] != observation['checkpointManifestSha256'] or
                report['observationSha256'] != sha(observed_path) or observation['ordinal'] != ordinal or
                native['case'] * 10 + native['test'] != ordinal or not native['complete']):
            raise ValueError(f'Patch ancestry differs at ordinal {ordinal}')
        force, air = observation['record']['load_volume']
        load.append(force)
        volume.append(air)
        native_load.append(native['normalForceN'])
        native_volume.append(native['airVolumeM3'])
        source_patch_steps.append(report['patchSteps'])
        previous = link

    native_records, = audit(Path(native_log), 0, 150, None)['runs']
    native_steps = {row['index']: row['one_iteration']['count'] for row in native_records['tests']}
    native_steps[149] = complete['lastTestIntegrationSteps']
    if set(native_steps) != set(range(150)):
        raise ValueError('Native convergence counts do not cover the expected schedule')
    native_patch_steps = [native_steps[i] for i in range(40, 150)]
    setup_prefix = 0.
    structure_elapsed = structure['elapsedSeconds']
    if prefix_result is not None:
        prefix_path = Path(prefix_result).resolve(strict=True)
        prefix = read_json(prefix_path)
        original_complete = sha(prefix_path) == source['structuralResult']['sha256']
        continued = (structure.get('resumedFromManifestSha256') ==
                     sha(Path(prefix['checkpointDirectory']) / 'manifest.json') and
                     prefix['structuralSteps'] + structure['invocationSteps'] == structure['structuralSteps'])
        if prefix['sourceSha256'] != source['sourceSha256'] or not (original_complete or continued):
            raise ValueError('The timed structure prefix is not an ancestor of this build')
        setup_prefix = prefix['elapsedSeconds']
        if continued:
            structure_elapsed += setup_prefix
    source_total = setup_prefix + source['fullBuildSeconds']
    native_wall = coverage['wallSeconds']
    upper = native_wall.get('autosaveUpper', native_wall['observedUpper'])
    return dict(schema=1, sourceResult=str(source_path), sourceTgmSha256=source['sourceSha256'],
        payload=payload, sourceMidDeflectionStepM=calculated['midDeflectionStepM'],
        nativeMidDeflectionStepM=decoded['deflectionStepM'],
        patchNormalForce=_compare(tuple(load), tuple(native_load), 'd'),
        patchAirVolume=_compare(tuple(volume), tuple(native_volume), 'd'),
        convergence=dict(sourceStructure=[row['steps'] for row in structure['completedTests']],
            nativeStructureLog=[native_steps[i] for i in range(40)],
            sourcePatch=source_patch_steps, nativePatch=native_patch_steps,
            patchMismatches=[i for i, (x, y) in enumerate(zip(source_patch_steps, native_patch_steps, strict=True)) if x != y]),
        timing=dict(sourcePrefixSeconds=setup_prefix, sourceInvocationSeconds=source['fullBuildSeconds'],
            sourceTotalSeconds=source_total, sourceStructureElapsedSeconds=structure_elapsed,
            matlabInvocationSeconds=matlab_seconds,
            sourceToNativeWallRatio=[source_total / upper, source_total / native_wall['observedLower']],
            sourceStructure=structure.get('structuralTiming'), sourcePatch=source.get('patchTiming'),
            sourceWorkspace=source.get('patchWorkspace'), nativeWallSeconds=native_wall,
            nativeInternalTiming=coverage['internalTiming']))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--source-result', type=Path)
    source.add_argument('--matlab-summary', type=Path)
    for key in ('native-tgm', 'native-decoded', 'native-coverage', 'native-log', 'out'):
        parser.add_argument('--' + key, type=Path, required=True)
    parser.add_argument('--prefix-result', type=Path)
    args = parser.parse_args()
    matlab_seconds = None
    source_result = args.source_result
    if args.matlab_summary:
        summary = read_json(args.matlab_summary)
        source_result = summary['resultFile']
        matlab_seconds = summary['matlabSeconds']
    report = compare_run(source_result, args.native_tgm, args.native_decoded,
        args.native_coverage, args.native_log, prefix_result=args.prefix_result, matlab_seconds=matlab_seconds)
    with args.out.open('x', encoding='utf-8') as file:
        json.dump(report, file, indent=2, allow_nan=False)
        file.write('\n')


if __name__ == '__main__':
    main()
