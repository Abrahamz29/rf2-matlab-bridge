"""Inventory complete source Patch cases 0..6 across Fast/Block V3 lineage.

Case0 combines the older Fast tests 0..6 with Block V3 tests 7..9. Later
cases come solely from the Block V3 journal. A case enters the manifest only
after all ten tests have genuinely completed; Cases7..10 are outside this
Lookup volume fit and can never be inferred by this producer.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.tools.solve_patch_contact_bounded import sha

CASE0 = ROOT / "tyres/output/reconstruction/sport225-case0-mixed-volume-input-full10-20261205.json"
BLOCK_JOURNAL = ROOT / "tyres/output/reconstruction/sport225-patch-cases0t7-to6-block-v3-20261205/journal.json"


def _path(value: str) -> Path:
    path = (ROOT / value).resolve()
    if not path.is_relative_to(ROOT):
        raise ValueError("Source report/checkpoint outside workspace")
    return path


def _verified_entry(row: dict, *, case: int, test: int,
                    tgm_hash: str, grid_hash: str) -> dict:
    path = _path(row["report"])
    checkpoint = _path(row["checkpoint"])
    if checkpoint != path.with_suffix(".checkpoint"):
        raise ValueError("Report/checkpoint stem differs")
    report = json.loads(path.read_text())
    manifest_path = checkpoint / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    provenance = report["provenance"]
    if ((report.get("case"), report.get("test"), report.get("backend"),
         report.get("complete"), report.get("stopped"), report.get("source_only"))
            != (case, test, "fast_block_v3", True, "converged_block", False) or
            manifest.get("provenance") != provenance or
            provenance.get("tgm_sha256") != tgm_hash or
            provenance.get("grid_sha256") != grid_hash or
            any(provenance.get(key) != "source_native_seeded" for key in
                ("grid_origin", "controls_origin", "history_origin"))):
        raise ValueError(f"Unverified Block V3 completion: {path}")
    return {"case": case, "test": test,
            "report": path.relative_to(ROOT).as_posix(),
            "report_sha256": sha(path),
            "checkpoint_manifest_sha256": sha(manifest_path)}


def build(case0_path: Path = CASE0, journal_path: Path = BLOCK_JOURNAL) -> dict:
    case0_raw = case0_path.read_bytes()
    journal_raw = journal_path.read_bytes()
    case0 = json.loads(case0_raw)
    journal = json.loads(journal_raw)
    if (case0.get("schema") != 1 or
            case0.get("kind") != "sport225_source_patch_volume_input" or
            case0.get("case0_complete") is not True or
            case0.get("source_only") is not False or
            len(case0.get("entries", [])) != 10 or
            [(r["case"], r["test"]) for r in case0["entries"]] !=
                [(0, test) for test in range(10)] or
            journal.get("schema") != 1 or
            (journal["args"].get("start_case"), journal["args"].get("start_test"),
             journal["args"].get("end_case")) != (0, 7, 6)):
        raise ValueError("Completed mixed Case0 and expected Block V3 journal required")
    entries = []
    for row in case0["entries"]:
        path = _path(row["report"])
        manifest_path = path.with_suffix(".checkpoint") / "manifest.json"
        if (sha(path) != row["report_sha256"] or
                sha(manifest_path) != row["checkpoint_manifest_sha256"]):
            raise ValueError("Pinned mixed Case0 report/checkpoint changed")
        entries.append(row)
    rows = journal["completed"]
    if len(rows) < 3 or [(r["case"], r["test"]) for r in rows[:3]] != [
            (0, 7), (0, 8), (0, 9)]:
        raise ValueError("Block journal must begin with Case0 tests7..9")
    for test, row in enumerate(rows[:3], start=7):
        matched = _verified_entry(row, case=0, test=test,
                                  tgm_hash=case0["tgm_sha256"],
                                  grid_hash=case0["structural_grid_sha256"])
        if matched != entries[test]:
            raise ValueError("Mixed Case0/Block journal identity differs")
    subsequent = rows[3:]
    if any((row["case"], row["test"]) != (1 + i // 10, i % 10)
           for i, row in enumerate(subsequent)) or len(subsequent) > 60:
        raise ValueError("Block Case1..6 completions must be in native order")
    complete_later = len(subsequent) // 10
    for i, row in enumerate(subsequent[:10 * complete_later]):
        case, test = 1 + i // 10, i % 10
        entries.append(_verified_entry(
            row, case=case, test=test,
            tgm_hash=case0["tgm_sha256"],
            grid_hash=case0["structural_grid_sha256"]))
    return {"schema": 1, "kind": "sport225_source_patch_volume_input",
            "entries": entries, "complete_cases": list(range(complete_later + 1)),
            "pending_case": 1 + complete_later if complete_later < 6 else None,
            "pending_completed_tests": len(subsequent) % 10,
            "tgm_sha256": case0["tgm_sha256"],
            "structural_grid_sha256": case0["structural_grid_sha256"],
            "source_only": False,
            "lineage": "Mixed Fast/Block V3 Case0; serial Block V3 Cases1..6",
            "case0_manifest_sha256": hashlib.sha256(case0_raw).hexdigest(),
            "block_journal_sha256": hashlib.sha256(journal_raw).hexdigest(),
            "limitation": "Source-computed profile with native-seeded controller ancestry"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case0", type=Path, default=CASE0)
    parser.add_argument("--block-journal", type=Path, default=BLOCK_JOURNAL)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Fresh manifest path required")
    value = build(args.case0, args.block_journal)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")
    print(json.dumps({"complete_cases": value["complete_cases"],
                      "pending_case": value["pending_case"],
                      "pending_completed_tests": value["pending_completed_tests"]}))


if __name__ == "__main__":
    main()
