"""Carry one R1 contact pool through collision, sector, and force for four steps.

Rigid states come from the independently checked source ring loop. Side
thermal allocations and gas temperature are explicit prior native seeds until
the corresponding gas producer is linked into this composition.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]
from analyze_r1_linked_wear_motion import load
from compare_r1_linked_next_collision import replay_step as collide
from compose_r1_linked_ring_steps import compose as ring_steps
from replay_r1_linked_force_from_pool import replay_step as force_step
from replay_r1_linked_motion_gas import (initial_state as initial_gas_state,
                                         contact_load_from_force,
                                         replay_step as gas_step)
from replay_r1_linked_motion_sector import replay_step as sector_step


def compose(folder: Path) -> dict:
    folder = Path(folder)
    manifest = json.loads((folder / 'manifest.json').read_text())
    if manifest['motion']['runtime_steps'] != 4:
        raise ValueError('Pinned four-step R1 motion capture required')
    ring_report, prepared = ring_steps(folder, return_prepared=True)
    runtime, thread = manifest['runtime'], manifest['thread']
    previous_pool = previous_active = previous_cache = None
    gas_state = initial_gas_state(folder)
    side = None
    rows = []
    for step in range(1, 5):
        state, node7, omega_squared, runtime52, carcass_temperature = prepared[step]
        collision, collision_pool, active, _ = collide(
            folder, step, pool_bytes=previous_pool,
            active_pool_indices=previous_active,
            prepared_ring=state, node7=node7,
            rotation_squared=omega_squared)
        if collision['pool_exact_bytes'] != 133056 or not collision['active_list_exact']:
            raise ValueError(f'Source collision diverged at step {step}')
        if side is None:
            _, initial = load(folder, step, 'gas_enter', runtime, thread)
            side = {'left': initial['left'], 'right': initial['right']}
        thermal = None
        force_pool = collision_pool
        if step in (2, 4):
            thermal = sector_step(
                folder, step, incoming_collision_pool=collision_pool,
                incoming_regions={
                    'pool': previous_pool,
                    'left': side['left'],
                    'right': side['right']},
                incoming_gas_temperature=gas_state.temperature_k)
            force_pool = thermal['regions']['pool']
            side = {key: thermal['regions'][key] for key in ('left', 'right')}
            if not thermal['full_force_entry_pool_bitwise']:
                raise ValueError(f'Source sector-to-force pool diverged at step {step}')
        # Source lookup and rigid body are passed into force; static terrain
        # descriptors and non-ring runtime header fields remain scenario data.
        force, replay, previous_pool, previous_active, previous_cache = force_step(
            folder, step, pool_bytes=force_pool,
            active_pool_indices=active, incoming_rigid_state=state,
            runtime52=runtime52,
            incoming_runtime_header=None if thermal is None else thermal['header'],
            cache_allocation=None if step == 1 else previous_cache['allocation'],
            cache_active_count=None if step == 1 else previous_cache['active_count'])
        if (force['source_pool_exact_bytes'] != 133056 or
                force['source_force_errors'] != (0.0, 0.0, 0.0) or
                force['source_torque_errors'] != (0.0, 0.0, 0.0)):
            raise ValueError(f'Source force/full pool diverged at step {step}')
        contact_load = contact_load_from_force(replay)
        gas_result, gas_report = gas_step(
            folder, step, incoming_state=gas_state,
            incoming_temperature=(None if thermal is None else
                                  thermal['gas_temperature_k']),
            rotation_squared=omega_squared,
            carcass_temperature=carcass_temperature,
            contact_load_n=contact_load)
        if gas_report['exact_fields'] != 4:
            raise ValueError(f'Source gas state diverged at step {step}')
        gas_state = gas_result.state
        rows.append(dict(step=step,
                         collision_entry_exact=collision['native_entry_pool_exact_bytes'],
                         collision_output_exact=collision['pool_exact_bytes'],
                         collision_active_exact=collision['active_list_exact'],
                         thermal_force_entry_exact=(None if thermal is None else
                                                    thermal['full_force_entry_pool_bitwise']),
                         force_entry_header_exact=force['source_entry_header_exact_bytes'],
                         force_entry_exact=force['source_entry_pool_exact_bytes'],
                         force_output_exact=force['source_pool_exact_bytes'],
                         force_errors=force['source_force_errors'],
                         torque_errors=force['source_torque_errors'],
                         active_after_force=force['source_active_count'],
                         source_gas_fields_exact=gas_report['exact_fields'],
                         source_gas_state_carried=step > 1,
                         source_thermal_sides_carried=step > 1,
                         source_cache_carried=step > 1))
    return dict(capture=str(folder), rows=rows,
                ring_source_carry_steps=ring_report['source_ring_carryover_steps'],
                source_contact_pool_carried_steps=3,
                source_thermal_to_force_steps=2,
                native_dynamic_boundaries=(
                    'Initial contact pool and left/right thermal side allocations, '
                    'non-ring force runtime header fields, initial lazy friction '
                    'cache allocation. Rigid preparation is from the separately '
                    'checked source ring loop. Source gas and side regions are '
                    'carried through all four steps.'),
                source_only=False)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('capture', type=Path)
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error('Choose a fresh report path')
    report = compose(a.capture)
    a.out.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    print(json.dumps(report['rows'], indent=2))
