"""Audit tTool CSV observations; this does not certify solver convergence."""
from __future__ import annotations
import argparse
import csv
import hashlib
import io
import json
import math
from pathlib import Path


def number(row: dict, key: str) -> float | None:
    try:
        value = float(row.get(key, ""))
        return value if math.isfinite(value) else None
    except (ValueError, TypeError):
        return None


def audit(path: Path, load_threshold_n: float = 1.0) -> dict:
    if not math.isfinite(load_threshold_n) or load_threshold_n < 0:
        raise ValueError("load threshold must be finite and nonnegative")
    data = path.read_bytes()
    reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig")))
    columns = reader.fieldnames or []
    observations = []
    for ordinal, row in enumerate(reader):
        force = number(row, "Vertical Force (N)")
        area = number(row, "Patch Area (m^2)")
        goal = number(row, "Goal Load (N)")
        observations.append({
            "row_ordinal": ordinal,
            "test_index_raw": row.get("Realtime Test Index"),
            "vertical_force_n": force,
            "loaded": abs(force) > load_threshold_n if force is not None else None,
            "positive_patch_area": area > 0 if area is not None else None,
            "goal_load_n": goal,
            "absolute_load_error_n": abs(force - goal) if force is not None and goal is not None and goal > 0 else None,
            "convergence": "unknown",
            "malformed_row": None in row or any(value is None for key, value in row.items() if key),
        })
    return {"schema_version": 1, "source": str(path.resolve()),
            "source_sha256": hashlib.sha256(data).hexdigest(), "row_count": len(observations),
            "load_threshold_n": load_threshold_n,
            "missing_columns": sorted(set(("Vertical Force (N)", "Patch Area (m^2)", "Realtime Test Index")) - set(columns)),
            "loaded_rows": sum(item["loaded"] is True for item in observations),
            "positive_patch_area_rows": sum(item["positive_patch_area"] is True for item in observations),
            "convergence": "unknown: CSV snapshots alone do not prove settling or QSA convergence",
            "rows": observations}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--load-threshold-n", type=float, default=1.0)
    args = parser.parse_args()
    if args.csv.resolve() == args.out.resolve():
        parser.error("output must differ from input")
    result = audit(args.csv, args.load_threshold_n)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"Rows: {result['row_count']}; loaded: {result['loaded_rows']}; convergence: unknown")


if __name__ == "__main__":
    main()
