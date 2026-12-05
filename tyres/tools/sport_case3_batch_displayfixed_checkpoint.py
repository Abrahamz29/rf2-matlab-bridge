"""Versioned Case-3 checkpoint after native-confirmed constant display counter."""
from __future__ import annotations

from pathlib import Path

from sport_case3_checkpoint import digest, load, save


def provenance(root: Path, batch_source: dict, *, batch_parent: Path,
               native_manifest: Path) -> dict:
    source = dict(batch_source)
    source['source_files'] = dict(batch_source['source_files'])
    for name in ('sport_case3_batch_displayfixed_checkpoint.py',
                 'solve_sport_case3_batch_displayfixed.py',
                 'migrate_sport_case3_batch_displayfixed.py'):
        path = root / 'tyres/tools' / name
        source['source_files'][path.relative_to(root).as_posix()] = digest(path)
    source['backend'] = 'compiled_wholemesh_batch_displayfixed'
    source['batch_parent_checkpoint_manifest_sha256'] = digest(
        batch_parent / 'manifest.json')
    source['native_boundary_manifest_sha256'] = digest(native_manifest)
    source['display_policy'] = 'constant_101_from_native_case3_100_and_success'
    return source
