"""Verify the MATLAB JSON runtime boundary and carried hybrid C state."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import pickle
import sys
from dataclasses import asdict
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/'tyres/tools')]
from tyre_test_runtime import (C_BACKENDS, COLLISION_BACKENDS, CONTACT_BACKENDS, PATCH_BACKENDS,
                               POOL_BACKENDS, PRIMITIVE_BACKENDS, create_c_adapter, run)
from runtime_c_bristle_adapter import CBristleAdapter
from compare_r1_v4_native import compare
import compare_r1_v4_native as native_comparison
from runtime_r1_engine_v4 import advance, from_tgm, straight_hub_motion
from tyres.reconstruction.runtime_r1_scenario import R1OperatingPoint

def verify_native(dll,tgm,backend='hybrid_c_bristle'):
    adapter = create_c_adapter(backend,dll)
    capture = ROOT/'tyres/output/reconstruction/r1-heldout045-slip25-native16-20261205-run1'
    old_from_tgm = native_comparison.from_tgm
    old_advance = native_comparison.advance
    def routed_from_tgm(*args,**kwargs):
        if backend in PRIMITIVE_BACKENDS:
            scene,state = old_from_tgm(*args,lookup_factory=adapter.prepare_lookup,**kwargs)
            adapter.bind_scene(scene)
            return scene,state
        return old_from_tgm(*args,**kwargs)
    def routed_advance(scene,state,hub,dt):
        if backend in PRIMITIVE_BACKENDS:
            return advance(scene,state,hub,dt,kernels=adapter)
        return advance(scene,state,hub,dt)
    # Record source/native prescribed-hub trig rounding independently. Feed
    # only source kinematics to the second run, never native tyre state.
    matching_hubs = 0
    max_hub_scalar_error = 0.
    def source_hub_advance(scene,state,native_hub,dt):
        nonlocal matching_hubs,max_hub_scalar_error
        hub = straight_hub_motion(scene,state.step+1,dt)
        a,b = asdict(native_hub),asdict(hub)
        matching_hubs += a == b
        max_hub_scalar_error = max(max_hub_scalar_error,
            max(abs(x-y) for key in a for x,y in zip(a[key],b[key])))
        return routed_advance(scene,state,hub,dt)
    native_comparison.from_tgm = routed_from_tgm
    native_comparison.advance = routed_advance
    try:
        with adapter.installed():
            captured_hub = compare(tgm,capture,R1OperatingPoint(deflection_m=.045,slip_ratio=.25))
        assert captured_hub['exact_physical_steps'] == 16
        native_comparison.advance = source_hub_advance
        with adapter.installed():
            native = compare(tgm,capture,R1OperatingPoint(deflection_m=.045,slip_ratio=.25))
    finally:
        native_comparison.from_tgm = old_from_tgm
        native_comparison.advance = old_advance
    native['source_prescribed_hub_numeric_exact_steps'] = matching_hubs
    native['max_hub_scalar_error'] = max_hub_scalar_error
    native['hub_input'] = 'source prescribed straight motion; native trig rounding differs'
    assert native['max_force_error_n'] < 1e-8
    assert native['max_torque_error_nm'] < 1e-8
    assert native['max_gas_pressure_error_pa'] < 1e-6
    assert native['max_gas_temperature_error_k'] < 1e-8
    assert native['max_ring_position_error_m'] < 1e-10
    return dict(captured_hub=captured_hub,source_hub=native)


def verify_native_segments(dll, tgm):
    from compare_native_segment_producer import compare as compare_segments
    from runtime_c_segments import CSegments
    from tyres.reconstruction.runtime_segment_bvh_refit import node_bytes, refit_segment_bvh

    adapter = create_c_adapter('hybrid_c_contact', dll)
    scene, _ = from_tgm(tgm, lookup_factory=adapter.prepare_lookup)

    def producer(profiles, position, orientation, angles, depth, extension, mapping):
        setup = SimpleNamespace(angles=angles, source_to_slot=mapping,
                                bvh_nodes=scene.bvh_nodes, bristle_depth=depth)
        kernel = CSegments(adapter.lib, setup)
        segments, nodes = kernel.frame(profiles, position, orientation, extension)
        assert node_bytes(nodes) == node_bytes(refit_segment_bvh(scene.bvh_nodes, segments))
        return segments

    capture = ROOT/'tyres/output/reconstruction/r1-native-segment-producer-v3-20261129'
    report = compare_segments(capture, tgm, producer=producer)
    assert report['exact_fields'] == report['compared_fields'] == 3024, report['first_divergence']
    return report


def verify(dll, out, backend='hybrid_c_bristle'):
    out.mkdir(parents=True,exist_ok=False)
    tgm = ROOT/'tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm'
    cases = [('cold50',.05,.5,298.15,16),('cold40',.04,0.,298.15,16),
             ('cold45',.045,.25,298.15,16),('warm45',.045,.25,363.15,256)]
    if backend == 'hybrid_c_force':
        cases.append(('fixed-hub-benchmark', .045, .25, 298.15, 481))
    reports = []
    for name,deflection,slip,temp,steps in cases:
        programme = dict(steps=steps,deflection_m=deflection,slip_ratio=slip,gas_temperature_k=temp)
        states = []
        def remember(state,row):
            states.append(hashlib.sha256(pickle.dumps((state,row),protocol=5)).hexdigest())
        reference = run(dict(model=str(tgm),programme=programme),observer=remember)
        index = 0
        def check(state,row):
            nonlocal index
            actual = hashlib.sha256(pickle.dumps((state,row),protocol=5)).hexdigest()
            assert actual == states[index], (name,index+1,'full state/row mismatch')
            index += 1
        hybrid = run(dict(model=str(tgm),programme=programme,
            options=dict(backend=backend,nativeLibrary=str(dll))),observer=check)
        assert pickle.dumps(reference['result']) == pickle.dumps(hybrid['result'])
        assert pickle.dumps(reference['hub_reaction']) == pickle.dumps(hybrid['hub_reaction'])
        assert pickle.dumps(reference['final_state']) == pickle.dumps(hybrid['final_state'])
        assert index == steps
        calls = hybrid['native']['kernel_calls'] if backend in PRIMITIVE_BACKENDS else {}
        if backend == 'hybrid_c_force':
            assert calls['force_frames'] == steps and calls['force_contacts'] > 0
            assert calls['patch_half_load'] == calls['geometry'] == calls['normal_load'] == 0
        else:
            assert sum(hybrid['native']['bristle_branches'].values()) > 0
        if backend in PATCH_BACKENDS and backend != 'hybrid_c_force':
            calls = hybrid['native']['kernel_calls']
            assert calls['patch_half_load'] > 0
            assert 0 < calls['patch_material_uploads'] <= 7
        if backend in CONTACT_BACKENDS:
            calls = hybrid['native']['kernel_calls']
            assert calls['segment_bvh_frames'] == steps
            if backend != 'hybrid_c_force':
                assert calls['geometry'] > 0 and calls['normal_load'] > 0
        if backend in COLLISION_BACKENDS:
            assert calls['collision_triangle_queries'] == 2 * steps
        if backend in POOL_BACKENDS:
            assert calls['collision_pool_updates'] == steps
        if backend == 'hybrid_c_thermal':
            assert calls['depth_transfer'] > 0
            assert calls['pre_bristle_thermal'] == calls['post_bristle_thermal'] > 0
        (out/(name+'-hybrid.json')).write_text(json.dumps(hybrid,indent=2,allow_nan=False)+'\n')
        reports.append(dict(case=name,steps=steps,full_carried_state_bitwise_exact=True,
                            branches=hybrid['native']['bristle_branches']))
        print(name,steps,'full carried states exact',flush=True)
    native = verify_native(dll,tgm,backend)
    adapter = CBristleAdapter(dll)
    (out/'native-cold45.json').write_text(json.dumps(native,indent=2,allow_nan=False)+'\n')
    # Fail closed on unsupported requests before expensive scene initialization.
    invalid = [dict(steps=0),dict(steps=1.5),dict(steps=True),dict(camber_rad=.1),
               dict(camber_deg=5.1),dict(lateral_velocity_m_s=3.1),dict(slip_ratio=-1.1),
               dict(goal_load_n=20001),dict(free_rolling=1),dict(hub_rotation_counter=-1),
               dict(goal_load_n=2000,rigid_ring_enabled=False)]
    for programme in invalid:
        try:
            run(dict(model=str(tgm),programme=programme))
        except ValueError:
            pass
        else:
            raise AssertionError(('accepted invalid programme',programme))
    try:
        run(dict(model=str(tgm),options=dict(backend='native_only')))
    except ValueError:
        pass
    else:
        raise AssertionError('native_only incorrectly accepted')
    report = dict(backend=backend,cases=reports,native_cold45_captured_hub_exact_physical_steps=16,
                  native_cold45_steps=16,negative_cases_rejected=len(invalid)+1,
                  native_cold45_source_hub_max_force_error_n=native['source_hub']['max_force_error_n'],
                  native_cold45_source_hub_max_torque_error_nm=native['source_hub']['max_torque_error_nm'],
                  timing_note='Verification observer hashing is included; use standalone run for timing.',
                  warm_native_note='Warm256 C/reference exactness inherits existing v4/native warm limitations; no stronger native claim.',
                  dll_sha256=adapter.sha256)
    if backend in CONTACT_BACKENDS:
        report['native_segment_frame'] = verify_native_segments(dll, tgm)
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))

if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--dll',required=True,type=Path)
    p.add_argument('--out',required=True,type=Path)
    p.add_argument('--backend',choices=C_BACKENDS,default='hybrid_c_bristle')
    args = p.parse_args()
    verify(args.dll.resolve(),args.out.resolve(),args.backend)
