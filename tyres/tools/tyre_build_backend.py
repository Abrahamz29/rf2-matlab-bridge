"""Fresh-source, bounded structural stage for MATLAB tyreBuild.

Transitional Python orchestration with ordered C force kernels. This does not
produce a runtime Brush model. Saved lookups and native solved states are never
inputs; explicit resume accepts only integrity-bound fresh-source checkpoints.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, replace
import hashlib
import json
import math
from pathlib import Path
import struct
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]
from tyres.reconstruction.tgm_input import AXIS_KEYS, load_tgm, strict_numbers
from tyres.reconstruction.qsa_source_init import initialize_source
from tyres.reconstruction.qsa_geometry import geometry_from_tgm
from tyres.reconstruction.qsa_air_volume import air_volume
from tyres.reconstruction.qsa_preparation import source_link_transition
from tyres.reconstruction.qsa_automated import AdaptiveHistory, adaptive_update
from tyres.reconstruction.qsa_convergence import completion_metric, native_total_mass
from tyres.reconstruction.qsa_axisymmetric import assemble_axisymmetric, axisymmetric_step
from tyres.reconstruction.qsa_bulk_topology import AxisymmetricBulkTopology
from tyres.reconstruction.qsa_structural_pipeline import StructuralPipeline
from tyres.reconstruction.qsa_display import update_axisymmetric_display
from tyres.reconstruction.qsa_compliance import structural_reduction_history, RingObservation
from tyres.reconstruction.qsa_calibration import calibrate
from tyres.reconstruction.qsa_source_state import prepare_source_state
from tyres.reconstruction.qsa_relaxation import force_residual
from tyres.reconstruction.native_bulk import NativeHexForce
from tyres.reconstruction.native_bulk_batch import NativeBulkBatch
from tyres.reconstruction.qsa_fast_backend import FastQsaBackend
from tyres.tools.tyre_build_checkpoint import admit, restore, settings_digest

# Evidence for the native constructor defaults below. The defaults are shared
# by the QSA model; the captured scenario is never loaded as an input tyre.
SCENARIO_SHA = 'fac2879eeb404f10d92098b3d707a7abe070a5df2b708f82249c248507577a3c'
NATIVE = ROOT / 'tyres/output/reconstruction/native'
AXISYMMETRIC_LIBRARY = NATIVE / 'rf2_qsa_axisymmetric_verified_78314f6c95de49f2a9c4209e4bc28ca7.dll'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def construction_sha(model):
    rows = [(s.name, [(a.key, a.raw_value) for a in s.assignments])
            for s in model.sections if s.name != 'LookupData']
    return hashlib.sha256(json.dumps(rows, separators=(',', ':')).encode()).hexdigest()


def _qsa_scalar(model, name, default=None):
    values = [field.raw_value for section in model.sections if section.name == 'QuasiStaticAnalysis'
              for field in section.assignments if field.key == name]
    if not values and default is not None:
        return default
    if len(values) != 1:
        raise ValueError(f'One QSA {name} assignment required')
    numbers = strict_numbers(values[0])
    if len(numbers) != 1:
        raise ValueError(f'One QSA {name} value required')
    return numbers[0]


def admit_source_model(model, *, patch_sweep=False):
    """Admit by QSA format and the active backend's mesh capabilities."""
    model.require_valid()
    pressure, temperature, speed_squared = (model.axes[name][0] for name in AXIS_KEYS)
    if pressure <= -101325. or temperature <= 0. or speed_squared < 0.:
        raise ValueError('QSA axes require positive absolute pressure and temperature and nonnegative squared speed')
    layers, sections = (_qsa_scalar(model, name) for name in ('NumLayers', 'NumSections'))
    if len(model.nodes) < 2 or not layers.is_integer() or layers < 2:
        raise ValueError('QSA bulk elements require at least two profile nodes and two mesh layers')
    if not sections.is_integer() or sections < (13 if patch_sweep else 4) or int(sections) % 2:
        requirement = 'at least 13' if patch_sweep else 'at least 4'
        raise ValueError(f'The native full-mesh solver requires an even NumSections of {requirement}')
    return model


def source_controls(model):
    """Derive constructor controls from the source TGM and native defaults."""
    ambient_temperature = 298.15
    ambient_pressure = 101325.
    step_factor = _qsa_scalar(model, 'UserDTMultiplier', 1.)
    rotational_blend = _qsa_scalar(model, 'CalcPointAccel', 0.)
    rim = _qsa_scalar(model, 'RimVolume', 0.)
    if step_factor <= 0. or rim < 0.:
        raise ValueError('QSA requires positive UserDTMultiplier and nonnegative RimVolume')
    source = initialize_source(model, temperature=ambient_temperature)
    geometry = geometry_from_tgm(model)
    volume = air_volume(source['positions'], tuple(g.inner[0] for g in geometry),
        section_count=source['sections'], layer_count=source['layers'], rim_volume=rim).volume
    if not math.isfinite(volume) or volume <= 0.:
        raise ValueError('Source cavity volume after subtracting RimVolume must be positive')
    transition = source_link_transition(model)
    base = dict(carcass_temperature_k=ambient_temperature,
        anchor_stiffness='source_ring_and_rim', plane_stiffness='source_tread',
        plane_normal=[0., 1., 0.], plane_offset=-2.,
        outer_pressure_pa=ambient_pressure,
        gas=dict(fixed_pressure=True,
            pressure_pa=ambient_pressure + 150000.,
            moles=volume * ambient_pressure / (ambient_temperature * 8.31447215),
            temperature_k=ambient_temperature, rim_volume=rim),
        compression_fraction=transition.compression_fraction,
        tension_fraction=transition.tension_fraction, transition_blend=transition.blend,
        target_x=0., target_z=0., angular_speed_rad_s=0., rotational_blend=rotational_blend,
        selected_force=[0., 0., 0.], selected_torque=[0., 0., 0.],
        reference_geometry=False, patch_force=[0., 0.], width_parameter=-1.,
        ramp=1., damping=.99, step_counter=0xffffffff, step_factor=step_factor,
        time_scale_s=7e-7, auto_damping=True, goal_load_n=-1.)
    return base, native_total_mass(source['masses'])


def prepare_case0_entry(prepared):
    """Apply the two initial force evaluations to the source state."""
    state = prepared.state
    magnitudes = prepared.plane_magnitudes
    for _ in range(2):
        assembly = assemble_axisymmetric(
            state.positions, state.velocities, state.masses,
            bulk_groups=state.bulk_groups, plane_offset=state.plane_offset,
            patch_force=state.patch_force, width_parameter=state.width_parameter,
            inner_pressure=prepared.gas.pressure_pa, refresh_rotations=False,
            capture_stages=False, existing_forces=state.forces,
            existing_plane_magnitudes=magnitudes, **prepared.assembly_inputs)
        state = replace(state, forces=assembly.forces, bulk_groups=assembly.bulk_groups)
        magnitudes = assembly.plane_magnitudes
    return state, magnitudes


def source_calibration(model, base):
    started = monotonic()
    controls = {k: base[k] for k in ('damping', 'carcass_temperature_k',
        'angular_speed_rad_s', 'plane_normal', 'plane_offset', 'ramp', 'time_scale_s')}
    controls.update(axisymmetric=False, fixed_pressure=True, pressure_pa=base['gas']['pressure_pa'])
    prepared_cache, fast_cache, inputs_cache = {}, {}, {}
    bulk = NativeBulkBatch(NATIVE / 'rf2_bulk_batch.dll')

    def prepared_for(current):
        key = current['carcass_temperature_k']
        if key not in prepared_cache:
            settings = {**base, **{k: current[k] for k in ('carcass_temperature_k',
                'angular_speed_rad_s', 'plane_normal', 'plane_offset')},
                'gas': {**base['gas'], 'fixed_pressure': current['fixed_pressure'],
                        'pressure_pa': current['pressure_pa']}}
            prepared_cache[key] = prepare_source_state(model, settings, axisymmetric=False)
        return prepared_cache[key]

    def prepare(current):
        state = prepared_for(current).state
        return replace(state, forces=((0., 0., 0.),) * len(state.positions),
            velocities=((0., 0., 0.),) * len(state.positions), ramp=current['ramp'],
            damping=current['damping'], plane_offset=current['plane_offset'], step_counter=0xffffffff)

    def backend(current, state):
        key = current['carcass_temperature_k']
        prepared = prepared_for(current)
        if key not in fast_cache:
            inputs_cache[key] = {**prepared.assembly_inputs, 'bulk_batch_kernel': bulk}
            fast_cache[key] = FastQsaBackend(NATIVE / 'rf2_qsa_fast.dll',
                state=state, assembly_inputs=inputs_cache[key])
        return fast_cache[key], prepared, inputs_cache[key]

    def evaluate(state, current, *, recalculate):
        if recalculate:
            fast, prepared, inputs = backend(current, state)
            state, _, _ = fast.observe(state, assembly_inputs=inputs, gas=prepared.gas)
        return state, force_residual(state.forces)

    def advance(state, current):
        fast, prepared, inputs = backend(current, state)
        state = fast.step(state, assembly_inputs=inputs, gas=prepared.gas,
            step_factor=base['step_factor'], time_scale=current['time_scale_s'],
            auto_damping=True, goal_load=base['goal_load_n']).state
        return state, {**current, 'ramp': state.ramp, 'damping': state.damping,
                       'plane_offset': state.plane_offset}

    result = calibrate(controls, tuple(g.outer for g in geometry_from_tgm(model)),
        prepare=prepare, evaluate=evaluate, advance=advance)
    return dict(timeScaleSeconds=result.timestep, trials=[asdict(t) for t in result.trials],
                elapsedSeconds=monotonic() - started)


def vectors_sha(values):
    return hashlib.sha256(b''.join(struct.pack('<3d', *row) for row in values)).hexdigest()


def build_provenance(axisymmetric_engine='python', axisymmetric_library=None, full_structural_engine='step'):
    from sport_case0_calibration_provenance import inventory
    physics = inventory(ROOT)
    extra = ('tyres/reconstruction/qsa_structural_pipeline.py',
        'tyres/reconstruction/qsa_display.py', 'tyres/reconstruction/qsa_observers.py',
        'tyres/reconstruction/qsa_compliance.py', 'tyres/reconstruction/qsa_lookup_profile_direction.py',
        'tyres/reconstruction/qsa_native_crt_trig.py', 'tyres/tools/predict_sport_case0_first4.py',
        'tyres/tools/run_qsa_relaxation.py')
    physics['source_files'].update({name: sha(ROOT / name) for name in extra})
    physics['build_manifests']['tyres/output/reconstruction/native/rf2_bulk.build.json'] = sha(NATIVE / 'rf2_bulk.build.json')
    if axisymmetric_engine not in ('python', 'native'):
        raise ValueError('axisymmetricEngine must be python or native')
    if full_structural_engine not in ('step', 'block'):
        raise ValueError('fullStructuralEngine must be step or block')
    full_block = None
    if full_structural_engine == 'block':
        full_block = dict(adapterSha256=sha(ROOT / 'tyres/reconstruction/qsa_fast_patch_block_v7.py'),
            binarySha256=sha(NATIVE / 'rf2_qsa_fast_block_v4.dll'),
            manifestSha256=sha(NATIVE / 'rf2_qsa_fast_block_v4.build.json'))
    axisymmetric = None
    if axisymmetric_engine == 'native':
        from tyres.reconstruction.native_axisymmetric import _bind
        library = Path(axisymmetric_library or AXISYMMETRIC_LIBRARY).resolve()
        _bind(library)
        manifest_path = library.with_suffix('.build.json')
        if not manifest_path.exists():
            manifest_path = library.with_name('manifest.json')
        axisymmetric = dict(adapterSha256=sha(ROOT / 'tyres/reconstruction/native_axisymmetric.py'),
            binarySha256=sha(library), manifestSha256=sha(manifest_path))
    return dict(axisymmetricEngine=axisymmetric_engine, axisymmetricAdapter=axisymmetric,
        fullStructuralEngine=full_structural_engine, fullStructuralAdapter=full_block,
        scenarioSha256=SCENARIO_SHA, backendSha256=sha(__file__),
        checkpointImplementationSha256=sha(ROOT / 'tyres/tools/tyre_build_checkpoint.py'),
        physics=physics, nativeBinaries={p.name: sha(p) for p in (NATIVE / 'rf2_bulk.dll',
            NATIVE / 'rf2_bulk_batch.dll', NATIVE / 'rf2_qsa_fast.dll')})


def bind_backend(pipeline, bulk_batch, axisymmetric_engine='python', axisymmetric_library=None, full_structural_engine='step'):
    inputs = pipeline.prepared.assembly_inputs
    if pipeline.symmetric:
        if axisymmetric_engine == 'native':
            from tyres.reconstruction.native_axisymmetric import NativeAxisymmetric
            return inputs, NativeAxisymmetric(axisymmetric_library or AXISYMMETRIC_LIBRARY,
                pipeline.prepared, pipeline.state, pipeline.contact)
        inputs['bulk_topology'] = AxisymmetricBulkTopology.prepare(
            pipeline.state.bulk_groups, len(pipeline.state.positions))
        return inputs, None
    inputs.pop('bulk_force_kernel', None)
    inputs['bulk_batch_kernel'] = bulk_batch
    fast = FastQsaBackend(NATIVE / 'rf2_qsa_fast.dll',
        state=pipeline.state, assembly_inputs=inputs)
    if full_structural_engine == 'block':
        from tyres.reconstruction.qsa_fast_patch_block_v7 import FastPatchBlockV7
        return inputs, FastPatchBlockV7(fast=fast, block_dll=NATIVE / 'rf2_qsa_fast_block_v4.dll')
    return inputs, fast


def run(request, *, checkpoint_dir=None):
    started = monotonic()
    if set(request) - {'tgm', 'kind', 'maxSteps', 'maxSeconds', 'resumeCheckpoint',
                       'axisymmetricEngine', 'axisymmetricLibrary', 'fullStructuralEngine'}:
        raise ValueError('Unsupported build request fields')
    if request.get('kind') != 'qsa_structure':
        raise ValueError('Only kind=qsa_structure is implemented; complete Brush generation is unavailable')
    max_steps = request.get('maxSteps', 100)
    max_seconds = request.get('maxSeconds', 120.)
    if (type(max_steps) is not int or not 1 <= max_steps <= 1000000 or
            type(max_seconds) not in (int, float) or not math.isfinite(max_seconds) or
            not 1 <= max_seconds <= 86400):
        raise ValueError('Require integer maxSteps=1..1000000 and maxSeconds=1..86400')
    model = admit_source_model(load_tgm(request['tgm']))
    if any(len(axis) != 1 for axis in model.axes.values()):
        raise ValueError('Use qsa_grid_structure for a TGM with multiple structural points')
    fingerprint = construction_sha(model)
    base, mass = source_controls(model)
    axisymmetric_engine = request.get('axisymmetricEngine', 'python')
    axisymmetric_library = request.get('axisymmetricLibrary')
    full_structural_engine = request.get('fullStructuralEngine', 'step')
    provenance = build_provenance(axisymmetric_engine, axisymmetric_library, full_structural_engine)
    resume = request.get('resumeCheckpoint')
    controls = None
    parent_manifest = None
    parent_schema = None
    if resume is not None:
        if not isinstance(resume, str) or not resume:
            raise ValueError('resumeCheckpoint must be a nonempty directory path')
        controls, parent_manifest, parent_schema = admit(resume, model=model,
            construction_sha=fingerprint, fresh_base=base, provenance=provenance)
        calibration = controls['calibration']
    else:
        calibration = source_calibration(model, base)
    base['time_scale_s'] = calibration['timeScaleSeconds']
    pipeline = StructuralPipeline(model, base, total_mass=mass,
        condition=dict(gauge_pressure=model.axes['GaugePressure'][0],
            temperature=model.axes['CarcassTemperature'][0], rotation_squared=model.axes['RotationSquared'][0]),
        adaptive_history=AdaptiveHistory(0, 0., 0., 0., 0), display_counter=0,
        rounding_policy='nearest_even', bulk_force_kernel=NativeHexForce(NATIVE / 'rf2_bulk.dll'))
    bulk_batch = NativeBulkBatch(NATIVE / 'rf2_bulk_batch.dll')
    steps = 0
    case_steps = 0
    trace = []
    metric = None
    if controls is not None:
        steps, case_steps, metric = restore(pipeline, controls, resume, model=model)
        inputs, fast = bind_backend(pipeline, bulk_batch, axisymmetric_engine, axisymmetric_library, full_structural_engine)
        trace.append(dict(event='resumed_fresh_source', testIndex=pipeline.case_index,
            globalSteps=steps, caseSteps=case_steps, parentManifestSha256=parent_manifest,
            parentSchemaVersion=parent_schema, adaptiveHistory=asdict(pipeline.history),
            displayCounter=pipeline.display_counter, initialized=pipeline.initialized))
    initial_steps = steps
    while not pipeline.done and steps - initial_steps < max_steps and monotonic() - started < max_seconds:
        if not pipeline.initialized:
            pipeline.advance()  # Fresh source geometry; carries global history/ramp/damping.
            case_steps = 0
            if pipeline.case_index == 0:
                # Verified virgin Case0 entry has two pre-force calls and no display frame.
                pipeline.display_counter = 0
                pipeline.state, pipeline.contact = prepare_case0_entry(pipeline.prepared)
            inputs, fast = bind_backend(pipeline, bulk_batch, axisymmetric_engine, axisymmetric_library, full_structural_engine)
            trace.append(dict(event='initialized', testIndex=pipeline.case_index,
                globalSteps=steps, adaptiveHistory=asdict(pipeline.history),
                ramp=pipeline.state.ramp, damping=pipeline.state.damping))
        settings = pipeline.current_settings
        common = dict(assembly_inputs=inputs, gas=pipeline.prepared.gas,
            step_factor=settings['step_factor'], time_scale=settings['time_scale_s'],
            auto_damping=True, goal_load=settings['goal_load_n'])
        native_axisym = pipeline.symmetric and axisymmetric_engine == 'native'
        native_full = not pipeline.symmetric and full_structural_engine == 'block'
        if native_axisym:
            count_steps = min(1000-case_steps%1000, max_steps-(steps-initial_steps))
            pipeline.history, metric = fast.advance(pipeline.history, count_steps,
                step_factor=settings['step_factor'], time_scale=settings['time_scale_s'], total_mass=mass)
            steps += count_steps
            case_steps += count_steps
            pipeline.state, pipeline.contact = fast.get_state()
        elif native_full:
            target = min(case_steps + 100 - case_steps % 100,
                         case_steps + max_steps - (steps - initial_steps))
            progress = fast.advance(pipeline.state, pipeline.contact, pipeline.history,
                assembly_inputs=inputs, gas=pipeline.prepared.gas,
                step_factor=settings['step_factor'], time_scale_s=settings['time_scale_s'],
                goal_load_n=settings['goal_load_n'], steps_done=case_steps, step_limit=target,
                getters_per_block=0)
            steps += progress.steps - case_steps
            case_steps = progress.steps
            pipeline.state, pipeline.contact, pipeline.history = progress.state, progress.contact, progress.history
            metric = completion_metric(pipeline.state.forces, total_mass=mass,
                full_state_count=len(pipeline.state.positions), axisymmetric=False)
        elif pipeline.symmetric:
            result = axisymmetric_step(pipeline.state, **common,
                previous_plane_magnitudes=pipeline.contact, capture_stages=False, _validated=case_steps > 0)
        else:
            result = fast.step(pipeline.state, **common)
        if not native_axisym and not native_full:
            pipeline.state, pipeline.contact = result.state, result.assembly.plane_magnitudes
            steps += 1
            case_steps += 1
            count = len(pipeline.state.positions)
            active = count // inputs['sections'] if pipeline.symmetric else count
            metric = completion_metric(pipeline.state.forces[:active], total_mass=mass,
                full_state_count=count, section_count=inputs['sections'], axisymmetric=pipeline.symmetric)
            observation = adaptive_update(pipeline.history, mean_force=metric.mean_force_norm,
                ramp=pipeline.state.ramp, user_dt_multiplier=settings['step_factor'], round_to_int=round)
            pipeline.history = observation.history
            pipeline.state = replace(pipeline.state, ramp=observation.ramp)
        if case_steps % (1000 if pipeline.symmetric else 100) == 0:
            pipeline.last_completion = metric
            trace.append(dict(event='block', testIndex=pipeline.case_index, caseSteps=case_steps,
                              globalSteps=steps, completion=asdict(metric)))
            if metric.complete:
                pipeline.completed.append(pipeline.observe(pipeline.case_index))
                pipeline.case_index += 1
                pipeline.initialized = False
            if native_axisym:
                pipeline.display_counter, _ = fast.apply_display(pipeline.display_counter)
                pipeline.state, pipeline.contact = fast.get_state()
            else:
                display = update_axisymmetric_display(pipeline.state, symmetric=pipeline.symmetric,
                    counter=pipeline.display_counter, profile_count=len(inputs['outer_geometry']),
                    layer_count=inputs['layers'], section_count=inputs['sections'])
                pipeline.state, pipeline.display_counter = display.state, display.counter
    reduction = None
    if pipeline.done:
        reduction = structural_reduction_history(mass, [RingObservation(
            tuple(x['ring']['center']), tuple(x['ring']['rotation'])) for x in pipeline.completed])
    state = pipeline.state
    report = dict(schemaVersion=1, kind='qsa_structure', runtimeReady=False,
        engine='transitional_python_orchestration_c_kernels',
        axisymmetricEngine=axisymmetric_engine,
        fullStructuralEngine=full_structural_engine,
        axisymmetricLibrary=str(Path(axisymmetric_library or AXISYMMETRIC_LIBRARY).resolve()) if axisymmetric_engine == 'native' else None,
        status='structure_complete' if pipeline.done else 'bounded_partial',
        sourceTgm=str(Path(model.source).resolve()), sourceSha256=model.sha256,
        constructionSha256=fingerprint, nativeSolvedInputUsed=False,
        calibration=calibration, computeSeconds=monotonic() - started,
        structuralSteps=steps, invocationSteps=steps-initial_steps, stepBudgetScope='per invocation',
        resumedFromManifestSha256=parent_manifest, calibrationReused=controls is not None,
        completedTests=pipeline.completed, structuralReduction=reduction,
        currentTestIndex=pipeline.case_index, currentTestSteps=case_steps,
        latestCompletion=None if metric is None else asdict(metric), trace=trace,
        stateDigest=None if state is None else dict(positions=vectors_sha(state.positions),
            velocities=vectors_sha(state.velocities), forces=vectors_sha(state.forces),
            ramp=state.ramp, damping=state.damping, adaptiveHistory=asdict(pipeline.history)),
        validationScope='Fresh calibration and Case0 trajectory verified separately; source-carried Cases1..4 require native end-to-end comparison',
        limitations=['No Patch sweep, LookupV2/PatchV1 generation or runtime Brush model',
            'Single source TGM and QSA point',
            'Python orchestration and axisymmetric stages remain',
            'Bounded output is diagnostic, not an unconverged lookup',
            'Time bound checked between steps; initialization/calibration may exceed it'],
        provenance=provenance)
    if checkpoint_dir is not None and state is not None:
        from tyres.tools.run_qsa_relaxation import write_checkpoint
        folder = Path(checkpoint_dir)
        folder.mkdir(parents=True, exist_ok=False)
        settings_sha = settings_digest(base)
        write_checkpoint(folder / 'state.json.gz', state, iteration=steps,
            source_sha256=model.sha256, settings_sha256=settings_sha,
            observation_mode='tyre_build_fresh_structure')
        controls = dict(base=base, currentSettings=pipeline.current_settings,
            currentTestIndex=pipeline.case_index, currentTestSteps=case_steps,
            initialized=pipeline.initialized, structuralSteps=steps,
            adaptiveHistory=asdict(pipeline.history), displayCounter=pipeline.display_counter,
            contact=pipeline.contact, completedTests=pipeline.completed,
            calibration=calibration, settingsSha256=settings_sha)
        (folder / 'control.json').write_text(json.dumps(controls, allow_nan=False) + '\n')
        manifest = dict(schemaVersion=2, sourceSha256=model.sha256,
            constructionSha256=fingerprint, provenance=report['provenance'],
            origin='fresh_tgm_source', nativeSolvedInputUsed=False,
            resumedFromManifestSha256=parent_manifest,
            stateSha256=sha(folder / 'state.json.gz'), controlSha256=sha(folder / 'control.json'))
        (folder / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
        report['checkpointDirectory'] = str(folder.resolve())
    report['elapsedSeconds'] = monotonic() - started
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--request', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError('Refusing to overwrite an existing result')
    if args.out.with_suffix('.checkpoint').exists():
        raise FileExistsError('Refusing to overwrite an existing checkpoint')
    report = run(json.loads(args.request.read_text(encoding='utf-8-sig')),
                 checkpoint_dir=args.out.with_suffix('.checkpoint'))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    print(json.dumps({k: report[k] for k in ('status', 'structuralSteps', 'elapsedSeconds')}))


if __name__ == '__main__':
    main()
