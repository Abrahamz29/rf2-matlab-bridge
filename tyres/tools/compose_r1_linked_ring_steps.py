"""Carry generated ring state through four source prefix/coupling/frame steps.

Each source force phase still uses its explicitly captured dynamic contact
entry; this is a connected rigid-state calculation, not a closed tyre scene.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]
from compare_r1_linked_precontact import replay_step as prepare_step
from compare_r1_linked_ring_coupling import replay_step as finish_step
from compare_r1_linked_wear_force_steps import compare as force_steps
from compare_r1_initial_ring_constants import compare as initial_ring_constants
from tyres.reconstruction.runtime_ring_coupling import CoupledBody


def compose(folder: Path, *, return_prepared: bool = False):
    force_report, forces = force_steps(folder, return_replays=True)
    initial = initial_ring_constants(folder)
    if initial['exact_scalars'] != initial['total_scalars'] or initial['runtime52_exact'] != 52:
        raise ValueError('Source constructor ring constants differ')
    constants = initial['source_constants']
    prior = None
    rows = []
    prepared_inputs = {}
    for step, force in sorted(forces.items()):
        prepared, lookup, prefix = prepare_step(folder, step, incoming_state=prior)
        prepared_inputs[step] = (prepared.state, lookup['node7'], prefix['query'][2],
                                 lookup['runtime52'], prefix['query'][1])
        ring = CoupledBody(position=prepared.state.position,
                           velocity=prepared.state.velocity,
                           orientation=prepared.state.orientation,
                           angular_velocity=prepared.state.angular_velocity,
                           force=force['force'], torque=force['torque'])
        coupling, frame, finish = finish_step(
            folder, step, incoming_ring=ring,
            incoming_rigid_state=prepared.state,
            incoming_coefficients=lookup['runtime52'][12:24],
            incoming_stiffness=constants['stiffness'],
            incoming_damping=constants['damping'])
        if (prefix['exact_scalars'] != prefix['total_scalars'] or
                prefix['source_runtime52_exact'] != 52 or
                any(not x['bitwise_equal']
                    for phase in ('coupling_fields', 'frame_fields')
                    for x in finish[phase].values())):
            raise ValueError(f'Source rigid-state composition diverges at step {step}')
        rows.append(dict(step=step,
                         previous_source_frame_passed_to_prefix=prior is not None,
                         prefix_exact=prefix['exact_scalars'],
                         prefix_scalars=prefix['total_scalars'],
                         runtime52_exact=prefix['source_runtime52_exact'],
                         coupling_exact=sum(v['bitwise_equal'] for v in
                                             finish['coupling_fields'].values()),
                         coupling_scalars=len(finish['coupling_fields']),
                         frame_exact=sum(v['bitwise_equal'] for v in
                                          finish['frame_fields'].values()),
                         frame_scalars=len(finish['frame_fields']),
                         source_force=force['force'], source_torque=force['torque'],
                         source_ring_state=asdict(frame.state),
                         source_coupling_power_w=coupling.damping_power))
        prior = frame.state
    report = dict(capture=str(folder), rows=rows,
                source_initial_ring_constants=initial,
                source_ring_carryover_steps=sum(r['previous_source_frame_passed_to_prefix']
                                                for r in rows),
                force_report=force_report,
                remaining_inputs='First ring state; per-step native contact/sector/gas/'
                                 'cache inputs for source force; hub and sector mass moments. '
                                 'Ring mass and initial '
                                 'spring/damper values are source-produced. Generated ring state '
                                 'is carried through prefix/coupling/frame, but force '
                                 'entries are not yet replaced with a generated full scene.',
                source_only=False)
    return (report, prepared_inputs) if return_prepared else report


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('capture', type=Path)
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error('Choose a fresh report path')
    report = compose(a.capture)
    a.out.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    print(json.dumps([dict(step=r['step'], prefix=r['prefix_exact'],
                           coupling=r['coupling_exact'], frame=r['frame_exact'],
                           source_carryover=r['previous_source_frame_passed_to_prefix'])
                      for r in report['rows']], indent=2))
