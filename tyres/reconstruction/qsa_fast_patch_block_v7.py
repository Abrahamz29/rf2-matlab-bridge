"""Universal 60k Patch adapter for the unchanged resident C4 block.

The C block consumes start_steps only for its <=30000 guard, steps%100
boundary and returned count. Its physical rotation uses the separate
uint32 initial_step_counter, and adaptation uses history_counter. Passing
global_steps%100 preserves the C boundary phase; the returned local count
is translated back to the global count. C4 and all force/relax code stay
unchanged.
"""
from __future__ import annotations

import ctypes as ct
from dataclasses import replace
import hashlib
import json
import math
from pathlib import Path
from .qsa_native_inventory import matches_native_sources

from .qsa_automated import AdaptiveHistory
from .qsa_convergence import CompletionMetric, native_total_mass
from .qsa_fast_backend import FastQsaBackend, _array, _vectors, _unpack
from .qsa_feedback import feedback_prepare
from .qsa_initial_forces import selection_descriptor
from .qsa_patch_contact_solver import PatchContactProgress


class FastPatchBlockV7:
    def __init__(self, *, fast: FastQsaBackend, block_dll: Path):
        path = Path(block_dll).resolve()
        report = json.loads(path.with_suffix('.build.json').read_text())
        source = Path(__file__).resolve().parents[1] / 'tools/native'
        digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
        expected = {'rf2_qsa_fast_block_v4.c', 'rf2_qsa_fast_block_v3.c',
                    'rf2_qsa_fast.c',
                    'rf2_bulk_batch.c', 'rf2_bulk.c', 'rf2_qsa_stages.c'}
        if (set(report['sources']) != expected or
                report['output_sha256'] != digest(path) or
                not matches_native_sources(report['sources'], source, expected)):
            raise ValueError('Fast Patch block binary/source inventory mismatch')
        self.fast = fast
        self.library = ct.CDLL(str(path))
        ptr = ct.POINTER(ct.c_double)
        uint = ct.c_uint32
        uint_ptr = ct.POINTER(uint)
        int_ptr = ct.POINTER(ct.c_int)
        self.function = self.library.rf2_qsa_fast_patch_block_v3
        self.function.argtypes = [ct.c_int] * 3 + [ptr] * 2 + [ct.c_double,
            uint, ct.c_double, ptr, uint, uint_ptr] + [ptr] * 4 + [uint_ptr] + \
            [ptr] * 5 + [ct.c_double] * 6 + [ct.c_int] * 3 + [uint] * 2 + \
            [ct.c_double] * 3 + [uint] + [ct.c_double] * 2 + [ct.c_int] + \
            [ptr] * 10 + [int_ptr]
        self.function.restype = ct.c_int

    def advance(self, state, contact, history: AdaptiveHistory, *,
                assembly_inputs, gas, step_factor, time_scale_s, goal_load_n,
                steps_done, step_limit, getters_per_block=2):
        fast = self.fast
        inputs = fast.inputs
        if (assembly_inputs != inputs or not gas.fixed_pressure or
                goal_load_n > 0 or inputs.get('target_x', 0.) != 0. or
                inputs.get('target_z', 0.) != 0. or
                (state.width_parameter != -1. if
                    not any(value != 0. for value in state.patch_force)
                    else state.width_parameter > 0.) or
                state.masses != fast.masses or
                state.bulk_groups is not fast.packed.groups or
                type(steps_done) is not int or type(step_limit) is not int or
                not 0 <= steps_done < step_limit <= 60000 or
                step_limit - steps_done > 100 or
                state.step_counter != ((steps_done - 1) & 0xffffffff) or
                getters_per_block not in (0, 2)):
            raise ValueError('Fixed-control Patch block admission failed')
        if (not isinstance(history, AdaptiveHistory) or
                not 0 <= history.counter <= 0xffffffff or
                not 0 <= history.stagnant_samples <= 0xffffffff or
                len(contact) != fast.count or
                not all(math.isfinite(x) for x in (
                    step_factor, time_scale_s, state.ramp, state.damping,
                    state.plane_offset, *contact,
                    history.previous_mean, history.previous_previous_mean,
                    history.reference_mean))):
            raise ValueError('Finite Patch controller/history required')
        if step_factor < 0 or time_scale_s < 0:
            raise ValueError('Nonnegative timestep required')
        feedback = feedback_prepare(state.positions, state.velocities,
            fast.masses, fast.geometry_y, layers=fast.L, sections=fast.S,
            target_x=0., target_z=0., patch_force=state.patch_force,
            width_parameter=state.width_parameter,
            plane_offset=state.plane_offset, _validated=True)
        selection = selection_descriptor(fast.geometry_y,
                                         feedback.width_parameter)
        loads = (inputs.get('angular_speed', 0.), inputs.get('rotational_blend', 0.),
                 *state.patch_force, *inputs.get('selected_force', (0., 0., 0.)),
                 *inputs.get('selected_torque', (0., 0., 0.)))
        if len(loads) != 10 or not all(math.isfinite(x) for x in loads):
            raise ValueError('Finite complete external loads required')
        p, v, f = (_vectors(values) for values in
                   (state.positions, state.velocities, state.forces))
        if any(len(values) != 3 * fast.count or
               not all(math.isfinite(x) for x in values) for values in (p, v, f)):
            raise ValueError('Finite full dynamic state required')
        count = fast.count
        out_p, out_v, out_f = ((ct.c_double * (3 * count))() for _ in range(3))
        out_contact = (ct.c_double * count)()
        out_control, out_history, out_metric = (
            (ct.c_double * size)() for size in (2, 5, 5))
        out_status = (ct.c_int * 6)()
        total_mass = native_total_mass(state.masses)
        threshold = (total_mass + 8.0) * .001
        stagnant_limit = round(max(0., 1. - step_factor) * 1000.)
        if not -(1 << 31) <= stagnant_limit < (1 << 31):
            raise ValueError('Signed32 adaptive threshold required')
        packed = fast.packed
        local_start = steps_done % 100
        error = self.function(fast.N, fast.L, fast.S, fast.mass_array,
            fast.geometry_array, selection.radial_cutoff, selection.edge,
            selection.edge_fraction, _array(loads), len(packed.cells),
            packed.indices, packed.reference, packed.scales, packed.records,
            packed.maps, packed.ends, fast.links, fast.targets,
            fast.anchor_array, fast.plane_array, fast.normal_array,
            state.plane_offset, gas.pressure_pa, inputs['outer_pressure'],
            step_factor, time_scale_s, threshold, stagnant_limit,
            local_start, step_limit - steps_done, state.step_counter,
            history.counter, history.previous_mean,
            history.previous_previous_mean, history.reference_mean,
            history.stagnant_samples, state.ramp, state.damping,
            getters_per_block, p, v, f, out_p, out_v, out_f,
            out_contact, out_control, out_history, out_metric, out_status)
        if error:
            raise ValueError(f'Fast Patch block C error {error}')
        if not local_start < out_status[0] <= local_start + step_limit - steps_done:
            raise ValueError('Fast Patch block local/global step translation differs')
        global_steps = (steps_done - local_start) + out_status[0]
        groups = fast._groups(state.bulk_groups, bool(out_status[5]))
        updated = replace(state, positions=_unpack(out_p, count),
                          velocities=_unpack(out_v, count),
                          forces=_unpack(out_f, count), bulk_groups=groups,
                          ramp=out_control[0], damping=out_control[1],
                          patch_force=feedback.patch_force,
                          width_parameter=feedback.width_parameter,
                          step_counter=out_status[4] & 0xffffffff)
        updated_history = AdaptiveHistory(int(out_history[0]), out_history[1],
            out_history[2], out_history[3], int(out_history[4]))
        metric = None
        if out_status[2]:
            metric = CompletionMetric(out_metric[0], out_metric[0],
                out_metric[1], out_metric[2], out_metric[3], threshold,
                out_metric[4], bool(out_status[1]), count, False)
        return PatchContactProgress(updated, tuple(out_contact),
            updated_history, global_steps, metric,
            'converged_block' if out_status[1] else 'step_limit', out_status[3])
