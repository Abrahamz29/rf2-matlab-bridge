"""Copy an authenticated 45bad6f fresh checkpoint into a new build backend.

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

REFERENCE_COMMIT = '45bad6f'


def migrate(source, out, tgm, *, axisymmetric_engine, library=None):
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
        data = subprocess.check_output(['git', 'show', REFERENCE_COMMIT + ':tyres/tools/' + name], cwd=ROOT)
        committed[name] = hashlib.sha256(data).hexdigest()
    if (old.get('backendSha256') != committed['tyre_build_backend.py'] or
            old.get('checkpointImplementationSha256') != committed['tyre_build_checkpoint.py']):
        raise ValueError('Checkpoint implementation is not authenticated by commit 45bad6f')
    current = backend.build_provenance(axisymmetric_engine, library)
    expected_old = dict(scenarioSha256=current['scenarioSha256'],
        backendSha256=committed['tyre_build_backend.py'],
        checkpointImplementationSha256=committed['tyre_build_checkpoint.py'],
        physics=current['physics'], nativeBinaries=current['nativeBinaries'])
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
    manifest.update(provenance=current, migration=dict(referenceCommit=REFERENCE_COMMIT,
        committedImplementationSha256=committed, sourceManifestSha256=parent_sha,
        sourceCheckpoint=str(source), numericStateRewritten=False,
        targetAxisymmetricEngine=axisymmetric_engine))
    (out / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--tgm', type=Path, required=True)
    parser.add_argument('--axisymmetric-engine', choices=('python', 'native'), required=True)
    parser.add_argument('--library', type=Path)
    args = parser.parse_args()
    result = migrate(args.source, args.out, args.tgm,
        axisymmetric_engine=args.axisymmetric_engine, library=args.library)
    print(json.dumps(result['migration']))


if __name__ == '__main__':
    main()
