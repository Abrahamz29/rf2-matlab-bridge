"""Complete local source/binary identity for the Sport225 time calibration."""
from __future__ import annotations

import hashlib
from pathlib import Path

from tyres.tools.qsa_replay_checkpoint import active_source_paths, runtime_identity

ROOT = Path(__file__).resolve().parents[2]
EXTRA_PYTHON = (
    'tyres/reconstruction/qsa_calibration.py',
    'tyres/reconstruction/qsa_fast_backend.py',
    'tyres/reconstruction/native_bulk_batch.py',
    'tyres/reconstruction/qsa_force_assembly_batched.py',
    'tyres/reconstruction/qsa_step_batched.py',
    'tyres/tools/calibrate_sport_case0_source_time.py',
    'tyres/tools/derive_sport_case0_idle_controls.py',
    'tyres/tools/sport_case0_calibration_provenance.py',
)
C_SOURCES = (
    'tyres/tools/native/rf2_qsa_fast.c',
    'tyres/tools/native/rf2_bulk_batch.c',
    'tyres/tools/native/rf2_bulk.c',
    'tyres/tools/native/rf2_qsa_stages.c',
)
BINARIES = (
    'tyres/output/reconstruction/native/rf2_qsa_fast.dll',
    'tyres/output/reconstruction/native/rf2_bulk_batch.dll',
)
BUILD_MANIFESTS = tuple(name.removesuffix('.dll') + '.build.json'
                        for name in BINARIES)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inventory(root: Path = ROOT) -> dict:
    root = Path(root)
    sources = set(active_source_paths(root))
    sources.update(root / name for name in (*EXTRA_PYTHON, *C_SOURCES))
    return {
        'source_files': {p.relative_to(root).as_posix(): sha(p)
                         for p in sorted(sources)},
        'binaries': {name: sha(root / name) for name in BINARIES},
        'build_manifests': {name: sha(root / name)
                            for name in BUILD_MANIFESTS},
        'runtime': runtime_identity(),
    }
