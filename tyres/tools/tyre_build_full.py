"""MATLAB tyreBuild coordination for actual source QSA and a durable Patch sweep."""
from __future__ import annotations

import json
import math
from pathlib import Path
import subprocess
import sys
from time import monotonic

from tyres.reconstruction.native_calculated_output import CalculatedTgmEncoder
from tyres.reconstruction.qsa_patch_resident import PatchWorkspaceLibrary
from tyres.tools.tyre_build_backend import run, sha
from tyres.tools.tyre_build_cli import write_report
from tyres.tools.tyre_build_patch_observation import export
from tyres.tools.tyre_build_patch_start import run_start


STRUCTURE_OPTIONS = {'maxSteps', 'axisymmetricEngine', 'axisymmetricLibrary', 'fullStructuralEngine'}
FULL_OPTIONS = {'kind', 'tgm', 'maxSeconds', 'nativeLibrary', 'resumeFull', 'patchCaseParallel'}


def _read_reference(path, digest):
    path = Path(path).resolve(strict=True)
    if sha(path) != digest:
        raise ValueError(f'Build report has changed: {path}')
    return path, json.loads(path.read_text())


def _reference(path):
    path = Path(path).resolve(strict=True)
    return {'path': str(path), 'sha256': sha(path)}


def build_full(request, *, job):
    started = monotonic()
    extra = set(request) - (STRUCTURE_OPTIONS | FULL_OPTIONS)
    if extra or request.get('kind') != 'qsa_full':
        raise ValueError(f'Invalid full-build request fields: {sorted(extra)}')
    parallel_cases = request.get('patchCaseParallel', False)
    if type(parallel_cases) is not bool:
        raise ValueError('patchCaseParallel must be a boolean')
    tgm = Path(request['tgm']).resolve(strict=True)
    library = Path(request['nativeLibrary']).resolve(strict=True)
    budget = request.get('maxSeconds', 21600)
    if (type(budget) not in (int, float) or not math.isfinite(budget) or not 1 <= budget <= 86400):
        raise ValueError('Full tyreBuild maxSeconds must be in 1..86400')
    tgm_sha = sha(tgm)
    library_sha = sha(library)
    PatchWorkspaceLibrary(library)
    CalculatedTgmEncoder(library)
    job = job.resolve()

    def remaining():
        return budget - (monotonic() - started)

    structure_ref, patch_ref, warm_ref = None, None, None
    structure_reports = []
    if request.get('resumeFull'):
        prior = json.loads(Path(request['resumeFull']).read_text())
        if (prior.get('kind') != 'qsa_full' or prior.get('status') not in ('structural_partial', 'patch_partial')
                or prior.get('sourceSha256') != tgm_sha or prior.get('nativeLibrarySha256') != library_sha):
            raise ValueError('A partial full-build report for this TGM and native library is required')
        structure_reports = prior['structureReports']
        structure_ref = structure_reports[-1]
        structure_path, structure = _read_reference(structure_ref['path'], structure_ref['sha256'])
        patch_ref, warm_ref = prior['firstPatchReport'], prior['patchProgress']

    def result(status, output=None):
        value = dict(structure, kind='qsa_full', status=status, runtimeReady=False,
            structureReports=structure_reports, firstPatchReport=patch_ref, patchProgress=warm_ref,
            nativeLibrarySha256=library_sha, completedPatchTestCount=0,
            fullBuildSeconds=monotonic() - started, calculatedTgm=None)
        if patch_ref:
            _, report = _read_reference(patch_ref['path'], patch_ref['sha256'])
            value['completedPatchTestCount'] = int(report['complete'])
            if not report['complete'] and report['patchSteps'] >= 60000:
                value['patchStopReason'] = 'unconverged_test_reached_60000_step_backend_limit'
        if warm_ref:
            _, progress = _read_reference(warm_ref['path'], warm_ref['sha256'])
            value['completedPatchTestCount'] = len(progress['completedTests'])
            if 'stopReason' in progress:
                value['patchStopReason'] = progress['stopReason']
        if output is not None:
            value.update(calculatedTgm=str(job / 'calculated' / output['calculated_tgm']),
                         calculatedTgmSha256=output['calculated_sha256'],
                         lookupDiagnostic=output['diagnostic_only'], runtimeReady=output['runtime_ready'])
        if parallel_cases:
            value['patchCaseScheduling'] = dict(requested=True, enabled=False, fallbackReason='requires_finite_grid')
        value['limitations'] = [
            'A singleton build produces a diagnostic TGM for a one-point QSA grid.',
            'A singleton volume blend can produce a diagnostic TGM with nonfinite LookupV2 entries.',
            'The R1 transient test engine admits its verified BFGoodrich R1 input.',
        ]
        return value

    if structure_ref is None or structure['status'] != 'structure_complete':
        if structure_ref and remaining() < 1:
            return result('structural_partial')
        options = dict(kind='qsa_structure', tgm=str(tgm), maxSeconds=max(1., remaining()),
                       maxSteps=1000000, axisymmetricEngine='native', axisymmetricLibrary=str(library),
                       fullStructuralEngine='block')
        options.update({key:request[key] for key in STRUCTURE_OPTIONS if key in request})
        if structure_ref:
            options['resumeCheckpoint'] = structure['checkpointDirectory']
        structure = run(options, checkpoint_dir=job / 'structure.checkpoint')
        structure_path = job / 'structure.json'
        write_report(structure_path, structure)
        structure_reports = [*structure_reports, _reference(structure_path)]
    if structure['status'] != 'structure_complete':
        return result('structural_partial')
    if remaining() < 1:
        return result('patch_partial')

    if patch_ref is not None:
        patch_path, patch = _read_reference(patch_ref['path'], patch_ref['sha256'])
        if not patch['complete'] and patch['patchSteps'] >= 60000:
            return result('patch_unconverged')
    if patch_ref is None or not patch['complete']:
        start = run_start(structural_result=structure_path, tgm=tgm, out=job / 'patch-test0',
                          max_steps=60000, max_seconds=remaining(),
                          resume=Path(patch['stateCheckpoint']) if patch_ref else None)
        patch_path = job / 'patch-test0' / 'result.json'
        patch_ref = _reference(patch_path)
        if not start['complete']:
            return result('patch_unconverged' if start['patchSteps'] >= 60000 else 'patch_partial')
    if remaining() < 1:
        return result('patch_partial')

    previous, resume = patch_path, None
    if warm_ref:
        _, progress = _read_reference(warm_ref['path'], warm_ref['sha256'])
        if 'stopReason' in progress:
            return result('patch_unconverged')
        previous = Path(progress['previousCompletedReport'])
        resume = progress.get('resumeReport')
    if not warm_ref or not progress['patchSweepComplete']:
        directory = job / 'patch-sweep'
        command = [sys.executable, str(Path(__file__).with_name('continue_tyre_build_patch.py')),
                   '--structural-result', str(structure_path), '--tgm', str(tgm),
                   '--previous-report', str(previous), '--out', str(directory),
                   '--engine', 'resident', '--library', str(library),
                   '--total-seconds', str(max(1., remaining()))]
        if resume is not None:
            command.extend(('--resume-report', resume))
        subprocess.run(command, check=True)
        progress_path = directory / 'progress.json'
        if not progress_path.is_file():
            return result('patch_partial')
        warm_ref = _reference(progress_path)
        _, progress = _read_reference(warm_ref['path'], warm_ref['sha256'])
        if 'stopReason' in progress:
            return result('patch_unconverged')
        if not progress['patchSweepComplete']:
            return result('patch_partial')

    counts_paths = [_read_reference(entry['path'], entry['sha256'])[0] for entry in structure_reports]
    output = export(structure_path, tgm, Path(progress['previousCompletedReport']), job / 'calculated',
                    library=library, structural_chain=counts_paths, allow_singleton_diagnostic=True)
    return result('lookup_diagnostic' if output['diagnostic_only'] else 'completed', output)
