"""Explicit resident execution for unchanged fresh-source warm test preparation.

Earlier C4 results remain immutable. Resident-produced states bind the extra
workspace adapter/library/runner identity and are preflighted before reuse.
"""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from tyres.tools.tyre_build_backend import NATIVE,sha
from tyres.tools.tyre_build_patch_warm import prepare_successor
from tyres.tools.tyre_build_cli import write_report
from tyres.tools.patch_contact_checkpoint_v6 import load,save
from tyres.reconstruction.native_bulk_batch import NativeBulkBatch
from tyres.reconstruction.qsa_fast_backend import FastQsaBackend
from tyres.reconstruction.qsa_patch_resident import PatchWorkspaceLibrary,advance_prepared_resident


# Complete LF/CRLF source revisions of the standalone runner and resident adapter
# before the equilibrium-only buffer handoff. Its regular C4 computation is identical.
_PREVIOUS_RUNNER = (
    '9b60be680e9458285dd15194951749407b5457a8742040deeb1a34bd9bffb788',
    'a222822dfdc90a6e848d47972b7a9baa173fd29423def4ef4cb9cd324c1f23c0',
)
_PREVIOUS_ADAPTER = (
    'da22796f8fdb61c9cd868e7bcc4ed027b83e2fd0ffa783e74bcbbd79c0132ab7',
    'ed49f8f379bbd8c9e79c988c9b9e31d40b4938902aa05aee770e6003e18c47fb',
)
_HANDOFF_ADAPTER = (
    '21dab60edd1ab355b59e4626066ac54f4dc0113b5f84d8a39e1d20021b651b24',
    '6164c120f5adcb4d1743d08e55258424b821f8bc09391630b33e28970e6896d2',
)


def workspace_identity(library):
    return dict(runnerSha256=sha(__file__),
        adapterSha256=sha(ROOT/'tyres/reconstruction/qsa_patch_resident.py'),
        libraryPath=str(library.path),librarySha256=library.binary_sha256,
        manifestSha256=library.manifest_sha256,physicalKernel='unchanged_c4',gettersPerBlock=2)


def _matches_workspace(stored, current):
    if stored == current:
        return True
    if (not isinstance(stored, dict) or current['adapterSha256'] not in _HANDOFF_ADAPTER
            or stored.get('runnerSha256') not in _PREVIOUS_RUNNER
            or stored.get('adapterSha256') not in _PREVIOUS_ADAPTER):
        return False
    return stored == {**current, 'runnerSha256': stored['runnerSha256'],
                      'adapterSha256': stored['adapterSha256']}


def _resume_provenance(folder, expected):
    manifest = folder / 'manifest.json'
    if manifest.stat().st_size > 65536:
        raise ValueError('Patch contact manifest too large')
    recorded = json.loads(manifest.read_bytes()).get('provenance')
    if (not isinstance(recorded, dict)
            or not _matches_workspace(recorded.get('resident_workspace'), expected['resident_workspace'])
            or recorded != {**expected, 'resident_workspace': recorded['resident_workspace']}):
        raise ValueError('Patch contact provenance mismatch')
    return recorded


def preflight_parent(path,identity):
    report = json.loads(Path(path).read_text())
    stored = report.get('provenance',{}).get('resident_workspace')
    if stored is not None and (not _matches_workspace(stored, identity) or report.get('executionEngine')!='resident'):
        raise ValueError('Resident predecessor adapter/library/runner identity changed')
    if report.get('executionEngine')=='resident' and stored is None:
        raise ValueError('Resident predecessor is missing its execution identity')
    return report


def run_successor_resident(*,structural_result,tgm,previous_report,out,library,
                          max_steps=10000,max_seconds=120.,resume=None):
    started = monotonic()
    if not isinstance(library,PatchWorkspaceLibrary):
        library = PatchWorkspaceLibrary(library)
    identity = workspace_identity(library)
    parent = preflight_parent(previous_report,identity)
    # Test2..9 also consume the preceding cached terminal positions.
    if 1<=parent.get('test',-1)<=8:
        preflight_parent(parent['provenance']['previousReport'],identity)
    prepared,settings,sweep,state,history,provenance,position_proof,mid_step = prepare_successor(
        structural_result=structural_result,tgm=tgm,previous_report=previous_report)
    provenance = {**provenance,'resident_workspace':identity}
    contact,steps = prepared.plane_magnitudes,0
    if resume is not None:
        expected = _resume_provenance(Path(resume), provenance)
        state,contact,history,steps = load(Path(resume),prepared.state,expected_provenance=expected)
    initial_counter = history.counter
    out = Path(out);out.mkdir(parents=True,exist_ok=False)
    write_report(out/'entry.json',dict(provenance=provenance,settings=settings,history=asdict(history),positionSelection=position_proof))
    inputs = {**prepared.assembly_inputs,'bulk_batch_kernel':NativeBulkBatch(NATIVE/'rf2_bulk_batch.dll')}
    fast = FastQsaBackend(NATIVE/'rf2_qsa_fast.dll',state=state,assembly_inputs=inputs)
    progress = advance_prepared_resident(library,fast=fast,state=state,contact=contact,history=history,
        steps=steps,gas=prepared.gas,step_factor=settings['step_factor'],time_scale_s=settings['time_scale_s'],
        goal_load_n=settings['goal_load_n'],max_steps=max_steps,max_seconds=max_seconds,getters_per_block=2)
    checkpoint = out/'state.checkpoint';save(checkpoint,progress,provenance=provenance)
    result = dict(kind='fresh_patch_warm',executionEngine='resident',runtimeReady=False,
        case=provenance['case'],test=provenance['test'],patchSteps=progress.steps,invocationSteps=progress.steps-steps,
        complete=progress.stopped=='converged_block',stopped=progress.stopped,
        completion=None if progress.completion is None else asdict(progress.completion),
        sourceOnly=True,nativeSolvedInputUsed=False,provenance=provenance,stateCheckpoint=str(checkpoint.resolve()),
        positionSelection=position_proof,inheritedAdaptiveCounter=initial_counter,adaptiveHistory=asdict(progress.history),
        nominalDeflectionStepM=sweep['nominal_deflection_step_m'],midDeflectionStepM=mid_step,
        planeOffsetM=settings['plane_offset'],getterCalls=progress.getter_calls,elapsedSeconds=monotonic()-started,
        validationScope='Actual source-only predecessor and native warm cache; resident adapter equivalence separately verified')
    write_report(out/'result.json',result)
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--structural-result',type=Path,required=True)
    p.add_argument('--tgm',type=Path,required=True)
    p.add_argument('--previous-report',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--library',type=Path,required=True)
    p.add_argument('--resume',type=Path)
    p.add_argument('--max-steps',type=int,default=10000)
    p.add_argument('--max-seconds',type=float,default=120.)
    a=p.parse_args()
    r=run_successor_resident(structural_result=a.structural_result,tgm=a.tgm,
        previous_report=a.previous_report,out=a.out,library=a.library,resume=a.resume,
        max_steps=a.max_steps,max_seconds=a.max_seconds)
    print(json.dumps({k:r[k] for k in ('case','test','patchSteps','complete','elapsedSeconds')}))
