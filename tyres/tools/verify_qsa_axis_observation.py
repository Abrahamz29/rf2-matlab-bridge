"""Compare native and synchronized axial observations without changing either solver."""

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import sys
from time import monotonic, perf_counter

import numpy as np
from scipy.linalg import solve, solve_banded

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]

from tyres.reconstruction.native_axisymmetric import NativeAxisymmetric
from tyres.reconstruction.native_bulk import NativeHexForce
from tyres.reconstruction.native_structural_schedule import AxisStage, NativeStructuralSchedule
from tyres.reconstruction.qsa_automated import AdaptiveHistory
from tyres.reconstruction.qsa_compliance import RingObservation, compliance_from_tests, initial_compliance
from tyres.reconstruction.qsa_observers import observe_ring
from tyres.reconstruction.qsa_preparation import _field
from tyres.reconstruction.qsa_structural_pipeline import StructuralPipeline
from tyres.tools.tyre_build_backend import NATIVE, prepare_case0_entry, source_controls
from tyres.tools.tyre_build_grid import CASE_LIMIT, source_grid
from tyres.tools.tyre_build_structure_equilibrium import StaticResidual, StructureEquilibrium, merit
from tyres.tools.tyre_build_structure_mesh import load_source_preparation


@dataclass(frozen=True)
class Endpoint:
    raw: RingObservation
    synchronized: RingObservation
    coordinates: np.ndarray
    center_gradient: np.ndarray
    static: StaticResidual
    stage: AxisStage
    display_steps: tuple[int, ...]


def observe_endpoint(solver, pipeline, library, stage, display_steps):
    mesh = solver.mesh
    shape = (mesh.sections, mesh.layers, mesh.profile_count, 3)
    ordinary = np.ctypeslib.as_array(solver._state.positions, shape=(solver.count * 3,)).copy()
    factors = [_field(node, 'RingAndRim')[0] for node in pipeline.model.nodes]
    inputs = pipeline.prepared.assembly_inputs
    state, contact = solver.get_state()

    # Expand only an independent copy. The true solver keeps its original
    # material, display cadence and state for the next structural case.
    diagnostic = NativeAxisymmetric(library, pipeline.prepared, state, contact)
    diagnostic.apply_display(7)
    synchronized = np.ctypeslib.as_array(diagnostic._state.positions, shape=(solver.count * 3,))
    args = (pipeline.state.masses, factors, inputs['inner_geometry'], inputs['outer_geometry'])
    options = dict(section_count=mesh.sections, layer_count=mesh.layers)
    raw, synced = (observe_ring(p.reshape(-1, 3), *args, **options) for p in (ordinary, synchronized))

    # The all-sector axial ring center is linear in the active ring's x
    # coordinates once every sector represents the same axial geometry.
    weights = np.asarray(pipeline.state.masses).reshape(shape[:-1]).sum(axis=0).T
    weights *= np.asarray(factors)[:, None]
    gradient = np.zeros((mesh.profile_count, mesh.layers, 3))
    gradient[..., 0] = weights / weights.sum()
    coordinates = ordinary.reshape(shape)[0].transpose(1, 0, 2).ravel().copy()
    zero_velocity = NativeAxisymmetric(library, pipeline.prepared, pipeline.prepared.state,
                                       pipeline.prepared.plane_magnitudes)
    static = StaticResidual(zero_velocity, monotonic() + 180.)
    return Endpoint(raw, synced, coordinates, gradient.ravel(), static, stage, tuple(display_steps))


def solve_triplet(model, condition, base, mass, library, preparer, *, equilibrium):
    schedule = NativeStructuralSchedule(library)
    pipeline = StructuralPipeline(model, base, total_mass=mass, condition=condition,
        prepare=preparer.cache(4), adaptive_history=AdaptiveHistory(0, 0., 0., 0., 0),
        display_counter=0, rounding_policy='nearest_even', bulk_force_kernel=NativeHexForce(NATIVE / 'rf2_bulk.dll'))
    accelerator = StructureEquilibrium() if equilibrium else None
    endpoints = []
    for case in range(3):
        pipeline.case_index = case
        pipeline.advance()
        if case == 0:
            pipeline.state, pipeline.contact = prepare_case0_entry(pipeline.prepared)
        options = dict(step_factor=base['step_factor'], time_scale=base['time_scale_s'], total_mass=mass,
                       display_counter=pipeline.display_counter)
        display_steps = []
        if accelerator is not None:
            stats = {}
            attempt = accelerator.try_axis(0, case, pipeline, schedule, library, options, stats,
                                           deadline=monotonic() + 80.)
            if attempt is None:
                raise ValueError(f'The existing candidate failed on axis case {case}: {stats}')
            solver, stage = attempt
        else:
            solver = NativeAxisymmetric(library, pipeline.prepared, pipeline.state, pipeline.contact)
            for _ in range(CASE_LIMIT // 1000):
                stage = schedule.axis(solver, pipeline.history, **options, max_steps=1000)
                pipeline.history = stage.history
                options['display_counter'] = stage.display_counter
                if stage.display_expansions:
                    display_steps.append(stage.steps)
                if stage.stopped == 'converged_block':
                    break
            else:
                raise ValueError(f'Regular axis case {case} did not converge: {stage.steps} steps')
        endpoints.append(observe_endpoint(solver, pipeline, library, stage, display_steps))
        pipeline.history, pipeline.display_counter = stage.history, stage.display_counter
        schedule.finish_display(solver, stage)
        pipeline.state, pipeline.contact = solver.get_state()
        pipeline.initialized = False
    return endpoints


def finite_tangent(force, center, delta):
    jacobian = np.empty((center.size, center.size))
    trial = center.copy()
    for j in range(center.size):
        trial[j] = center[j] + delta
        upper = force(trial)
        trial[j] = center[j] - delta
        lower = force(trial)
        trial[j] = center[j]
        jacobian[:, j] = (upper - lower) / (2 * delta)
    return jacobian


def summarize_adjoint(weights, residual, actual, threshold):
    estimated = float(weights @ residual)
    return dict(projectedDifferenceM=estimated, linearRemainderM=actual - estimated,
                projectedNodalForceCapM=float(np.linalg.norm(weights.reshape(-1, 3), axis=1).sum() * threshold))


def diagnose(regular, equilibrium):
    start = perf_counter()
    force, gradient = regular.static, regular.center_gradient
    eq, reg = (case.coordinates for case in (equilibrium, regular))
    eq_force, reg_force = force(eq), force(reg)
    residual = reg_force - eq_force
    threshold = regular.stage.metric.threshold
    measured = regular.synchronized.center[0] - equilibrium.synchronized.center[0]
    stale = ((regular.raw.center[0] - regular.synchronized.center[0]) -
             (equilibrium.raw.center[0] - equilibrium.synchronized.center[0]))
    sensitivities = []
    for delta in (1.e-8, 2.e-8):
        before = force.calls
        jacobian = finite_tangent(force, eq, delta)
        weights = solve(jacobian.T, gradient, assume_a='gen')
        sensitivities.append(dict(finiteDifferenceStepM=delta, conditionNumber=float(np.linalg.cond(jacobian)),
            forceEvaluations=force.calls - before,
            **summarize_adjoint(weights, residual, measured, threshold)))

    before = force.calls
    width, bands = force.jacobian(eq, eq_force)
    transposed = np.zeros_like(bands)
    for offset in range(-width, width + 1):
        columns = np.arange(max(0, -offset), min(eq.size, eq.size - offset))
        transposed[width - offset, columns + offset] = bands[width + offset, columns]
    weights = solve_banded((width, width), transposed, gradient)
    return dict(regularSteps=regular.stage.steps, equilibriumGateSteps=equilibrium.stage.steps,
        regularFinalNativeForceN=regular.stage.metric.combined_error,
        equilibriumFinalNativeForceN=equilibrium.stage.metric.combined_error,
        regularStaticForceN=merit(reg_force), equilibriumStaticForceN=merit(eq_force), nativeForceLimitN=threshold,
        regularDisplaySteps=regular.display_steps, staleSectorContributionToCenterDifferenceM=stale,
        synchronizedCenterDifferenceM=measured, analyticalCenterDifferenceM=float(gradient @ (reg - eq)),
        denseAdjoints=sensitivities, bandedAdjoint=dict(forceEvaluations=force.calls - before,
            **summarize_adjoint(weights, residual, measured, threshold)), diagnosticSeconds=perf_counter() - start)


def compliance(cases, result, mass):
    baseline, linear, torque = (getattr(case, result) for case in cases)
    matrix = compliance_from_tests(initial_compliance(), mass, baseline, linear, torque, baseline, baseline,
                                   through_test=2)['matrix']
    return {f'C{i}{j}': matrix[i][j] for i, j in ((0, 0), (0, 3), (3, 0), (3, 3))}


def measure(tgm, library, point):
    model, conditions = source_grid(tgm)
    if point >= len(conditions):
        raise ValueError(f'Grid point {point} is outside the {len(conditions)} source points for {tgm}')
    condition = conditions[point]
    base, mass = source_controls(model)
    preparer = load_source_preparation(library)
    if preparer is None:
        raise ValueError('This verification requires the native source preparation library')
    base['time_scale_s'] = preparer.calibrate(model, base)['timeScaleSeconds']
    regular, candidate = (solve_triplet(model, condition, base, mass, library, preparer, equilibrium=mode)
                          for mode in (False, True))
    return dict(source=str(tgm), sourceSha256=model.sha256, condition=condition, totalMassKg=mass,
        cRegularNative=compliance(regular, 'raw', mass), cCandidateNative=compliance(candidate, 'raw', mass),
        cRegularSynced=compliance(regular, 'synchronized', mass),
        cCandidateSynced=compliance(candidate, 'synchronized', mass),
        caseDiagnostics=[diagnose(r, c) for r, c in zip(regular, candidate, strict=True)])


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--tgm', required=True, action='append', type=Path)
    cli.add_argument('--dll', required=True, type=Path)
    cli.add_argument('--point', type=int, default=0, help='Zero-based point on the source structural grid')
    cli.add_argument('--out', required=True, type=Path)
    args = cli.parse_args()
    if args.point < 0:
        cli.error('--point must be nonnegative')
    cases = [measure(path, args.dll.resolve(strict=True), args.point) for path in args.tgm]
    with args.out.open('x', encoding='utf-8') as stream:
        json.dump(dict(method='Native endpoint comparison before and after independent display expansion. The '
            'linear adjoint concerns the synchronized zero-velocity static axial center only.', cases=cases),
            stream, indent=2, allow_nan=False)
        stream.write('\n')


if __name__ == '__main__':
    main()
