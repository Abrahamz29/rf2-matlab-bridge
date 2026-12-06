"""Verify split resident steps and the grid Patch checkpoint boundary."""

import argparse
import gzip
from itertools import product
import json
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from verify_qsa_calculated_output import archived_fixture, finite_fixture, rejects
from verify_qsa_multipoint import fixture_point
from tyres.reconstruction.qsa_automated import AdaptiveHistory
from tyres.reconstruction.qsa_multipoint import MultipointQsaGrid
from tyres.reconstruction.qsa_patch_resident import PatchWorkspaceLibrary
from tyres.reconstruction.tgm_input import load_tgm
from tyres.tools import tyre_build_grid_patch as runner
from tyres.tools.tyre_build_backend import source_controls


def verify(library, out):
    out.mkdir(parents=True, exist_ok=False)
    template, first, archived_patches, *_ = archived_fixture()
    template, _, _, axes = finite_fixture(template, first, archived_patches)
    tgm = out / "fixture-not-source-solved.tgm"
    tgm.write_bytes(template)
    model = load_tgm(tgm)
    entry = out / "partial-structure.json"
    entry.write_text(json.dumps(dict(kind="qsa_grid_structure", status="bounded_partial",
                                     nativeSolvedInputUsed=False)))
    rejects(lambda: runner.admit_structure(entry, library), "completed source-only structural grid")
    points = tuple(fixture_point(first, condition, index, corner)
                   for index, (condition, corner) in enumerate(
                       zip(product(*axes), product(range(2), repeat=3), strict=True)))
    grid = MultipointQsaGrid(model, points)
    base, _ = source_controls(model)
    workspace = PatchWorkspaceLibrary(library)
    source = runner.GridSource(grid, workspace, base, AdaptiveHistory(0, 0., 0., 0., 0),
        dict(tgm_sha256=model.sha256, structuralTests=40))
    with patch.object(runner, "admit_structure", return_value=source):
        common = dict(structural_result=entry, library=library, max_seconds=120.)
        direct = runner.run_grid_patch(**common, out=out / "direct", max_steps=100, workers=6)
        first = runner.run_grid_patch(**common, out=out / "first", max_steps=31)
        first_report = out / "first/result.json"
        resumed = runner.run_grid_patch(**common, out=out / "resumed", max_steps=69, workers=8,
                                        resume=Path(first["stateCheckpoint"]))
        rejects(lambda: runner.run_grid_patch(**common, out=out / "invalid", max_steps=1, previous_report=first_report),
                "lineage, order or status")
        # A partial report cannot be supplied for production output.
        rejects(lambda: runner.export_grid_patch(structural_result=entry, latest=first_report,
                                                out=out / "invalid-export", library=library),
                "lineage, order or status")
    assert first["positionSelection"]["structural_test_count"] == 40
    assert first["positionSelection"]["requested_auto_id"] == 40
    assert first["completion"] is None and first["totalGetterCalls"] == 0
    for key in ("case", "test", "patchSteps", "adaptiveHistory", "completion", "totalGetterCalls", "positionSelection"):
        assert direct[key] == resumed[key], key
    assert resumed["patchSteps"] == 100 and resumed["totalGetterCalls"] == 2
    assert resumed["resumedFromManifestSha256"] == first["checkpointManifestSha256"]
    direct_path = Path(direct["stateCheckpoint"])
    resumed_path = Path(resumed["stateCheckpoint"])
    assert (direct_path / "control.json").read_bytes() == (resumed_path / "control.json").read_bytes()
    assert gzip.decompress((direct_path / "state.json.gz").read_bytes()) == (
        gzip.decompress((resumed_path / "state.json.gz").read_bytes()))
    assert not (out / "invalid-export").exists()
    return dict(synthetic_grid=True, real_resident_steps=True, split_steps=[31, 69], direct_steps=100,
                split_worker_counts=[1, 8], direct_worker_count=6,
                getter_calls=2, all_checkpoint_data_exact=True, partial_admission_rejected=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dll", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = verify(args.dll, args.out)
    (args.out / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report))
