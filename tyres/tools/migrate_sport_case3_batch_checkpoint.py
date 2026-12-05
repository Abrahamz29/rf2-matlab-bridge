"""Copy a validated per-cell Case-3 checkpoint into wholemesh provenance.

No numerical step occurs. The original checkpoint is read-only and retained.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]

from capture_source_sport_case2_entry import sha  # noqa: E402
from solve_sport_case3_bounded import _start as old_start, ENTRY, FIRSTSTEP, COUNT  # noqa: E402
from solve_sport_case3_batch_bounded import _start as batch_start  # noqa: E402
from sport_case3_checkpoint import load as old_load  # noqa: E402
from sport_case3_batch_checkpoint import load as batch_load, save as batch_save  # noqa: E402


def migrate(parent: Path, out: Path, report_path: Path) -> dict:
    if out.exists() or report_path.exists():
        raise FileExistsError('Fresh migration checkpoint and report required')
    before, old_prepared, _, _, _, _, old_source, _ = old_start(
        ENTRY, FIRSTSTEP, 'compiled')
    state, contact, history, steps, display, rows = old_load(
        parent, old_prepared.state, expected_source=old_source, count=COUNT)
    before_batch, new_prepared, _, _, _, _, new_source, _ = batch_start(
        ENTRY, FIRSTSTEP, parent)
    if before_batch != before or new_prepared.state != old_prepared.state:
        raise ValueError('Prepared Case-3 template changed at migration')
    batch_save(out, state, new_prepared.state, contact, history, steps,
               display, rows, source=new_source, count=COUNT)
    restored = batch_load(out, new_prepared.state,
                          expected_source=new_source, count=COUNT)
    if restored != (state, contact, history, steps, display, rows):
        raise ValueError('Wholemesh migration state/control readback differs')
    report = dict(schema=1, kind='sport225_case3_wholemesh_checkpoint_migration',
                  parent_checkpoint_manifest_sha256=sha(parent / 'manifest.json'),
                  migrated_checkpoint_manifest_sha256=sha(out / 'manifest.json'),
                  migration_script_sha256=sha(Path(__file__)),
                  steps=steps, global_scheduler_counter=history.counter,
                  display_counter=display, source_state_exact=True,
                  source_contact_history_exact=True,
                  integration_steps_performed=0,
                  scope='Read-only parent checkpoint copied into separately hash-bound wholemesh continuation lineage')
    report_path.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--parent', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    report = migrate(args.parent, args.out, args.report)
    print(json.dumps({key: report[key] for key in (
        'steps', 'global_scheduler_counter', 'source_state_exact')}))


if __name__ == '__main__':
    main()
