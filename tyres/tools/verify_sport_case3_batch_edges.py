"""Exercise empty color groups and mirrored tetrahedra in wholemesh batch."""
from __future__ import annotations

from dataclasses import replace
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]

from solve_sport_case3_bounded import _start, ENTRY, FIRSTSTEP  # noqa: E402
from tyres.reconstruction.native_bulk import NativeHexForce  # noqa: E402
from tyres.reconstruction.native_bulk_batch import NativeBulkBatch  # noqa: E402
from tyres.reconstruction.native_sse import load_rsqrtss  # noqa: E402
from tyres.reconstruction.qsa_bulk import update_hex_rotations  # noqa: E402


def equal(a, b) -> bool:
    return all(struct.pack('<d', x) == struct.pack('<d', y)
               for row_a, row_b in zip(a, b, strict=True)
               for x, y in zip(row_a, row_b, strict=True))


def run() -> dict:
    _, prepared, _, state, _, _, _, _ = _start(ENTRY, FIRSTSTEP, 'compiled')
    bulk = NativeHexForce(ROOT / 'tyres/output/reconstruction/native/rf2_bulk.dll')
    batch = NativeBulkBatch(ROOT / 'tyres/output/reconstruction/native/rf2_bulk_batch.dll')
    rsqrtss = load_rsqrtss(ROOT / 'tyres/output/reconstruction/native/rf2_sse.dll')
    # A two-cell mesh with empty color groups 1..3 and 5..7.
    groups = tuple((state.bulk_groups[color][0],) if color in (0, 4) else ()
                   for color in range(8))
    initial = ((0.0, 0.0, 0.0),) * len(state.positions)
    expected = list(initial)
    stages = {}
    expected_groups = []
    for color, group in enumerate(groups):
        updated = []
        for cell in group:
            positions = tuple(state.positions[i] for i in cell.nodes)
            records = update_hex_rotations(positions, cell.tetra_records,
                                           rsqrtss=rsqrtss)
            forces = bulk(positions, cell.reference_positions,
                          cell.thermal_scale, records,
                          [expected[i] for i in cell.nodes])
            for node, force in zip(cell.nodes, forces):
                expected[node] = force
            updated.append(replace(cell, tetra_records=records))
        expected_groups.append(tuple(updated))
        stages[f'bulk_color_{color}'] = tuple(expected)
    actual, actual_groups, actual_stages = batch(
        state.positions, initial, groups, refresh_rotations=True,
        capture_stages=True)
    group_rotations_exact = all(
        all(struct.pack('<d', a) == struct.pack('<d', b)
            for ra, rb in zip(ca.tetra_records, cb.tetra_records)
            for a, b in zip(ra.rotation, rb.rotation))
        for ga, gb in zip(expected_groups, actual_groups)
        for ca, cb in zip(ga, gb))
    stage_exact = {name: equal(value, actual_stages[name])
                   for name, value in stages.items()}
    # Create an inverted tetra by swapping positions of two source cell nodes;
    # the Python hardware-RSQRTSS path signals the branch through its callback.
    cell = groups[0][0]
    positions = list(state.positions)
    i, j = cell.nodes[:2]
    positions[i], positions[j] = positions[j], positions[i]
    calls = 0
    def tracing_rsqrtss(value):
        nonlocal calls
        calls += 1
        return rsqrtss(value)
    candidate = tuple(positions[k] for k in cell.nodes)
    mirrored = update_hex_rotations(candidate, cell.tetra_records,
                                    rsqrtss=tracing_rsqrtss)
    mirror_groups = ((cell,),) + ((),) * 7
    mirror_forces, mirror_updated, _ = batch(
        tuple(positions), initial, mirror_groups, refresh_rotations=True,
        capture_stages=False)
    mirror_expected = list(initial)
    result = bulk(candidate, cell.reference_positions, cell.thermal_scale,
                  mirrored, [initial[k] for k in cell.nodes])
    for node, force in zip(cell.nodes, result):
        mirror_expected[node] = force
    mirror_rotation_exact = all(
        struct.pack('<d', a) == struct.pack('<d', b)
        for ra, rb in zip(mirrored, mirror_updated[0][0].tetra_records)
        for a, b in zip(ra.rotation, rb.rotation))
    return {'empty_color_groups': [color for color, group in enumerate(groups)
                                  if not group],
            'two_cell_forces_bitwise_equal': equal(expected, actual),
            'two_cell_rotations_bitwise_equal': group_rotations_exact,
            'color_snapshots_bitwise_equal': stage_exact,
            'mirror_branch_rsqrtss_calls': calls,
            'mirror_forces_bitwise_equal': equal(mirror_expected, mirror_forces),
            'mirror_rotations_bitwise_equal': mirror_rotation_exact}


if __name__ == '__main__':
    result = run()
    out = ROOT / 'tyres/output/reconstruction/sport225-case3-batch-edge-verification-20261205.json'
    if out.exists():
        raise FileExistsError(out)
    out.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))
