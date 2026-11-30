"""Targeted bit-exact split/resume and tamper checks for Sport225 case 0."""
from __future__ import annotations

import gzip
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]
from solve_sport_case0_bounded import (
    BEFORE, BEFORE_SHA, COUNT, EXE_SHA, PROBE_SHA, TGM, _settings, run,
)
from sport_case0_checkpoint import load, provenance
from tyres.reconstruction.qsa_automated import prepare_structural_test
from tyres.reconstruction.tgm_input import load_tgm


def main() -> None:
    with TemporaryDirectory() as directory:
        root = Path(directory)
        continuous, split = root / "continuous.json", root / "split.json"
        run(continuous, seconds=40, max_steps=8)
        run(split, seconds=40, max_steps=4)
        run(split, seconds=40, max_steps=8)
        a, b = (path.with_suffix(".checkpoint") for path in (continuous, split))
        for name in ("state.json.gz", "control.json"):
            first, second = (folder / name for folder in (a, b))
            decode = gzip.decompress if name.endswith(".gz") else lambda x: x
            if decode(first.read_bytes()) != decode(second.read_bytes()):
                raise AssertionError(f"Split trajectory differs: {name}")
        before = json.loads(BEFORE.read_text(encoding="utf-8"))
        model = load_tgm(TGM).require_valid()
        settings = _settings(before, before["total_mass"], model.axes)
        template = prepare_structural_test(model, settings, axisymmetric=True).state
        source = provenance(ROOT, BEFORE_SHA, PROBE_SHA, EXE_SHA)
        damaged = root / "damaged"
        shutil.copytree(a, damaged)
        payload = damaged / "state.json.gz"
        raw = bytearray(payload.read_bytes()); raw[-20] ^= 1; payload.write_bytes(raw)
        try:
            load(damaged, template, expected_source=source, count=COUNT)
        except ValueError as error:
            if "digest" not in str(error):
                raise
        else:
            raise AssertionError("Corrupt payload accepted")
        control_damaged = root / "control_damaged"
        shutil.copytree(a, control_damaged)
        control_path = control_damaged / "control.json"
        control_raw = bytearray(control_path.read_bytes()); control_raw[-2] ^= 1
        control_path.write_bytes(control_raw)
        try:
            load(control_damaged, template, expected_source=source, count=COUNT)
        except ValueError as error:
            if "digest" not in str(error):
                raise
        else:
            raise AssertionError("Corrupt control accepted")
        shutil.copytree(a, root / "wrong_source")
        try:
            load(root / "wrong_source", template,
                 expected_source={**source, "tgm": "0" * 64}, count=COUNT)
        except ValueError as error:
            if "provenance" not in str(error):
                raise
        else:
            raise AssertionError("Wrong source accepted")
        print("Sport225 case-0 split/resume bit exact at 8 steps; payload, control and provenance tampering rejected")


if __name__ == "__main__":
    main()
