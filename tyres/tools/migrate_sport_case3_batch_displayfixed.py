"""Migrate one immutable Case-3 batch checkpoint to native display policy."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]

from capture_source_sport_case2_entry import sha
from solve_sport_case3_batch_bounded import _start as batch_start
from solve_sport_case3_batch_displayfixed import _start as fixed_start
from solve_sport_case3_batch_displayfixed import COUNT, ENTRY, FIRSTSTEP
from sport_case3_batch_checkpoint import load as load_batch
from sport_case3_batch_displayfixed_checkpoint import load as load_fixed, save


def migrate(out: Path, *, source: Path, parent: Path) -> dict:
    if out.exists():
        raise FileExistsError('Fresh corrected Case-3 checkpoint required')
    native_dir = ROOT / 'tyres/output/reconstruction/sport225-case3-boundary-success-20261205-run1'
    comparison_path = ROOT / 'tyres/output/reconstruction/sport225-case3-firstdisplay-source-comparison-20261205.json'
    native = json.loads((native_dir / 'observation.json').read_text())
    comparison = json.loads(comparison_path.read_text())
    scheduled = comparison['rows'][1]
    if (native['case3_completed_steps'] != 12400 or
            native['first_display_getters'].__len__() != 2 or
            comparison['native_manifest_sha256'] != sha(native_dir / 'manifest.json') or
            scheduled['native_display'] != 101 or
            scheduled['source_display'] != 102 or
            any(row['bitwise_equal_rows'] != COUNT
                for row in scheduled['vectors'].values()) or
            scheduled['mass']['exact'] != COUNT or
            scheduled['contact']['exact'] != COUNT or
            scheduled['metric_difference_n'] != 0. or
            any(value != 0 for value in scheduled['scheduler_differences'].values())):
        raise ValueError('Native Case-3 display correction evidence changed')
    _, prepared, _, _, _, _, batch_prov, _ = batch_start(
        ENTRY, FIRSTSTEP, parent)
    state, contact, history, steps, old_display, rows = load_batch(
        source, prepared.state, expected_source=batch_prov, count=COUNT)
    _, _, _, _, _, _, fixed_prov, _ = fixed_start(
        ENTRY, FIRSTSTEP, parent, source)
    if (steps < 100 or steps % 100 != 0 and steps <= 100 or
            old_display != 101 + steps // 100 or
            history.counter != 98000 + steps):
        raise ValueError('Unexpected old Case-3 display checkpoint')
    save(out, state, prepared.state, contact, history, steps, 101, rows,
         source=fixed_prov, count=COUNT)
    restored = load_fixed(out, prepared.state, expected_source=fixed_prov,
                          count=COUNT)
    if (restored[0] != state or restored[1] != contact or
            restored[2] != history or restored[3:] != (steps, 101, rows)):
        raise ValueError('Corrected checkpoint changes physical state or controller')
    return {'steps': steps, 'old_display': old_display, 'new_display': 101,
            'old_manifest_sha256': sha(source / 'manifest.json'),
            'new_manifest_sha256': sha(out / 'manifest.json'),
            'native_manifest_sha256': sha(native_dir / 'manifest.json'),
            'firstdisplay_comparison_sha256': sha(comparison_path),
            'physical_state_and_controller_exact': True}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--parent', type=Path, required=True)
    args = parser.parse_args()
    result = migrate(args.out, source=args.source, parent=args.parent)
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
