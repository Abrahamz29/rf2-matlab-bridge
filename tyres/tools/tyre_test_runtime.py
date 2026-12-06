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
from runtime_r1_engine_v4 import from_tgm, advance, straight_hub_motion
from tyres.reconstruction.runtime_r1_scenario import R1OperatingPoint
from tyres.reconstruction.runtime_r1_static_descriptors import FlatGroundDescriptor
from runtime_c_bristle_adapter import CBristleAdapter

PROGRAMME_FIELDS = {
    'steps', 'nominal_radius_m', 'deflection_m', 'longitudinal_velocity_m_s',
    'slip_ratio', 'gauge_pressure_pa', 'gas_temperature_k', 'thermal_enabled',
    'wear_enabled', 'rigid_ring_enabled',
}
OPTION_FIELDS = {'backend', 'nativeLibrary'}
PRIMITIVE_BACKENDS = ('hybrid_c_primitives', 'hybrid_c_patch')
C_BACKENDS = ('hybrid_c_bristle', *PRIMITIVE_BACKENDS)


def create_c_adapter(backend, dll):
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

def run(request, *, observer=None):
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
    values = dict(deflection_m=.045, slip_ratio=.25)
    values.update({k:v for k,v in programme.items() if k != 'steps'})
    scenario = R1OperatingPoint(**values)
    model = request['model']
    if not isinstance(model, str) or not model:
        raise ValueError('model must be an existing TGM path')
    tgm = Path(model).resolve(strict=True)
    backend = options.get('backend', 'python_reference')
    if backend not in ('python_reference', *C_BACKENDS):
        raise ValueError(f"Expected python_reference or one of {', '.join(C_BACKENDS)}.")
    adapter = None
    setup_start = time.perf_counter()
    if backend in C_BACKENDS:
        if not options.get('nativeLibrary'):
            raise ValueError('C backends require nativeLibrary from build_rf2_native_core.py')
        adapter = create_c_adapter(backend, options['nativeLibrary'])
    if backend in PRIMITIVE_BACKENDS:
        scene, state = from_tgm(tgm, scenario=scenario,lookup_factory=adapter.prepare_lookup)
        adapter.bind_scene(scene)
    else:
        scene, state = from_tgm(tgm, scenario=scenario)
    setup_seconds = time.perf_counter() - setup_start
    initial_thickness = [struct.unpack_from('<d',state.pool,i*0x108+0x30)[0] for i in range(504)]
    arrays = {key:[] for key in ('time_s','hub_time_s','force_N','torque_Nm','active_contacts',
        'gas_absolute_pressure_Pa','gas_gauge_pressure_Pa','gas_temperature_K','gas_volume_m3',
        'ring_position_m','ring_velocity_m_s','ring_angular_velocity_rad_s',
        'max_accumulated_wear_m','carcass_lookup_temperature_K')}
    start = time.perf_counter()
    with adapter.installed() if adapter else nullcontext():
        for step in range(1,steps+1):
            if backend in PRIMITIVE_BACKENDS:
                state, row = advance(scene,state,straight_hub_motion(scene,step,scene.force.dt),scene.force.dt,kernels=adapter)
            else:
                state, row = advance(scene,state,straight_hub_motion(scene,step,scene.force.dt),scene.force.dt)
            arrays['time_s'].append(step*scene.force.dt)
            arrays['hub_time_s'].append((step-1)*scene.force.dt)
            arrays['force_N'].append(row['force'])
            arrays['torque_Nm'].append(row['torque'])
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
            if observer is not None:
                observer(state,row)
    solve_seconds = time.perf_counter()-start
    sources = [Path(__file__),Path(__file__).with_name('runtime_c_bristle_adapter.py'),
               Path(__file__).with_name('runtime_r1_engine_v4.py'),
               Path(__file__).with_name('runtime_r1_engine_v3.py'),
               Path(__file__).with_name('runtime_r1_engine.py')]
    native = (dict(library=str(adapter.path),sha256=adapter.sha256,bristle_branches=dict(adapter.branches),
                   history_transitions=adapter.transitions) if adapter else None)
    c_scope = 'C backend ports prepared bristle dispatch and transition history only; remaining coupled physics is Python.'
    if backend in PRIMITIVE_BACKENDS:
        native['kernel_calls'] = dict(adapter.kernel_calls)
        native['c_phases'] = ['runtime_lookup','gas_pressure','ring_body_coupling','ring_impulse_drift',
                              'prepared_bristle_dispatch','bristle_transition_history']
        sources.append(Path(__file__).with_name('runtime_c_primitives_adapter.py'))
        sources.append(ROOT/'tyres/reconstruction/runtime_ring_frame.py')
        c_scope = 'C executes lookup, gas pressure, ring coupling/integration and prepared bristles; collision, material preparation, heat/wear and ring caller corrections remain Python.'
    if backend == 'hybrid_c_patch':
        native['c_phases'].append('patch_half_load')
        sources.append(Path(__file__).with_name('runtime_c_patch_load.py'))
        c_scope = 'C executes lookup, gas pressure, ring coupling/integration, patch half-load interpolation and prepared bristles. Python handles collision, material preparation, heat/wear and ring caller corrections.'
    return dict(schema=1,status='completed',backend=backend,native_only=False,
        model=dict(sourceTgm=str(tgm),sha256=scene.force.model.sha256),
        programme=asdict(scenario),steps=steps,dt_s=scene.force.dt,
        coordinates=dict(force='native world xyz: x lateral, y up, +z opposite the prescribed positive-speed travel',
            torque='native world xyz about ring center; x spin axis',
            slip='nominal UI slip: omega_x=-V*(1+slip_ratio)/nominal_radius_m',
            deflection='UI offset: prescribed hub height=nominal_radius_m-deflection_m',
            sample='post-step state at time_s; prescribed hub input at hub_time_s'),
        ground=asdict(FlatGroundDescriptor()),ambient_temperature_K=298.15,
        result=arrays,final_state=dict(ring=asdict(state.ring),gas=asdict(state.gas),
            header_pool_sides_sha256=_state_digest(state)),
        timing=dict(setup_seconds=setup_seconds,solve_and_collect_seconds=solve_seconds,
            simulated_seconds=steps*scene.force.dt,steps_per_wall_second=steps/solve_seconds,
            includes_python_orchestration=True,includes_native_capture=False,
            excludes_process_startup_and_json=True),
        native=native,
        source_hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sources},
        limitations=[
            'Only the pinned R1 TGM, dry flat ground, fixed height, prescribed straight motion, 2400 Hz.',
            'No camber/lateral-slip/load-controller interface; no generic tyre or endurance claim.',
            c_scope,
            'Reference v4 uses defined contact-removal scratch; warm256 native internal-state parity is partial.',
            'No fitted brush-model parameters are produced; outputs are transient physical state and forces.'])

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input',required=True,type=Path)
    p.add_argument('--output',required=True,type=Path)
    args = p.parse_args()
    request = json.loads(args.input.read_text(encoding='utf-8-sig'))
    report = run(request)
    args.output.write_text(json.dumps(report,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    print(f"{report['backend']}: {report['steps']} steps completed")

if __name__ == '__main__':
    main()
