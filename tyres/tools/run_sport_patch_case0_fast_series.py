"""Bounded, journaled Case0 Patch test series after one converged fast test.

Each next test has an explicit, metric-checked handoff; one Batch 100-step
anchor is hash-bound before migration to the separate Fast backend. Native
packets are comparison targets, never state inputs. A restart reads the journal
and resumes the last fast checkpoint through the strict solver load path.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.tools.compare_sport_patch_source_case0_final import compare
from tyres.tools.prepare_sport_patch_next_test_fast import prepare
from tyres.tools.solve_patch_contact_bounded import sha, solve as batch_solve
from tyres.tools.solve_patch_contact_fast_bounded import solve as fast_solve


def _write(path: Path, value: dict) -> None:
    raw = (json.dumps(value, indent=2, allow_nan=False) + "\n").encode()
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_bytes(raw)
    temp.replace(path)


def _read_report(path: Path, *, case: int, test: int, backend: str) -> dict:
    result = json.loads(path.read_text())
    if (result.get("case"), result.get("test"), result.get("backend")) != (
            case, test, backend):
        raise ValueError("Series report case/test/backend differs")
    return result


def run(*, tgm: Path, grid: Path, native_dir: Path,
        previous_report: Path, previous_checkpoint: Path,
        previous_parent_batch: Path, previous_controls: Path,
        previous_history: Path, start_test: int, end_test: int,
        out_dir: Path, segment_steps: int, max_test_steps: int,
        deadline_seconds: float, max_wall_seconds: float) -> dict:
    if not 1 <= start_test <= end_test <= 9 or not 100 <= segment_steps <= 5000 or \
            segment_steps % 100 or not 100 <= max_test_steps <= 30000 or \
            max_test_steps % 100 or not 30 <= deadline_seconds <= 600 or \
            max_wall_seconds < deadline_seconds:
        raise ValueError("Bounded test range, segment, deadline and step limits required")
    args = {"tgm": str(tgm.resolve()), "grid": str(grid.resolve()),
            "native_dir": str(native_dir.resolve()),
            "previous_report": str(previous_report.resolve()),
            "previous_checkpoint": str(previous_checkpoint.resolve()),
            "previous_parent_batch": str(previous_parent_batch.resolve()),
            "previous_controls": str(previous_controls.resolve()),
            "previous_history": str(previous_history.resolve()),
            "start_test": start_test, "end_test": end_test,
            "segment_steps": segment_steps, "max_test_steps": max_test_steps,
            "deadline_seconds": deadline_seconds,
            "tgm_sha256": sha(tgm), "grid_sha256": sha(grid)}
    prior = _read_report(previous_report, case=0, test=start_test - 1,
                         backend="fast")
    if (prior.get("complete") is not True or
            prior.get("stopped") != "converged_block" or
            any(prior["provenance"][key] != "source_native_seeded" for key in
                ("grid_origin", "controls_origin", "history_origin"))):
        raise ValueError("Series requires the completed native-seeded prior fast test")
    journal_path = out_dir / "journal.json"
    if journal_path.exists():
        journal = json.loads(journal_path.read_text())
        if journal.get("schema") != 1 or journal.get("args") != args:
            raise ValueError("Series journal input identity differs")
    else:
        if out_dir.exists():
            raise FileExistsError("Fresh series output folder or existing journal required")
        out_dir.mkdir(parents=True)
        journal = {"schema": 1, "args": args,
                   "next_test": start_test, "completed": [],
                   "previous": {"report": str(previous_report.resolve()),
                                "checkpoint": str(previous_checkpoint.resolve()),
                                "parent_batch": str(previous_parent_batch.resolve()),
                                "controls": str(previous_controls.resolve()),
                                "history": str(previous_history.resolve())},
                   "current": None}
        _write(journal_path, journal)
    began = monotonic()
    while journal["next_test"] <= end_test:
        if monotonic() - began + deadline_seconds > max_wall_seconds:
            break
        test = journal["next_test"]
        previous = {key: Path(value) for key, value in journal["previous"].items()}
        current = journal["current"]
        if current is None:
            entry = out_dir / f"test{test}-entry"
            prepare(previous_report=previous["report"],
                    previous_checkpoint=previous["checkpoint"],
                    parent_batch_checkpoint=previous["parent_batch"],
                    tgm=tgm, grid=grid, controls=previous["controls"],
                    history_file=previous["history"], out=entry)
            current = {"test": test, "entry": str(entry), "anchor": None,
                       "latest": None, "segment": 0}
            journal["current"] = current
            _write(journal_path, journal)
        if current["test"] != test:
            raise ValueError("Series journal current test differs")
        entry = Path(current["entry"])
        controls, history = entry / "controls.json", entry / "history.json"
        if current["anchor"] is None:
            anchor_report = out_dir / f"test{test}-batch-anchor100.json"
            anchor_checkpoint = out_dir / f"test{test}-batch-anchor100.checkpoint"
            result = batch_solve(
                tgm=tgm, grid=grid, controls=controls, history_file=history,
                grid_origin="source_native_seeded",
                controls_origin="source_native_seeded",
                history_origin="source_native_seeded",
                case=0, test=test, step_limit=100,
                deadline_seconds=deadline_seconds,
                resume=None, checkpoint=anchor_checkpoint,
                backend="batch", getters_per_block=2)
            _write(anchor_report, result)
            if result["steps"] != 100 or result["complete"]:
                raise ValueError("Expected full nonterminal Batch anchor")
            current["anchor"] = {"report": str(anchor_report),
                                  "checkpoint": str(anchor_checkpoint)}
            _write(journal_path, journal)
        anchor = Path(current["anchor"]["checkpoint"])
        while True:
            latest = current["latest"]
            if latest is None:
                steps, resume = 100, None
            else:
                last = _read_report(Path(latest["report"]),
                                    case=0, test=test, backend="fast")
                if last["complete"]:
                    break
                steps, resume = last["steps"], Path(latest["checkpoint"])
            if steps >= max_test_steps:
                raise ValueError(f"Test {test} did not converge by {max_test_steps} steps")
            if monotonic() - began + deadline_seconds > max_wall_seconds:
                return journal
            number = current["segment"] + 1
            stem = out_dir / f"test{test}-fast-seg{number:02d}"
            report_path = stem.with_suffix(".json")
            checkpoint = Path(str(stem) + ".checkpoint")
            result = fast_solve(
                tgm=tgm, grid=grid, controls=controls, history_file=history,
                grid_origin="source_native_seeded",
                controls_origin="source_native_seeded",
                history_origin="source_native_seeded",
                case=0, test=test, parent_batch_checkpoint=anchor,
                resume_fast=resume,
                step_limit=min(max_test_steps, steps + segment_steps),
                deadline_seconds=deadline_seconds,
                checkpoint=checkpoint, getters_per_block=2)
            _write(report_path, result)
            if result["steps"] <= steps:
                raise ValueError("Fast segment made no progress")
            current["segment"] = number
            current["latest"] = {"report": str(report_path),
                                  "checkpoint": str(checkpoint)}
            _write(journal_path, journal)
            print(json.dumps({"test": test, "steps": result["steps"],
                              "residual_n": result["combined_error_n"],
                              "complete": result["complete"]}), flush=True)
            if result["complete"]:
                break
        final = current["latest"]
        final_report = _read_report(Path(final["report"]),
                                    case=0, test=test, backend="fast")
        if not final_report["complete"] or final_report["stopped"] != "converged_block":
            raise ValueError("Only genuine converged blocks may advance tests")
        comparison_path = out_dir / f"test{test}-native-final.json"
        comparison = compare(Path(final["report"]), Path(final["checkpoint"]),
                             native_dir, test=test)
        _write(comparison_path, comparison)
        journal["completed"].append({"test": test, "report": final["report"],
                                     "checkpoint": final["checkpoint"],
                                     "native_comparison": str(comparison_path)})
        journal["previous"] = {"report": final["report"],
                               "checkpoint": final["checkpoint"],
                               "parent_batch": str(anchor),
                               "controls": str(controls), "history": str(history)}
        journal["next_test"] = test + 1
        journal["current"] = None
        _write(journal_path, journal)
    return journal


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("tgm", "grid", "native-dir", "previous-report",
                 "previous-checkpoint", "previous-parent-batch",
                 "previous-controls", "previous-history", "out-dir"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--start-test", type=int, default=3)
    parser.add_argument("--end-test", type=int, default=9)
    parser.add_argument("--segment-steps", type=int, default=2000)
    parser.add_argument("--max-test-steps", type=int, default=30000)
    parser.add_argument("--deadline-seconds", type=float, default=300)
    parser.add_argument("--max-wall-seconds", type=float, default=43200)
    a = parser.parse_args()
    result = run(tgm=a.tgm, grid=a.grid, native_dir=a.native_dir,
                 previous_report=a.previous_report,
                 previous_checkpoint=a.previous_checkpoint,
                 previous_parent_batch=a.previous_parent_batch,
                 previous_controls=a.previous_controls,
                 previous_history=a.previous_history,
                 start_test=a.start_test, end_test=a.end_test,
                 out_dir=a.out_dir, segment_steps=a.segment_steps,
                 max_test_steps=a.max_test_steps,
                 deadline_seconds=a.deadline_seconds,
                 max_wall_seconds=a.max_wall_seconds)
    print(json.dumps({"completed_tests": [item["test"] for item in result["completed"]],
                      "next_test": result["next_test"]}), flush=True)


if __name__ == "__main__":
    main()
