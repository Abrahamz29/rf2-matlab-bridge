"""Explicit provenance for a bitwise-verified Case-3 wholemesh continuation.

State serialization is identical to the existing Case-3 checkpoint format.
The immutable parent manifest and batch implementation are added to the
provenance instead of silently relabeling an old checkpoint.
"""
from __future__ import annotations

from pathlib import Path

from sport_case3_checkpoint import (  # noqa: F401
    digest, load, save, provenance as original_provenance,
)


def provenance(root: Path, entry_manifest: Path, firststep_manifest: Path,
               tgm_sha: str, exe_sha: str, *, parent_manifest: Path) -> dict:
    source = original_provenance(root, entry_manifest, firststep_manifest,
                                 tgm_sha, exe_sha, backend='compiled')
    new_paths = (
        root / 'tyres/tools/sport_case3_batch_checkpoint.py',
        root / 'tyres/tools/solve_sport_case3_batch_bounded.py',
        root / 'tyres/tools/migrate_sport_case3_batch_checkpoint.py',
        root / 'tyres/reconstruction/native_bulk_batch.py',
        root / 'tyres/reconstruction/qsa_force_assembly_batched.py',
        root / 'tyres/reconstruction/qsa_step_batched.py',
    )
    source['source_files'].update({p.relative_to(root).as_posix(): digest(p)
                                   for p in new_paths})
    folder = root / 'tyres/output/reconstruction/native'
    source['accelerator_artifacts'].update({
        name: digest(folder / name)
        for name in ('rf2_bulk_batch.dll', 'rf2_bulk_batch.build.json')})
    source['backend'] = 'compiled_wholemesh_batch'
    source['parent_checkpoint_manifest_sha256'] = digest(parent_manifest)
    return source
