"""Targeted Case-1 split/resume and checkpoint integrity check."""
from __future__ import annotations

import gzip
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.tools.solve_sport_case1_bounded import _source_start, run
from tyres.tools.sport_case1_checkpoint import load


def main() -> None:
    with TemporaryDirectory() as temp:
        root = Path(temp)
        def paths(name):
            return root / f"{name}.json", root / f"{name}.checkpoint"
        direct_report, direct_folder = paths("direct8")
        split_report, split_folder = paths("split4")
        resumed_report, resumed_folder = paths("resumed8")
        direct = run(direct_report, direct_folder, resume=None,
                     entry_recomputes=2, seconds=120, max_steps=8)
        first = run(split_report, split_folder, resume=None,
                    entry_recomputes=2, seconds=120, max_steps=4)
        resumed = run(resumed_report, resumed_folder, resume=split_folder,
                      entry_recomputes=2, seconds=120, max_steps=8)
        if (direct["steps"], first["steps"], resumed["steps"]) != (8, 4, 8):
            raise AssertionError("Case-1 split/continuous step count")
        for filename in ("state.json.gz", "control.json"):
            a = (direct_folder / filename).read_bytes()
            b = (resumed_folder / filename).read_bytes()
            if filename.endswith(".gz"):
                a, b = gzip.decompress(a), gzip.decompress(b)
            if a != b:
                raise AssertionError(f"Case-1 split/continuous {filename} differs")
        if direct["latest"] != resumed["latest"] or direct["trend"] != resumed["trend"]:
            raise AssertionError("Case-1 split/continuous report differs")
        _, prepared, _, _, _, source, _ = _source_start(2)
        if load(resumed_folder, prepared.state, expected_source=source, count=11956)[3] != 8:
            raise AssertionError("Case-1 resumed checkpoint step")
        damaged = root / "damaged_state"
        shutil.copytree(resumed_folder, damaged)
        payload = damaged / "state.json.gz"
        raw = bytearray(payload.read_bytes())
        raw[-20] ^= 1
        payload.write_bytes(raw)
        try:
            load(damaged, prepared.state, expected_source=source, count=11956)
        except ValueError as error:
            if "digest" not in str(error):
                raise
        else:
            raise AssertionError("Damaged Case-1 state accepted")
        control_damaged = root / "damaged_control"
        shutil.copytree(resumed_folder, control_damaged)
        control = control_damaged / "control.json"
        raw = bytearray(control.read_bytes())
        raw[-2] ^= 1
        control.write_bytes(raw)
        try:
            load(control_damaged, prepared.state, expected_source=source, count=11956)
        except ValueError as error:
            if "digest" not in str(error):
                raise
        else:
            raise AssertionError("Damaged Case-1 controls accepted")
        try:
            load(resumed_folder, prepared.state,
                 expected_source={**source, "entry_recomputes": 1}, count=11956)
        except ValueError as error:
            if "provenance" not in str(error):
                raise
        else:
            raise AssertionError("Wrong Case-1 entry condition accepted")
        print("Case-1 split/resume bit exact at 8 steps; state, controls and provenance tampering rejected")


if __name__ == "__main__":
    main()
