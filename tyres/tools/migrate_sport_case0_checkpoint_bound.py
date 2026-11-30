"""One-time provenance-safe migration of the corrected step-12000 checkpoint.

The only accepted source change is the checkpoint's step upper bound. The
old manifest, state, controls and all other source hashes are verified before
a fresh checkpoint is written. The source folder is retained unchanged.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tyres.reconstruction.qsa_automated import prepare_structural_test
from tyres.reconstruction.tgm_input import load_tgm
from tyres.tools.predict_sport_case0_first4 import _settings, COUNT
from tyres.tools.solve_sport_case0_bounded import (
    BEFORE, BEFORE_SHA, EXE_SHA, PROBE_SHA, ROOT, TGM,
)
from tyres.tools.sport_case0_checkpoint import (
    load, provenance, save,
)

OLD_CHECKPOINT_SOURCE_SHA = "a30eadc8d69b480805f0b576eb2bb1d7bb5d7d5917e7ddb219d8127d479f58d0"
CHECKPOINT_SOURCE_PATH = "tyres/tools/sport_case0_checkpoint.py"


def migrate(source: Path, destination: Path) -> int:
    if destination.exists():
        raise FileExistsError(destination)
    manifest = json.loads((source / "manifest.json").read_text(encoding="utf-8"))
    current = provenance(ROOT, BEFORE_SHA, PROBE_SHA, EXE_SHA)
    historical = json.loads(json.dumps(current))
    historical["source_files"][CHECKPOINT_SOURCE_PATH] = OLD_CHECKPOINT_SOURCE_SHA
    if manifest.get("provenance") != historical:
        raise ValueError("Historical provenance differs beyond checkpoint bound")
    before = json.loads(BEFORE.read_text(encoding="utf-8"))
    model = load_tgm(TGM).require_valid()
    settings = _settings(before, before["total_mass"], model.axes)
    template = prepare_structural_test(model, settings, axisymmetric=True).state
    state, contact, history, steps, display_counter, rows = load(
        source, template, expected_source=historical, count=COUNT,
    )
    if steps != 12000:
        raise ValueError("Only corrected step-12000 source state accepted")
    save(destination, state, template, contact, history, steps,
         display_counter, rows, source=current, count=COUNT)
    # Read back the new checkpoint before claiming the migration succeeded.
    replay = load(destination, template, expected_source=current, count=COUNT)
    if replay[3] != steps or replay[4] != display_counter:
        raise ValueError("Migrated checkpoint readback differs")
    return steps


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    print(f"migrated corrected Case-0 step {migrate(args.source, args.destination)}")


if __name__ == "__main__":
    main()
