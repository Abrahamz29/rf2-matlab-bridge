"""Isolated native-table-atan experiment on retained Sport225 return states."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
import json
import math
from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tyres.reconstruction.qsa_native_crt_atan import atan2_table_branch, load_atan_table
from tyres.reconstruction.qsa_native_crt_trig import sin_cos
from tyres.tools.audit_sport_early_matrix_from_states import audit


def compare(capture: Path, tgm: Path, pe: Path) -> dict:
    table = load_atan_table(pe)
    native_atan2 = lambda y, x: atan2_table_branch(y, x, table)
    with ExitStack() as stack:
        stack.enter_context(patch.object(math, "atan2", native_atan2))
        stack.enter_context(patch.object(math, "sin", lambda angle: sin_cos(angle)[0]))
        stack.enter_context(patch.object(math, "cos", lambda angle: sin_cos(angle)[1]))
        result = audit(capture, tgm)
    return {"pe_sha256": table.pe_sha256,
            "baseline_rx_exact": result["rows"][0]["baseline_rx_exact"],
            "matrix_exact_words": [row.get("matrix_exact_words") for row in result["rows"]],
            "matrix_first_mismatch": [row.get("first_matrix_mismatch") for row in result["rows"]],
            "scope": "Retained native Case 0–2 solved states; table branch plus Python fallback for zero/small ratios; observer/reduction only."}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("tgm", type=Path)
    parser.add_argument("pe", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(args.capture, args.tgm, args.pe)))


if __name__ == "__main__":
    main()
