"""Compare a bounded 88-cell hotspot capture against source-prepared cells."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]

import capture_rf2_fy_bulk_hotspots as hotspot
import compare_native_fy_bulk_seed as baseline


def compare(folder: Path, tgm: Path, virgin: Path | None = None) -> dict:
    folder = Path(folder)
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    if (tuple(manifest.get("cell_indices", ())) != hotspot.HOTSPOT_INDICES or
            tuple(manifest.get("mismatch_nodes", ())) != hotspot.MISMATCH_NODES):
        raise ValueError("Hotspot selection/provenance mismatch")
    old_indices = baseline.CELL_INDICES
    try:
        baseline.CELL_INDICES = hotspot.HOTSPOT_INDICES
        with hotspot.hotspot_decode():
            result = baseline.compare(folder, Path(tgm), None if virgin is None else Path(virgin))
    finally:
        baseline.CELL_INDICES = old_indices
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("tgm", type=Path)
    parser.add_argument("--virgin", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Fresh output path required")
    result = compare(args.capture, args.tgm, args.virgin)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({"cells": {phase: {"exact_words": row["exact_words"], "words": row["words"]}
                                for phase, row in result["phases"].items()},
                      "force": result.get("force_comparison")}, indent=2))


if __name__ == "__main__":
    main()
