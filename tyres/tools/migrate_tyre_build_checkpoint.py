"""Copy an authenticated committed fresh checkpoint into a new build backend.

Dynamic and control files are copied byte-for-byte; only the new manifest
records the software transition. Physical source/runtime/kernel drift rejects.
"""
import argparse
import hashlib
import importlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tyres.tools.tyre_build_checkpoint import admit, restore
from tyres.reconstruction.tgm_input import load_tgm
from tyres.reconstruction.qsa_automated import AdaptiveHistory
from tyres.reconstruction.qsa_structural_pipeline import StructuralPipeline

REFERENCE_COMMITS = ('45bad6f', '083a6af')


def migrate(source, out, tgm, *, axisymmetric_engine, library=None,
            full_structural_engine='step', reference_commit='45bad6f'):
    if reference_commit not in REFERENCE_COMMITS:
        raise ValueError('Explicit verified predecessor commit required')
    backend = importlib.import_module('tyres.tools.tyre_build_backend')
    source, out = Path(source).resolve(), Path(out).resolve()
    if out.exists():
        raise FileExistsError('Fresh migration destination required')
    manifest = json.loads((source / 'manifest.json').read_text())
    if manifest.get('schemaVersion') != 2:
        raise ValueError('Committed schema2 fresh checkpoint required')
    old = manifest['provenance']
    committed = {}
    for name in ('tyre_build_backend.py', 'tyre_build_checkpoint.py'):
        data = subprocess.check_output(['git', 'show', reference_commit + ':tyres/tools/' + name], cwd=ROOT)
        committed[name] = hashlib.sha256(data).hexdigest()
    if (old.get('backendSha256') != committed['tyre_build_backend.py'] or
            old.get('checkpointImplementationSha256') != committed['tyre_build_checkpoint.py']):
        raise ValueError('Checkpoint implementation is not authenticated by the selected commit')
    current = backend.build_provenance(axisymmetric_engine, library, full_structural_engine)
    expected_old = dict(scenarioSha256=current['scenarioSha256'],
        backendSha256=committed['tyre_build_backend.py'],
        checkpointImplementationSha256=committed['tyre_build_checkpoint.py'],
        physics=current['physics'], nativeBinaries=current['nativeBinaries'])
    if reference_commit == '083a6af':
        expected_old.update(axisymmetricEngine=current['axisymmetricEngine'],
                            axisymmetricAdapter=current['axisymmetricAdapter'])
    if old != expected_old:
        raise ValueError('Committed predecessor physical source/runtime/native kernels changed')
    model = load_tgm(Path(tgm).resolve()).require_valid()
    base, mass = backend.source_controls(model)
    controls, parent_sha, _ = admit(source, model=model,
        construction_sha=backend.construction_sha(model), fresh_base=base, provenance=expected_old)
    pipeline = StructuralPipeline(model, controls['base'], total_mass=mass,
        condition=dict(gauge_pressure=model.axes['GaugePressure'][0],
            temperature=model.axes['CarcassTemperature'][0], rotation_squared=model.axes['RotationSquared'][0]),
        adaptive_history=AdaptiveHistory(0, 0., 0., 0., 0), display_counter=0, rounding_policy='nearest_even')
    restore(pipeline, controls, source, model=model)
    out.mkdir(parents=True)
    for name in ('state.json.gz', 'control.json'):
        shutil.copyfile(source / name, out / name)
    manifest.update(provenance=current, migration=dict(referenceCommit=reference_commit,
        committedImplementationSha256=committed, sourceManifestSha256=parent_sha,
        sourceCheckpoint=str(source), numericStateRewritten=False,
        targetAxisymmetricEngine=axisymmetric_engine, targetFullStructuralEngine=full_structural_engine))
    (out / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--tgm', type=Path, required=True)
    parser.add_argument('--axisymmetric-engine', choices=('python', 'native'), required=True)
    parser.add_argument('--library', type=Path)
    parser.add_argument('--full-structural-engine', choices=('step', 'block'), default='step')
    parser.add_argument('--reference-commit', choices=REFERENCE_COMMITS, default='45bad6f')
    args = parser.parse_args()
    result = migrate(args.source, args.out, args.tgm,
        axisymmetric_engine=args.axisymmetric_engine, library=args.library,
        full_structural_engine=args.full_structural_engine, reference_commit=args.reference_commit)
    print(json.dumps(result['migration']))


if __name__ == '__main__':
    main()
