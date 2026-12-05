"""Carry complete source force pool/active output into next source collision."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compare_r1_linked_next_collision import replay_step as collision_step
from compose_r1_linked_force_pool import compare as force_pool


def compose(folder: Path, *, prepared_inputs: dict | None = None):
    folder = Path(folder)
    force_report, outputs = force_pool(folder)
    if (force_report['exact_pool_steps'] != force_report['total_steps'] or
            force_report['exact_active_steps'] != force_report['total_steps']):
        raise ValueError('Complete exact source force pool required')
    rows = []
    for step in range(2, force_report['total_steps'] + 1):
        pool, active = outputs[step - 1]
        prepared = (prepared_inputs or {}).get(step)
        kwargs = dict(pool_bytes=pool, active_pool_indices=active)
        if prepared is not None:
            ring, node7, rotation_squared = prepared
            kwargs.update(prepared_ring=ring, node7=node7,
                          rotation_squared=rotation_squared)
        report, _, _, _ = collision_step(folder, step, **kwargs)
        rows.append(report)
    return dict(capture=str(folder), rows=rows,
                source_force_pool_to_next_collision_entry_exact=
                    sum(x['native_entry_pool_exact_bytes'] == 133056 for x in rows),
                source_force_active_to_next_collision_entry_exact=
                    sum(x['native_entry_active_equal'] for x in rows),
                source_next_collision_pool_exact=
                    sum(x['pool_exact_bytes'] == x['pool_total_bytes'] for x in rows),
                transitions=len(rows),
                supplied_prepared_inputs=prepared_inputs is not None,
                boundary='Complete source force pool/active carry into next '
                         'collision; force entry dynamics per step still use '
                         'native sector-prepared input until source sector '
                         'states are supplied.')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('capture', type=Path)
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error('Choose a fresh report path')
    result = compose(a.capture)
    a.out.write_text(json.dumps(result, indent=2, allow_nan=False))
    print(json.dumps({key: result[key] for key in (
        'source_force_pool_to_next_collision_entry_exact',
        'source_force_active_to_next_collision_entry_exact',
        'source_next_collision_pool_exact', 'transitions')}, indent=2))
