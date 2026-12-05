"""Join completed Case0 tests 0..6 (Fast) and 7..9 (Block V3).

The two journal histories stay separate.  This manifest inventories only
fully written, converged report/checkpoint pairs and pins both journals.
Downstream Patch record/volume producers recheck the checkpoint metrics.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.tools.build_sport225_case0_volume_manifest import REPORTS
from tyres.tools.solve_patch_contact_bounded import sha

OLD_JOURNAL = ROOT / "tyres/output/reconstruction/sport225-patch-case0-auto-t3to9-20261205/journal.json"
BLOCK_JOURNAL = ROOT / "tyres/output/reconstruction/sport225-patch-cases0t7-to6-block-v3-20261205/journal.json"


def build(old_journal_path: Path = OLD_JOURNAL,
          block_journal_path: Path = BLOCK_JOURNAL) -> dict:
    old = json.loads(old_journal_path.read_text())
    block = json.loads(block_journal_path.read_text())
    if (old.get("schema") != 1 or old["args"].get("start_test") != 3 or
            old["args"].get("end_test") != 9 or
            block.get("schema") != 1 or
            (block["args"].get("start_case"),
             block["args"].get("start_test")) != (0, 7)):
        raise ValueError("Expected Case0 Fast and Case0/Test7 Block journals")
    old_rows = [row for row in old["completed"] if row["test"] <= 6]
    if [row["test"] for row in old_rows] != list(range(3, 7)):
        raise ValueError("Old Fast lineage must finish Case0 tests 3..6")
    if (old["completed"] != old_rows or
            Path(block["args"]["previous_report"]).resolve() !=
            Path(old_rows[-1]["report"]).resolve() or
            block["args"]["initial_previous_report_sha256"] !=
            sha(Path(old_rows[-1]["report"]))):
        raise ValueError("Block lineage must start at unchanged Fast Test6")
    block_rows = [row for row in block["completed"] if row["case"] == 0]
    if [(row["case"], row["test"]) for row in block_rows] != [
            (0, test) for test in range(7, 7 + len(block_rows))] or len(block_rows) > 3:
        raise ValueError("Block Case0 tests must be consecutive from Test7")
    reports = list(REPORTS) + [Path(row["report"]) for row in old_rows]
    reports += [Path(row["report"]) for row in block_rows]
    entries = []
    tgm_hash = grid_hash = None
    for test, path in enumerate(reports):
        path = path.resolve()
        if not path.is_relative_to(ROOT):
            raise ValueError("Source report outside workspace")
        report = json.loads(path.read_text())
        manifest_path = path.with_suffix(".checkpoint") / "manifest.json"
        manifest = json.loads(manifest_path.read_text())
        provenance = report["provenance"]
        if ((report.get("case"), report.get("test"), report.get("complete"),
             report.get("stopped")) != (0, test, True, "converged_block") or
                manifest.get("provenance") != provenance or
                (tgm_hash is not None and provenance["tgm_sha256"] != tgm_hash) or
                (grid_hash is not None and provenance["grid_sha256"] != grid_hash) or
                report.get("source_only") is not False):
            raise ValueError(f"Source Case0 report lineage/completion differs: {path}")
        tgm_hash, grid_hash = provenance["tgm_sha256"], provenance["grid_sha256"]
        entries.append({"case": 0, "test": test,
                        "report": path.relative_to(ROOT).as_posix(),
                        "report_sha256": sha(path),
                        "checkpoint_manifest_sha256": sha(manifest_path)})
    return {"schema": 1, "kind": "sport225_source_patch_volume_input",
            "entries": entries, "case0_completed_tests": len(entries),
            "case0_complete": len(entries) == 10,
            "tgm_sha256": tgm_hash, "structural_grid_sha256": grid_hash,
            "source_only": False,
            "lineage": "Fast Case0/Test0..6 plus Block V3 Case0/Test7..9",
            "old_journal_sha256": sha(old_journal_path),
            "block_journal_sha256": sha(block_journal_path),
            "limitation": "Source-computed profile with native-seeded controller ancestry"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--old-journal", type=Path, default=OLD_JOURNAL)
    parser.add_argument("--block-journal", type=Path, default=BLOCK_JOURNAL)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Fresh manifest path required")
    value = build(args.old_journal, args.block_journal)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")
    print(json.dumps({"completed_tests": value["case0_completed_tests"],
                      "complete": value["case0_complete"]}))


if __name__ == "__main__":
    main()
