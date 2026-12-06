"""JSON entry point for MATLAB tyreTest: bounded coupled R1 transient runtime."""
from __future__ import annotations
import argparse
from contextlib import nullcontext
from dataclasses import asdict
import hashlib
import json
import math
from pathlib import Path
import struct
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'tyres/tools')]
from runtime_r1_engine_v4 import from_tgm, advance
from runtime_r1_engine_v3 import SUPPORTED_R1_SHA256
from tyres.reconstruction.runtime_r1_prescribed_motion import prescribed_hub_motion
from tyres.reconstruction.runtime_r1_scenario import R1OperatingPoint
from tyres.reconstruction.runtime_r1_static_descriptors import FlatGroundDescriptor
from tyres.reconstruction.runtime_ttool_hub_controller import (
    advance_hub_controller, coupled_hub_input, initial_hub_state,
)
from runtime_c_bristle_adapter import CBristleAdapter

PROGRAMME_FIELDS = {
    'steps', 'nominal_radius_m', 'deflection_m', 'longitudinal_velocity_m_s',
    'lateral_velocity_m_s', 'camber_deg', 'slip_ratio', 'gauge_pressure_pa',
    'gas_temperature_k', 'thermal_enabled',
    'wear_enabled', 'rigid_ring_enabled', 'goal_load_n', 'free_rolling', 'hub_rotation_counter',
}
OPTION_FIELDS = {'backend', 'nativeLibrary', 'calculatedPolicy', 'expectedCalculatedSha256'}
POOL_BACKENDS = ('hybrid_c_pool', 'hybrid_c_thermal', 'hybrid_c_friction', 'hybrid_c_sector', 'hybrid_c_force')
COLLISION_BACKENDS = ('hybrid_c_collision', *POOL_BACKENDS)
CONTACT_BACKENDS = ('hybrid_c_contact', *COLLISION_BACKENDS)
PATCH_BACKENDS = ('hybrid_c_patch', *CONTACT_BACKENDS)
PRIMITIVE_BACKENDS = ('hybrid_c_primitives', *PATCH_BACKENDS)
C_BACKENDS = ('hybrid_c_bristle', *PRIMITIVE_BACKENDS)


def create_c_adapter(backend, dll):
    if backend == 'hybrid_c_force':
        from runtime_c_contact_backend import CRuntimeForcePrimitives
        return CRuntimeForcePrimitives(dll)
    if backend == 'hybrid_c_sector':
        from runtime_c_contact_backend import CRuntimeSectorPrimitives
        return CRuntimeSectorPrimitives(dll)
    if backend == 'hybrid_c_friction':
        from runtime_c_contact_backend import CRuntimeFrictionPrimitives
        return CRuntimeFrictionPrimitives(dll)
    if backend == 'hybrid_c_thermal':
        from runtime_c_contact_backend import CRuntimeThermalPrimitives
        return CRuntimeThermalPrimitives(dll)
    if backend == 'hybrid_c_pool':
        from runtime_c_contact_backend import CRuntimePoolPrimitives
        return CRuntimePoolPrimitives(dll)
    if backend == 'hybrid_c_collision':
        from runtime_c_contact_backend import CRuntimeCollisionPrimitives
        return CRuntimeCollisionPrimitives(dll)
    if backend == 'hybrid_c_contact':
        from runtime_c_contact_backend import CRuntimeContactPrimitives
        return CRuntimeContactPrimitives(dll)
    if backend == 'hybrid_c_patch':
        from runtime_c_patch_load import CRuntimePatchPrimitives
        return CRuntimePatchPrimitives(dll)
    if backend == 'hybrid_c_primitives':
        from runtime_c_primitives_adapter import CRuntimePrimitives
        return CRuntimePrimitives(dll)
    if backend == 'hybrid_c_bristle':
        return CBristleAdapter(dll)
    raise ValueError(f'Unsupported C backend: {backend}')

def _unknown(values, allowed, label):
    extra = set(values) - allowed
    if extra:
        raise ValueError(f'Unsupported {label} fields: {sorted(extra)}')

def _state_digest(state):
    h = hashlib.sha256(state.header + state.pool)
    for key in sorted(state.sides):
        h.update(key.encode())
        h.update(state.sides[key])
    return h.hexdigest()


def _initialize_scene(tgm, scenario, backend, adapter, options, calculated_models):
    digest = hashlib.sha256(tgm.read_bytes()).hexdigest()
    policy_fields = options.get('calculatedPolicy')
    expected = options.get('expectedCalculatedSha256')
    if expected is not None and (expected != digest or policy_fields is None):
        raise ValueError('Calculated TGM differs from the selected build artifact')
    scene_options = {'scenario': scenario}
    coupled_c = backend in PRIMITIVE_BACKENDS
    if policy_fields is not None:
        from runtime_calculated_model import prepare_calculated_model
        from runtime_calculated_transient import InitializationPolicy, from_calculated_tgm
        if not isinstance(policy_fields, dict):
            raise ValueError('calculatedPolicy must be an object with explicit constructor controls')
        _unknown(policy_fields, {'cp_boundary_policy', 'initializer_wear_scale', 'rotation_counter',
                                 'patch_fraction_bounds'}, 'calculatedPolicy')
        policy = InitializationPolicy(**policy_fields)
        if coupled_c:
            scene_options['lookup_factory'] = lambda document: adapter.prepare_lookup(document, boundary_policy=None)
        prepared = calculated_models.get(tgm) if calculated_models is not None else None
        reused = prepared is not None
        if prepared is None:
            prepared = prepare_calculated_model(tgm)
        if prepared.payload.source_sha256 != digest:
            raise ValueError('Calculated TGM changed during the test series')
        scene, state, preparation = from_calculated_tgm(prepared, policy=policy, **scene_options)
        if calculated_models is not None:
            calculated_models[tgm] = prepared
        return scene, state, None, {**preparation, 'series_static_cache_hit': reused}
    if coupled_c:
        scene_options['lookup_factory'] = adapter.prepare_lookup
    if digest == SUPPORTED_R1_SHA256:
        scene, state = from_tgm(tgm, **scene_options)
        return scene, state, None, None
    from runtime_calculated_model import from_equivalent_r1
    scene, state, identity = from_equivalent_r1(tgm, **scene_options)
    return scene, state, identity, None


def run(request, *, observer=None, calculated_models=None):
    """Run from TGM only; observer is a test hook, never a native input source."""
    _unknown(request, {'model','programme','options'}, 'request')
    programme = request.get('programme', {})
    options = request.get('options', {})
    _unknown(programme, PROGRAMME_FIELDS, 'programme')
    _unknown(options, OPTION_FIELDS, 'options')
    steps = programme.get('steps', 16)
    if isinstance(steps, bool) or not isinstance(steps, (int,float)) or not math.isfinite(steps) or int(steps) != steps or not 1 <= steps <= 1000000:
        raise ValueError('steps must be an integer in 1..1000000')
    steps = int(steps)
    goal = programme.get('goal_load_n', -1.)
    free = programme.get('free_rolling', False)
    rotation = programme.get('hub_rotation_counter', 0)
    if type(goal) not in (int,float) or not math.isfinite(goal) or not -1. <= goal <= 20000.:
        raise ValueError('goal_load_n must be finite and in -1..20000 N')
    if type(free) is not bool:
        raise ValueError('free_rolling must be a Boolean')
    if (type(rotation) not in (int,float) or not math.isfinite(rotation)
            or not 0 <= rotation <= 0xffffffff or int(rotation) != rotation):
        raise ValueError('hub_rotation_counter must be a uint32 phase')
    dynamic_hub = goal > 0. or free
    values = dict(deflection_m=.045, slip_ratio=.25)
    values.update({k:v for k,v in programme.items()
                   if k not in ('steps','goal_load_n','free_rolling','hub_rotation_counter')})
    scenario = R1OperatingPoint(**values)
    if dynamic_hub and not scenario.rigid_ring_enabled:
        raise ValueError('Target load and free rolling require rigid_ring_enabled')
    model = request['model']
    if not isinstance(model, str) or not model:
        raise ValueError('model must be an existing TGM path')
    tgm = Path(model).resolve(strict=True)
    backend = options.get('backend', 'hybrid_c_pool' if options.get('nativeLibrary') else 'python_reference')
    if backend not in ('python_reference', *C_BACKENDS):
        raise ValueError(f"Expected python_reference or one of {', '.join(C_BACKENDS)}.")
    adapter = None
    setup_start = time.perf_counter()
    if backend in C_BACKENDS:
        if not options.get('nativeLibrary'):
            raise ValueError('C backends require nativeLibrary from build_rf2_native_core.py')
        adapter = create_c_adapter(backend, options['nativeLibrary'])
    scene, state, identity, calculated = _initialize_scene(tgm, scenario, backend, adapter, options, calculated_models)
    scenario = scene.scenario
    if backend == 'hybrid_c_force':
        adapter.bind_scene(scene, state.header)
    elif backend in PRIMITIVE_BACKENDS:
        adapter.bind_scene(scene)
    hub_state = initial_hub_state(scene.hub_initial, rotation_counter=int(rotation)) if dynamic_hub else None
    initial_thickness = [struct.unpack_from('<d',state.pool,i*0x108+0x30)[0] for i in range(504)]
    arrays = {key:[] for key in ('time_s','hub_time_s','force_N','torque_Nm','active_contacts',
        'gas_absolute_pressure_Pa','gas_gauge_pressure_Pa','gas_temperature_K','gas_volume_m3',
        'ring_position_m','ring_velocity_m_s','ring_angular_velocity_rad_s',
        'max_accumulated_wear_m','carcass_lookup_temperature_K')}
    hub_reaction = {key:[] for key in ('force_N','torque_Nm','position_m','angular_velocity_rad_s')}
    start = time.perf_counter()
    setup_seconds = start - setup_start
    physics_seconds = trajectory_seconds = 0.
    with adapter.installed() if adapter else nullcontext():
        for step in range(1,steps+1):
            step_start = time.perf_counter()
            hub = (prescribed_hub_motion(scene,step,scene.force.dt) if hub_state is None
                   else coupled_hub_input(hub_state))
            if backend in PRIMITIVE_BACKENDS:
                state, row = advance(scene,state,hub,scene.force.dt,kernels=adapter)
            else:
                state, row = advance(scene,state,hub,scene.force.dt)
            if hub_state is not None:
                hub_state = advance_hub_controller(hub_state,
                    reaction_force=row['hub_reaction_force'], reaction_torque=row['hub_reaction_torque'],
                    goal_load_n=goal, free_rolling=free).state
            sample_start = time.perf_counter()
            physics_seconds += sample_start - step_start
            arrays['time_s'].append(step*scene.force.dt)
            arrays['hub_time_s'].append((step-1)*scene.force.dt)
            arrays['force_N'].append(row['force'])
            arrays['torque_Nm'].append(row['torque'])
            hub_reaction['force_N'].append(row['hub_reaction_force'])
            hub_reaction['torque_Nm'].append(row['hub_reaction_torque'])
            hub_reaction['position_m'].append(hub.position)
            hub_reaction['angular_velocity_rad_s'].append(hub.angular_velocity)
            arrays['active_contacts'].append(row['active'])
            arrays['gas_absolute_pressure_Pa'].append(state.gas.absolute_pressure_pa)
            arrays['gas_gauge_pressure_Pa'].append(state.gas.absolute_pressure_pa-101325.)
            arrays['gas_temperature_K'].append(state.gas.temperature_k)
            arrays['gas_volume_m3'].append(state.gas.volume_m3)
            arrays['ring_position_m'].append(state.ring.position)
            arrays['ring_velocity_m_s'].append(state.ring.velocity)
            arrays['ring_angular_velocity_rad_s'].append(state.ring.angular_velocity)
            arrays['max_accumulated_wear_m'].append(max(0.,max(initial_thickness[i]-struct.unpack_from('<d',state.pool,i*0x108+0x30)[0] for i in range(504))))
            weighted = struct.unpack_from('<d',state.header,0x450)[0]
            for i in range(1,8):
                weighted += struct.unpack_from('<d',state.header,0x450+i*0x60)[0]
            arrays['carcass_lookup_temperature_K'].append(weighted*struct.unpack_from('<d',state.header,0x3f0)[0])
            trajectory_seconds += time.perf_counter() - sample_start
            if observer is not None:
                observer(state,row)
    solve_seconds = time.perf_counter()-start
    sources = [Path(__file__),Path(__file__).with_name('runtime_c_bristle_adapter.py'),
               Path(__file__).with_name('runtime_r1_engine_v4.py'),
               Path(__file__).with_name('runtime_r1_engine_v3.py'),
               Path(__file__).with_name('runtime_r1_engine.py'),
               Path(__file__).with_name('runtime_r1_force_kernel.py'),
               Path(__file__).with_name('rf2_runtime_contact_snapshot.py'),
               ROOT/'tyres/reconstruction/runtime_force_phase.py',
               ROOT/'tyres/reconstruction/runtime_r1_prescribed_motion.py',
               ROOT/'tyres/reconstruction/runtime_ttool_hub_controller.py',
               ROOT/'tyres/reconstruction/runtime_r1_scenario.py']
    native = (dict(library=str(adapter.path),sha256=adapter.sha256,bristle_branches=dict(adapter.branches),
                   history_transitions=adapter.transitions) if adapter else None)
    if identity:
        sources.append(Path(__file__).with_name('runtime_calculated_model.py'))
    if calculated:
        sources.extend(Path(__file__).with_name(name) for name in (
            'runtime_calculated_model.py', 'runtime_calculated_transient.py'))
    c_scope = 'C backend ports prepared bristle dispatch and transition history only; remaining coupled physics is Python.'
    if backend in PRIMITIVE_BACKENDS:
        native['kernel_calls'] = dict(adapter.kernel_calls)
        native['c_phases'] = ['runtime_lookup','gas_pressure','ring_body_coupling','ring_impulse_drift',
                              'prepared_bristle_dispatch','bristle_transition_history']
        sources.append(Path(__file__).with_name('runtime_c_primitives_adapter.py'))
        sources.append(ROOT/'tyres/reconstruction/runtime_ring_frame.py')
        c_scope = 'C executes lookup, gas pressure, ring coupling/integration and prepared bristles; collision, material preparation, heat/wear and ring caller corrections remain Python.'
    if backend in PATCH_BACKENDS:
        native['c_phases'].append('patch_half_load')
        sources.append(Path(__file__).with_name('runtime_c_patch_load.py'))
        c_scope = 'C executes lookup, gas pressure, ring coupling/integration, patch half-load interpolation and prepared bristles. Python handles collision, material preparation, heat/wear and ring caller corrections.'
    if backend in CONTACT_BACKENDS:
        native['c_phases'].extend(('contact_geometry','normal_contact_load','segments','segment_bvh_refit'))
        sources.extend(Path(__file__).with_name(name) for name in (
            'runtime_c_contact_backend.py','runtime_c_contact_geometry.py','runtime_c_segments.py'))
        c_scope = 'C also executes prepared contact geometry, normal load, moving segments and BVH refitting. Python handles collision traversal and admission, material preparation, heat/wear and ring caller corrections.'
    if backend in COLLISION_BACKENDS:
        native['c_phases'].append('collision_candidates')
        c_scope = 'C also executes BVH traversal and collision triangle tests. Python handles collision admission, material preparation, heat/wear and ring caller corrections.'
    if backend in POOL_BACKENDS:
        native['c_phases'].append('collision_prune_admission')
        c_scope = 'C also executes active-contact pruning and admission. Python handles material preparation, heat/wear and ring caller corrections.'
    if backend == 'hybrid_c_friction':
        native['c_phases'].extend(('bristle_logspeed_wlf', 'bristle_pressure_factor'))
        sources.extend(ROOT / 'tyres/reconstruction' / name for name in (
            'native_friction_prepare.py', 'runtime_logspeed.py', 'runtime_friction.py'))
        c_scope = 'C also executes the bristle WLF and pressure branches. Python still drives the coupled step, remaining material preparation, heat and wear.'
    if backend == 'hybrid_c_thermal':
        native['c_phases'].extend(('bristle_heat_wear','sector_depth_transfer'))
        sources.append(Path(__file__).with_name('runtime_c_heat_wear.py'))
        c_scope = 'C also executes prepared bristle heat/wear and the sector depth-transfer kernel. Python handles material preparation, the rest of the sector update and caller corrections.'
    if backend in ('hybrid_c_sector', 'hybrid_c_force'):
        native['c_phases'].append('sector_frame')
        sources.append(Path(__file__).with_name('runtime_c_sector_frame.py'))
        c_scope = 'C also executes the complete existing sector update. Python handles the coupled step, bristle material preparation and caller corrections.'
    if backend == 'hybrid_c_force':
        native['c_phases'].append('ordered_contact_force_frame')
        sources.extend(Path(__file__).with_name(name) for name in (
            'runtime_c_force_phase.py', 'runtime_c_force_config.py'))
        c_scope = 'C executes the whole ordered force phase, including cache, contact loads, bristle friction, heat, wear and the force/torque reduction. Python prepares static input and orchestrates the coupled runtime.'
    if calculated and backend in PRIMITIVE_BACKENDS:
        native['c_phases'].remove('gas_pressure')
        c_scope += ' This grid uses checked C interpolation with a Python gas iteration that checks every pressure probe.'
    controls = dict(goal_load_n=goal,free_rolling=free,hub_rotation_counter=int(rotation),
                    mode='experimental_dynamic_hub' if dynamic_hub else 'prescribed_hub')
    return dict(schema=1,status='completed',backend=backend,native_only=False,
        model=dict(sourceTgm=str(tgm),sha256=scene.force.model.sha256,
                   semanticAdmission=identity,calculatedPreparation=calculated),
        programme={**asdict(scenario),**controls},steps=steps,dt_s=scene.force.dt,
        nominal_slip_angle_deg=math.degrees(math.atan2(
            scenario.lateral_velocity_m_s,scenario.longitudinal_velocity_m_s)),
        coordinates=dict(force='contact resultant in native world xyz: x lateral, y up, +z opposite positive-speed travel',
            torque='contact torque in native world xyz about ring center',
            hub_reaction='post-coupling reactions in world xyz at the hub; tTool displays x, y, -z for force and torque',
            slip='nominal UI slip: spin=-V*(1+slip_ratio)/nominal_radius_m about the cambered hub x-axis',
            camber='degrees; positive camber tilts the hub x-axis toward world +y',
            lateral='m/s; positive lateral velocity translates the hub toward world +x',
            deflection='UI offset: prescribed hub height=nominal_radius_m-deflection_m',
            sample='post-step state at time_s; prescribed hub input at hub_time_s'),
        ground=asdict(FlatGroundDescriptor()),ambient_temperature_K=298.15,
        result=arrays,hub_reaction=hub_reaction,
        controlled_hub_final=None if hub_state is None else asdict(hub_state),
        final_state=dict(ring=asdict(state.ring),gas=asdict(state.gas),
            header_pool_sides_sha256=_state_digest(state)),
        timing=dict(setup_seconds=setup_seconds,physics_seconds=physics_seconds,
            trajectory_collection_seconds=trajectory_seconds,solve_and_collect_seconds=solve_seconds,
            simulated_seconds=steps*scene.force.dt,steps_per_wall_second=steps/solve_seconds,
            includes_python_orchestration=True,includes_native_capture=False,
            excludes_process_startup_and_json=True),
        native=native,
        source_hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sources},
        limitations=[
            ('Experimental calculated-tyre physics, strict stored-grid bounds, dry flat ground and 2400 Hz.'
             if calculated else 'Verified R1 physics, dry flat ground and 2400 Hz.'),
            'Lateral speed and camber are bounded. Target load and free rolling use experimental source hub dynamics with a declared initial repair phase.',
            c_scope,
            'Reference v4 uses defined contact-removal scratch; warm256 native internal-state parity is partial.',
            'No fitted brush-model parameters are produced; outputs are transient physical state and forces.'])

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input',required=True,type=Path)
    p.add_argument('--output',required=True,type=Path)
    p.add_argument('--timing-output',type=Path)
    args = p.parse_args()
    request = json.loads(args.input.read_text(encoding='utf-8-sig'))
    programmes = request.get('programme')
    if isinstance(programmes, list):
        if not programmes:
            raise ValueError('Provide at least one test case')
        calculated_models = {}
        report = [run(dict(request, programme=case), calculated_models=calculated_models) for case in programmes]
        print(f"{report[0]['backend']}: {len(report)} independent cases completed")
    else:
        report = run(request)
        print(f"{report['backend']}: {report['steps']} steps completed")
    encode_start = time.perf_counter()
    encoded = json.dumps(report,indent=2,allow_nan=False)+'\n'
    write_start = time.perf_counter()
    args.output.write_text(encoded,encoding='utf-8')
    write_seconds = time.perf_counter() - write_start
    if args.timing_output is not None:
        args.timing_output.write_text(json.dumps(dict(json_encode_seconds=write_start-encode_start,
            json_write_seconds=write_seconds))+'\n',encoding='utf-8')

if __name__ == '__main__':
    main()
