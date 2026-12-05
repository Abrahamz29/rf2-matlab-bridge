"""Inventory verified Case0 source Patch reports for the volume producer.

Test0..2 are explicit completed predecessors; later tests come from the
bounded series journal. The downstream producer validates each checkpoint,
implementation digest, convergence metric and structural-grid lineage.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.tools.solve_patch_contact_bounded import sha

REPORTS = (
    ROOT / "tyres/output/reconstruction/sport225-patch-case0-batch-seg18-20261205.json",
    ROOT / "tyres/output/reconstruction/sport225-patch-case0-test1-fast-seg17-20261205.json",
    ROOT / "tyres/output/reconstruction/sport225-patch-case0-test2-fast-seg09-20261205.json",
)
JOURNAL = ROOT / "tyres/output/reconstruction/sport225-patch-case0-auto-t3to9-20261205/journal.json"


def build(journal_path: Path = JOURNAL) -> dict:
    journal = json.loads(journal_path.read_text())
    if journal.get("schema") != 1 or journal["args"]["start_test"] != 3 or \
            journal["args"]["end_test"] != 9:
        raise ValueError("Expected bounded Case0 Test3..9 journal")
    paths = list(REPORTS)
    expected = 3
    for row in journal["completed"]:
        if row["test"] != expected:
            raise ValueError("Completed Case0 tests must be consecutive")
        path = Path(row["report"]).resolve()
        checkpoint = Path(row["checkpoint"]).resolve()
        if path.with_suffix(".checkpoint") != checkpoint:
            raise ValueError("Report/checkpoint stem differs")
        paths.append(path)
        expected += 1
    entries = []
    tgm_hash = grid_hash = None
    for test, path in enumerate(paths):
        path = path.resolve()
        if not path.is_relative_to(ROOT):
            raise ValueError("Source report outside workspace")
        report = json.loads(path.read_text())
        manifest_path = path.with_suffix(".checkpoint") / "manifest.json"
        manifest = json.loads(manifest_path.read_text())
        provenance = report["provenance"]
        if ((report["case"], report["test"], report["complete"], report["stopped"])
                != (0, test, True, "converged_block") or
                manifest["provenance"] != provenance or
                (tgm_hash is not None and provenance["tgm_sha256"] != tgm_hash) or
                (grid_hash is not None and provenance["grid_sha256"] != grid_hash)):
            raise ValueError("Source Case0 report lineage/completion differs")
        tgm_hash, grid_hash = provenance["tgm_sha256"], provenance["grid_sha256"]
        entries.append({"case": 0, "test": test,
                        "report": path.relative_to(ROOT).as_posix(),
                        "report_sha256": sha(path),
                        "checkpoint_manifest_sha256": sha(manifest_path)})
    return {"schema": 1, "kind": "sport225_source_patch_volume_input",
            "entries": entries,
            "case0_completed_tests": len(entries),
            "case0_complete": len(entries) == 10,
            "tgm_sha256": tgm_hash,
            "structural_grid_sha256": grid_hash,
            "source_only": False,
            "limitation": "Case0 source-computed profile with native-seeded controller ancestry"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--journal", type=Path, default=JOURNAL)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Fresh manifest path required")
    result = build(args.journal)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(json.dumps({"completed_tests": result["case0_completed_tests"],
                      "complete": result["case0_complete"]}))


if __name__ == "__main__":
    main()
