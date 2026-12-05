"""Compare a persistent C workspace with the retained legacy C block.

Uses a provenance-checked real Sport225 checkpoint. Timings cover raw C calls,
excluding creation, view/byte comparisons and Python checkpoint conversion.
"""
from __future__ import annotations

import argparse
import ctypes as ct
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import statistics
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tyres.reconstruction.qsa_fast_backend import FastQsaBackend, _array, _vectors
from tyres.reconstruction.qsa_fast_patch_block_v7 import FastPatchBlockV7
from tyres.reconstruction.qsa_feedback import feedback_prepare
from tyres.reconstruction.qsa_initial_forces import selection_descriptor
from tyres.reconstruction.qsa_convergence import native_total_mass
from tyres.reconstruction.qsa_geometry import geometry_from_tgm
from tyres.reconstruction.qsa_patch_source_setup import prepare_patch_source_test
from tyres.reconstruction.native_bulk_batch import NativeBulkBatch
from tyres.reconstruction.native_qsa_stages import NativeQsaStages
from tyres.reconstruction.tgm_input import load_tgm
from tyres.tools.patch_contact_checkpoint import load
from tyres.tools.solve_patch_contact_bounded import _records
from tyres.tools.solve_patch_contact_fast_bounded import _raw_inputs

DP, UP = ct.POINTER(ct.c_double), ct.POINTER(ct.c_uint32)


class Config(ct.Structure):
    _fields_ = [('N', ct.c_int), ('L', ct.c_int), ('S', ct.c_int),
        ('m', DP), ('g', DP), ('cutoff', ct.c_double), ('edge', ct.c_uint32),
        ('fraction', ct.c_double), ('loads', ct.c_double * 10),
        ('cell_count', ct.c_uint32), ('indices', UP), ('reference', DP),
        ('scales', DP), ('maps', DP), ('ends', UP), ('links', DP),
        ('anchor_targets', DP), ('anchor_k', DP), ('plane_k', DP),
        ('normal', ct.c_double * 3), ('plane_offset', ct.c_double),
        ('inner_pressure', ct.c_double), ('outer_pressure', ct.c_double),
        ('step_factor', ct.c_double), ('time_scale', ct.c_double),
        ('threshold', ct.c_double), ('stagnant_limit', ct.c_int),
        ('getters_per_block', ct.c_int)]


class Initial(ct.Structure):
    _fields_ = [('steps', ct.c_int), ('step_counter', ct.c_uint32),
        ('history_counter', ct.c_uint32), ('stagnant_samples', ct.c_uint32),
        ('previous_mean', ct.c_double), ('previous_previous_mean', ct.c_double),
        ('reference_mean', ct.c_double), ('ramp', ct.c_double), ('damping', ct.c_double)]


class View(ct.Structure):
    _fields_ = [('count', ct.c_int), ('cell_count', ct.c_uint32),
        ('positions', DP), ('velocities', DP), ('forces', DP), ('contact', DP),
        ('records', DP), ('control', ct.c_double * 2), ('history', ct.c_double * 5),
        ('metric', ct.c_double * 5), ('status', ct.c_int * 6), ('error', ct.c_int)]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_fixture(args):
    report = json.loads(args.report.read_text())
    provenance = report['provenance']
    for path, digest in provenance['source_files'].items():
        if sha(ROOT / path) != digest:
            raise ValueError(f'Checkpoint source mismatch: {path}')
    native = ROOT / 'tyres/output/reconstruction/native'
    for name, digest in provenance['binary_sha256'].items():
        if sha(native / name) != digest:
            raise ValueError(f'Checkpoint binary mismatch: {name}')
    for name in ('tgm', 'grid', 'controls', 'history'):
        if sha(getattr(args, name)) != provenance[name + '_sha256']:
            raise ValueError(f'Checkpoint {name} mismatch')
    model = load_tgm(args.tgm).require_valid()
    axes = tuple(model.axes[key] for key in ('GaugePressure', 'CarcassTemperature', 'RotationSquared'))
    records, _ = _records(args.grid, counts=tuple(map(len, axes)), nodes=len(geometry_from_tgm(model)))
    base, _ = _raw_inputs(args.controls, args.history)
    prepared, settings, _ = prepare_patch_source_test(model, base,
        structural_records=records, case=report['case'], test=report['test'], normal=(0., 1., 0.))
    state, contact, history, steps = load(args.checkpoint, prepared.state, expected_provenance=provenance)
    if steps != report['steps']:
        raise ValueError('Checkpoint step mismatch')
    inputs = {**prepared.assembly_inputs,
        'stage_kernel': NativeQsaStages(native / 'rf2_qsa_stages.dll'),
        'bulk_batch_kernel': NativeBulkBatch(native / 'rf2_bulk_batch.dll')}
    fast = FastQsaBackend(native / 'rf2_qsa_fast.dll', state=state, assembly_inputs=inputs)
    legacy = FastPatchBlockV7(fast=fast, block_dll=native / 'rf2_qsa_fast_block_v4.dll').function
    feedback = feedback_prepare(state.positions, state.velocities, fast.masses,
        fast.geometry_y, layers=fast.L, sections=fast.S, target_x=0., target_z=0.,
        patch_force=state.patch_force, width_parameter=state.width_parameter,
        plane_offset=state.plane_offset)
    selection = selection_descriptor(fast.geometry_y, feedback.width_parameter)
    packed = fast.packed
    cfg = Config(fast.N, fast.L, fast.S, fast.mass_array, fast.geometry_array,
        selection.radial_cutoff, selection.edge, selection.edge_fraction,
        (ct.c_double * 10)(inputs.get('angular_speed', 0.), inputs.get('rotational_blend', 0.),
            *state.patch_force, *inputs.get('selected_force', (0., 0., 0.)),
            *inputs.get('selected_torque', (0., 0., 0.))), len(packed.cells),
        packed.indices, packed.reference, packed.scales, packed.maps, packed.ends,
        fast.links, fast.targets, fast.anchor_array, fast.plane_array,
        (ct.c_double * 3)(*fast.normal), state.plane_offset, prepared.gas.pressure_pa,
        inputs['outer_pressure'], settings['step_factor'], settings['time_scale_s'],
        (native_total_mass(state.masses) + 8.) * .001,
        round(max(0., 1. - settings['step_factor']) * 1000.), report['getters_per_block'])
    initial = Initial(steps, state.step_counter, history.counter, history.stagnant_samples,
        history.previous_mean, history.previous_previous_mean, history.reference_mean, state.ramp, state.damping)
    arrays = tuple(_vectors(x) for x in (state.positions, state.velocities, state.forces))
    context = dict(state=state, contact=contact, history=history, inputs=inputs,
                   settings=settings, gas=prepared.gas, native=native)
    return cfg, initial, (*arrays, _array(contact), packed.records), legacy, fast, context


def bind(dll):
    manifest = json.loads(dll.with_suffix('.build.json').read_text())
    if sha(dll) != manifest['output_sha256']:
        raise ValueError('Workspace DLL mismatch')
    for name, digest in manifest['sources'].items():
        if sha(ROOT / 'tyres/tools/native' / name) != digest:
            raise ValueError(f'Workspace source mismatch: {name}')
    lib = ct.CDLL(str(dll.resolve()))
    lib.rf2_patch_create.argtypes = [ct.POINTER(Config), ct.POINTER(Initial), *([DP] * 5), ct.POINTER(ct.c_void_p)]
    lib.rf2_patch_create.restype = ct.c_int
    lib.rf2_patch_advance.argtypes = [ct.c_void_p, ct.c_int]
    lib.rf2_patch_advance.restype = ct.c_int
    lib.rf2_patch_get_view.argtypes = [ct.c_void_p, ct.POINTER(View)]
    lib.rf2_patch_get_view.restype = ct.c_int
    lib.rf2_patch_destroy.argtypes = [ct.c_void_p]
    lib.rf2_patch_destroy.restype = None
    return lib


def raw(pointer, n):
    return ct.string_at(pointer, n * 8)


def trial(lib, cfg, initial, arrays, legacy, chunks, resident_first=False):
    handle = ct.c_void_p()
    if lib.rf2_patch_create(ct.byref(cfg), ct.byref(initial), *arrays, ct.byref(handle)):
        raise ValueError('Workspace creation failed')
    count = cfg.N * cfg.L * cfg.S
    p, v, f = (ct.cast(array, DP) for array in arrays[:3])
    records = (ct.c_double * (cfg.cell_count * 230)).from_buffer_copy(bytes(arrays[4]))
    seed = Initial.from_buffer_copy(initial)
    rows, totals = [], [0., 0.]
    try:
        for delta in chunks:
            out_p, out_v, out_f = ((ct.c_double * (count * 3))() for _ in range(3))
            out_contact = (ct.c_double * count)()
            control, history, metric, status = (ct.c_double * 2)(), (ct.c_double * 5)(), (ct.c_double * 5)(), (ct.c_int * 6)()
            def old_call():
                return legacy(cfg.N,cfg.L,cfg.S,cfg.m,cfg.g,cfg.cutoff,cfg.edge,cfg.fraction,
                    cfg.loads,cfg.cell_count,cfg.indices,cfg.reference,cfg.scales,records,
                    cfg.maps,cfg.ends,cfg.links,cfg.anchor_targets,cfg.anchor_k,cfg.plane_k,
                    cfg.normal,cfg.plane_offset,cfg.inner_pressure,cfg.outer_pressure,
                    cfg.step_factor,cfg.time_scale,cfg.threshold,cfg.stagnant_limit,
                    seed.steps % 100,delta,seed.step_counter,seed.history_counter,
                    seed.previous_mean,seed.previous_previous_mean,seed.reference_mean,
                    seed.stagnant_samples,seed.ramp,seed.damping,cfg.getters_per_block,
                    p,v,f,out_p,out_v,out_f,out_contact,control,history,metric,status)
            calls = [(0, old_call), (1, lambda: lib.rf2_patch_advance(handle, delta))]
            for index, call in reversed(calls) if resident_first else calls:
                start = perf_counter()
                error = call()
                totals[index] += perf_counter() - start
                if error:
                    raise ValueError(f'Backend {index} failed: {error}')
            view = View()
            if lib.rf2_patch_get_view(handle, ct.byref(view)):
                raise ValueError('View failed')
            status[0] += seed.steps - seed.steps % 100
            pairs = [('positions', view.positions, out_p, count * 3),
                ('velocities', view.velocities, out_v, count * 3),
                ('forces', view.forces, out_f, count * 3),
                ('contact', view.contact, out_contact, count),
                ('records', view.records, records, cfg.cell_count * 230)]
            mismatch = [name for name, a, b, n in pairs if raw(a, n) != raw(b, n)]
            mismatch += [name for name, a, b in [('control', view.control, control),
                ('history', view.history, history), ('metric', view.metric, metric),
                ('status', view.status, status)] if bytes(a) != bytes(b)]
            if mismatch:
                raise AssertionError(f'At {status[0]}: {mismatch}')
            rows.append({'steps': status[0], 'delta': delta, 'exact': True,
                         'getters': status[3], 'refreshes': status[5], 'complete': bool(status[1])})
            seed = Initial(status[0], status[4] & 0xffffffff, int(history[0]), int(history[4]),
                           history[1], history[2], history[3], control[0], control[1])
            p, v, f = out_p, out_v, out_f
            if status[1]:
                if lib.rf2_patch_advance(handle, 1) != -304:
                    raise AssertionError('Converged workspace accepted more steps')
                break
        return {'checks': rows, 'legacy_c_s': totals[0], 'workspace_c_s': totals[1],
                'raw_c_speedup': totals[0] / totals[1]}
    finally:
        lib.rf2_patch_destroy(handle)


def wrapper_benchmark(lib, cfg, initial, arrays, fast, context):
    """One 500-step job: existing Python block transitions vs resident C state."""
    handle = ct.c_void_p()
    if lib.rf2_patch_create(ct.byref(cfg), ct.byref(initial), *arrays, ct.byref(handle)):
        raise ValueError('Workspace creation failed')
    wrapper = FastPatchBlockV7(fast=fast, block_dll=context['native']/'rf2_qsa_fast_block_v4.dll')
    state, contact, history, steps = context['state'], context['contact'], context['history'], initial.steps
    try:
        started = perf_counter()
        result = None
        for _ in range(5):
            result = wrapper.advance(state, contact, history, assembly_inputs=context['inputs'],
                gas=context['gas'], step_factor=context['settings']['step_factor'],
                time_scale_s=context['settings']['time_scale_s'],
                goal_load_n=context['settings']['goal_load_n'], steps_done=steps,
                step_limit=steps+100, getters_per_block=cfg.getters_per_block)
            state, contact, history, steps = result.state, result.contact, result.history, result.steps
            if result.stopped == 'converged_block':
                break
        wrapper_s = perf_counter()-started
        started = perf_counter()
        view = View()
        for _ in range(5):
            if lib.rf2_patch_advance(handle,100):
                raise ValueError('Resident advance failed')
            lib.rf2_patch_get_view(handle,ct.byref(view))
            if view.status[1]:
                break
        # Materialize final output once; no intermediate dynamic conversion.
        snapshot = {name:raw(getattr(view,name),n) for name,n in (
            ('positions',view.count*3),('velocities',view.count*3),
            ('forces',view.count*3),('contact',view.count),('records',view.cell_count*230))}
        resident_s = perf_counter()-started
        expected = dict(positions=bytes(_vectors(state.positions)),
            velocities=bytes(_vectors(state.velocities)),forces=bytes(_vectors(state.forces)),
            contact=bytes(_array(contact)),records=bytes(fast.packed.records))
        if snapshot != expected or steps != view.status[0]:
            raise AssertionError('Wrapper/resident final state differs')
        return dict(steps=steps-initial.steps,all_dynamic_arrays_exact=True,
                    wrapper_s=wrapper_s,resident_job_s=resident_s,speedup=wrapper_s/resident_s,
                    scope='Single sequential comparison; initialization excluded; final resident arrays copied once, legacy Python state materialized every block.')
    finally:
        lib.rf2_patch_destroy(handle)


def lifecycle_checks(lib, cfg, initial, arrays):
    handles = [ct.c_void_p(),ct.c_void_p()]
    try:
        for handle in handles:
            assert lib.rf2_patch_create(ct.byref(cfg),ct.byref(initial),*arrays,ct.byref(handle)) == 0
        initial_view = View()
        lib.rf2_patch_get_view(handles[0],ct.byref(initial_view))
        saved = arrays[0][0]
        arrays[0][0] = saved + 1.
        assert initial_view.positions[0] == saved
        arrays[0][0] = saved
        saved_record = arrays[4][0]
        arrays[4][0] = saved_record + 1.
        assert initial_view.records[0] == saved_record
        arrays[4][0] = saved_record
        assert lib.rf2_patch_advance(handles[0],32) == 0
        assert lib.rf2_patch_advance(handles[1],100) == 0
        assert lib.rf2_patch_advance(handles[0],68) == 0
        a,b = View(),View()
        lib.rf2_patch_get_view(handles[0],ct.byref(a))
        lib.rf2_patch_get_view(handles[1],ct.byref(b))
        for field,n in (('positions',a.count*3),('velocities',a.count*3),
                        ('forces',a.count*3),('contact',a.count),('records',a.cell_count*230)):
            assert raw(getattr(a,field),n) == raw(getattr(b,field),n), field
        assert bytes(a.history) == bytes(b.history)
        assert bytes(a.control) == bytes(b.control)
        assert bytes(a.metric) == bytes(b.metric)
    finally:
        for handle in handles:
            lib.rf2_patch_destroy(handle)
    handle = ct.c_void_p()
    zeros = (ct.c_double * (cfg.N*cfg.L*cfg.S*3))()
    assert lib.rf2_patch_create(ct.byref(cfg),ct.byref(initial),zeros,*arrays[1:],ct.byref(handle)) == 0
    try:
        error = lib.rf2_patch_advance(handle,1)
        assert error < 0
        assert lib.rf2_patch_advance(handle,1) == error
        view = View()
        assert lib.rf2_patch_get_view(handle,ct.byref(view)) == 0
        assert view.error == error
    finally:
        lib.rf2_patch_destroy(handle)
    lib.rf2_patch_destroy(None)
    return {'copied_input_ownership':True,'interleaved_workspace_isolation':True,
            'split_vs_unsplit_physical_state_exact':True,'poisoned_workspace_error':error}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('report','checkpoint','tgm','grid','controls','history','dll','out'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--repeats', type=int, default=3)
    args = parser.parse_args()
    if args.out.exists() or args.repeats < 1:
        parser.error('Fresh output and positive repeats required')
    cfg, initial, arrays, legacy, keepalive, context = load_fixture(args)
    lib = bind(args.dll)
    rows = [trial(lib,cfg,initial,arrays,legacy,[32,1,67,100,100,100,100],i%2==1)
            for i in range(args.repeats)]
    terminal = Config.from_buffer_copy(cfg)
    terminal.threshold = 1e100  # Tests the actual 100-step completion branch, not physical convergence.
    terminal_result = trial(lib,terminal,initial,arrays,legacy,[32,68,100])
    handle = ct.c_void_p()
    bad = Config.from_buffer_copy(cfg)
    bad.N = 0
    assert lib.rf2_patch_create(ct.byref(bad),ct.byref(initial),*arrays,ct.byref(handle)) == -301
    assert not handle.value
    assert lib.rf2_patch_advance(None,100) == -303
    assert lib.rf2_patch_create(ct.byref(cfg),ct.byref(initial),*arrays,ct.byref(handle)) == 0
    try:
        before, after = View(), View()
        lib.rf2_patch_get_view(handle,ct.byref(before))
        before_positions = raw(before.positions,before.count*3)
        assert lib.rf2_patch_advance(handle,0) == -303
        assert lib.rf2_patch_advance(handle,101) == -303
        lib.rf2_patch_get_view(handle,ct.byref(after))
        assert bytes(before.status) == bytes(after.status)
        assert before_positions == raw(after.positions,after.count*3)
    finally:
        lib.rf2_patch_destroy(handle)
    lifecycle = lifecycle_checks(lib,cfg,initial,arrays)
    wrapper_result = wrapper_benchmark(lib,cfg,initial,arrays,keepalive,context)
    result = {'schema':1,'all_exact':True,'checkpoint':str(args.checkpoint),
        'checkpoint_manifest_sha256':sha(args.checkpoint/'manifest.json'),
        'workspace_dll_sha256':sha(args.dll),'repetitions':rows,
        'median_raw_c_speedup':statistics.median(r['raw_c_speedup'] for r in rows),
        'completion_branch':terminal_result,'invalid_input_checks_passed':True,
        'lifecycle_checks':lifecycle,
        'wrapper_job_comparison':wrapper_result,
        'scope':'Real retained checkpoint, source-to-source raw C parity; no complete native solve or MATLAB integration benchmark.'}
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))


if __name__ == '__main__':
    main()
