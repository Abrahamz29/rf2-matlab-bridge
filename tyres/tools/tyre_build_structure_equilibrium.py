"""Source-only Newton candidates with native structural convergence checks."""

import ctypes as ct
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path
from time import monotonic
from types import SimpleNamespace

import numpy as np
import scipy
from scipy.linalg import solve_banded
from scipy.linalg.lapack import get_lapack_funcs
from scipy.sparse.linalg import LinearOperator, gmres

from tyres.reconstruction.native_axisymmetric import NativeAxisymmetric
from tyres.reconstruction.qsa_patch_resident import (
    AdaptiveHistory, Config, DP, Initial, PatchContactProgress, ResidentPatch, View,
)
from tyres.reconstruction.qsa_structural_preparation_cache import StructuralPreparationCache
from tyres.tools.tyre_build_structure_mesh import load_source_preparation
from tyres.tools.tyre_build_backend import bind_backend, sha, source_calibration
from tyres.tools import tyre_build_native_sidecar, tyre_build_patch_static, tyre_build_structure_buffers
from tyres.tools import tyre_build_structure_observation, tyre_build_structure_storage
from tyres.tools.run_qsa_relaxation import write_checkpoint


def _time_left(deadline):
    remaining = deadline - monotonic()
    if remaining <= 0.0:
        raise ValueError("Structural candidate exceeded its time budget")
    return remaining


class StaticResidual:
    def __init__(self, adapter, deadline):
        self.calls = 0
        self.adapter = adapter
        self.deadline = deadline
        mesh = adapter.mesh
        shape = (mesh.sections, mesh.layers, mesh.profile_count, 3)
        self.positions = np.ctypeslib.as_array(
            adapter._state.positions, shape=(3 * adapter.count,)
        ).reshape(shape)
        self.forces = np.ctypeslib.as_array(
            adapter._state.forces, shape=(3 * adapter.count,)
        ).reshape(shape)
        self.source = self.positions[0].transpose(1, 0, 2).copy().ravel()
        self.settings = adapter._settings
        self.s = mesh.neighbor_sine
        self.c = mesh.neighbor_cosine
        self.n = mesh.profile_count
        self.l = mesh.layers
        self.stride = 3 * self.l
        self.nodes = np.arange(self.source.size) // self.stride
        self.local_rows = [
            np.flatnonzero(abs(self.nodes - p) <= 1) for p in range(self.n)
        ]

    def __call__(self, x):
        _time_left(self.deadline)
        self.calls += 1
        a = self.adapter
        p = x.reshape(self.n, self.l, 3).transpose(1, 0, 2)
        self.positions[0] = p
        for sector, sine in ((1, self.s), (-1, -self.s)):
            self.positions[sector, :, :, 0] = p[:, :, 0]
            self.positions[sector, :, :, 1] = p[:, :, 1] * self.c - p[:, :, 2] * sine
            self.positions[sector, :, :, 2] = p[:, :, 1] * sine + p[:, :, 2] * self.c
        # A zero-duration native step with counter at UINT32_MAX rebuilds every
        # corotated tetrahedron from the proposed geometry, without moving it.
        self.forces.fill(0.0)
        a._state.counter = 0xFFFFFFFF
        a._settings.time_scale = 0.0
        status = a.library.rf2_axisymmetric_step(
            ct.byref(a.mesh), ct.byref(a._settings), ct.byref(a._state)
        )
        if status:
            raise ValueError(f"Native force assembly rejected trial, status {status}")
        return self.forces[0].transpose(1, 0, 2).copy().ravel()

    def jacobian(self, x, f):
        # Coupling is local across adjacent profile nodes for all mechanical
        # terms. Global torque normalization is sampled in the physical residual,
        # so the colored band is an approximate Newton derivative for those loads.
        delta = 1.0e-8
        n = len(x)
        bw = 2 * self.stride - 1
        band = np.zeros((2 * bw + 1, n))
        for color in range(3 * self.stride):
            cols = np.arange(color, n, 3 * self.stride)
            xp = x.copy()
            xp[cols] += delta
            df = (self(xp) - f) / delta
            for col in cols:
                rows = self.local_rows[self.nodes[col]]
                band[bw + rows - col, col] = df[rows]
        return bw, band


def merit(f):
    a = np.linalg.norm(f.reshape(-1, 3), axis=1)
    return float(a.max() + a.mean())


def equilibrate(func, x, from_equilibrium, trajectory=None, max_iterations=35):
    f = func(x)
    history = [merit(f)]
    for iteration in range(max_iterations):
        if history[-1] < 2.0e-6:
            break
        bw, J = func.jacobian(x, f)
        dx = solve_banded((bw, bw), J, -f, check_finite=False)
        length = min(1.0, 0.0015 / max(abs(dx))) if from_equilibrium else 1.0
        objective = np.linalg.norm(f)
        for _ in range(14):
            trial = x + length * dx
            ft = func(trial)
            if from_equilibrium or np.linalg.norm(ft) < objective:
                break
            length *= 0.5
        else:
            break
        x, f = trial, ft
        history.append(merit(f))
        if trajectory is not None:
            trajectory.append(x.copy())
    return x, history


class PhysicalResidual:
    def __init__(self, resident, deadline):
        self.deadline = deadline
        self.cfg = resident.config
        self.core = resident.library.dll
        self.S, self.L, self.N = self.cfg.S, self.cfg.L, self.cfg.N
        num = self.S * self.L * self.N
        self.contact = np.zeros(num)
        self.v = np.zeros(num * 3)
        self.out = np.zeros(num * 3)
        self.recip = np.zeros(8)
        self.records = np.ctypeslib.as_array(
            resident.view.records, shape=(230 * self.cfg.cell_count,)
        ).copy()
        self.f = self.core["rf2_qsa_fast_force"]
        p = ct.c_void_p
        d = ct.c_double
        u = ct.c_uint32
        i = ct.c_int
        self.f.argtypes = (
            [i, i, i] + [p] * 4 + [d, u, d, p, u] + [p] * 11 + [d, d, d, i, p, p, p]
        )
        self.calls = 0

    def __call__(self, x):
        _time_left(self.deadline)
        self.calls += 1
        g = self.cfg
        err = self.f(
            g.N,
            g.L,
            g.S,
            x.ctypes.data,
            self.v.ctypes.data,
            g.m,
            g.g,
            g.cutoff,
            g.edge,
            g.fraction,
            g.loads,
            g.cell_count,
            g.indices,
            g.reference,
            g.scales,
            self.records.ctypes.data,
            g.maps,
            g.ends,
            g.links,
            g.anchor_targets,
            g.anchor_k,
            g.plane_k,
            g.normal,
            g.plane_offset,
            g.inner_pressure,
            g.outer_pressure,
            1,
            self.out.ctypes.data,
            self.contact.ctypes.data,
            self.recip.ctypes.data,
        )
        if err:
            raise ValueError(err)
        return self.out.copy()


class _PreparedPhysicalResidual:
    """Keep independently owned native scratch for each prescribed load vector."""

    def __init__(self, resident, deadline, library, workers, stack):
        self.resident, self.deadline = resident, deadline
        self.cfg = resident.config
        self.S, self.L, self.N = self.cfg.S, self.cfg.L, self.cfg.N
        self.dll, self.workers, self.stack = library.dll, workers, stack
        self.v = np.zeros(3 * resident.view.count)
        self.by_load = {}
        self.scalar = None
        self.calls = 0

    def _scratch(self):
        # A Fourier stencil temporarily zeros selected forces and torques.
        # Each C handle is admitted against its own full immutable load vector.
        loads = tuple(self.cfg.loads)
        if loads not in self.by_load:
            cfg = Config.from_buffer_copy(self.cfg)
            initial = Initial(0, 0xFFFFFFFF, 0, 0, 0., 0., 0., 1., 1.)
            handle = ct.c_void_p()
            source = self.resident.view
            if self.dll.rf2_patch_create(ct.byref(cfg), ct.byref(initial), source.positions,
                    source.velocities, source.forces, source.contact, source.records, ct.byref(handle)):
                raise ValueError("Static structural scratch allocation failed")
            self.stack.callback(self.dll.rf2_patch_destroy, handle)
            view = View()
            if (self.dll.rf2_patch_set_worker_count(handle, self.workers)
                    or self.dll.rf2_patch_get_view(handle, ct.byref(view))):
                raise ValueError("Static structural scratch setup failed")
            self.by_load[loads] = (
                handle, np.ctypeslib.as_array(view.forces, shape=(3 * view.count,)),
                np.ctypeslib.as_array(view.contact, shape=(view.count,)),
                np.ctypeslib.as_array(view.records, shape=(230 * view.cell_count,)),
            )
        return self.by_load[loads]

    def __call__(self, x):
        _time_left(self.deadline)
        self.calls += 1
        if self.scalar is None:
            try:
                handle, forces, self.contact, self.records = self._scratch()
                if self.dll.rf2_patch_static_force(handle, self.resident.view.count,
                                                    x.ctypes.data_as(DP), self.cfg.loads):
                    raise ValueError("Static structural assembly rejected the trial")
                return forces.copy()
            except (ValueError, MemoryError):
                self.scalar = PhysicalResidual(self.resident, self.deadline)
        force = self.scalar(x)
        self.contact, self.records = self.scalar.contact, self.scalar.records
        return force


class _ConfirmedRotationGroups:
    """Snapshot native rotations before workspace closure and expand groups on access."""

    def __init__(self, groups, records, cell_count):
        self.groups = groups
        native = np.ctypeslib.as_array(records, shape=(230 * cell_count,))
        self.rotations = native.reshape(cell_count, 10, 23)[:, :, :9].copy()

    def __len__(self):
        return len(self.groups)

    def _materialize(self):
        if self.rotations is not None:
            rotations = iter(self.rotations)

            def updated(cell):
                records = tuple(replace(record, rotation=tuple(row.tolist()))
                                for record, row in zip(cell.tetra_records, next(rotations), strict=True))
                return replace(cell, tetra_records=records)

            self.groups = tuple(tuple(updated(cell) for cell in group) for group in self.groups)
            self.rotations = None
        return self.groups

    def __iter__(self):
        return iter(self._materialize())

    def __getitem__(self, index):
        return self._materialize()[index]


def _confirmed_progress(trial):
    # Only an accepted terminal block can transfer an independently owned state.
    # A partial or unrefreshed workspace retains the ordinary adapter semantics.
    if not trial.recent_completion or not trial.recent_completion.complete or not trial.refreshes:
        return trial.materialize()
    trial._read_view()
    view = trial.view
    packed = trial.fast.packed
    ct.memmove(packed.records, view.records, ct.sizeof(packed.records))
    groups = _ConfirmedRotationGroups(trial.state.bulk_groups, view.records, view.cell_count)
    packed.groups = groups

    def vectors(pointer):
        values = iter(pointer[:3 * view.count])
        return tuple(zip(values, values, values))

    state = replace(trial.state, positions=vectors(view.positions), velocities=vectors(view.velocities),
                    forces=vectors(view.forces), bulk_groups=groups, ramp=view.control[0],
                    damping=view.control[1], patch_force=trial.feedback.patch_force,
                    width_parameter=trial.feedback.width_parameter, step_counter=view.status[4] & 0xFFFFFFFF)
    current, previous, prior, reference, stagnant = view.history
    history = AdaptiveHistory(int(current), previous, prior, reference, int(stagnant))
    trial.state, trial.refreshes = state, 0
    return PatchContactProgress(state, tuple(view.contact[:view.count]), history, trial.steps,
                                trial.recent_completion, "converged_block", trial.getter_calls)


class FourierTangent:
    def __init__(self, model, x):
        self.S, self.N, self.L = model.S, model.N, model.L
        if self.S < 5:
            raise ValueError("Fourier tangent requires five distinct circumferential stencil sectors")
        self.w = 3 * self.L
        self.n = self.w * self.N
        self.bw = 2 * self.w - 1
        theta = 2 * np.pi * np.arange(self.S) / self.S
        self.cos = np.cos(theta)[:, None, None]
        self.sin = np.sin(theta)[:, None, None]
        self.local_ids = np.arange(self.n)
        original = np.array(model.cfg.loads)
        model.cfg.loads[2:] = [0.0] * 8
        try:
            baseline = model(x)
            stencil = np.zeros((self.S, 2 * self.bw + 1, self.n))
            for col0 in range(3 * self.w):
                cols = np.arange(col0, self.n, 3 * self.w)
                cols_native = (cols // self.w) + (cols % self.w // 3) * self.N
                trial = x.copy()
                trial[3 * cols_native + cols % 3] += 1.0e-8
                delta = self.local(model(trial) - baseline) / 1.0e-8
                for col in cols:
                    rows = self.local_ids[
                        abs(self.local_ids // self.w - col // self.w) <= 1
                    ]
                    for ds in (-2, -1, 0, 1, 2):
                        stencil[ds, self.bw + rows - col, col] = delta[ds, rows]
            self.bands = np.fft.rfft(stencil, axis=0)
        finally:
            model.cfg.loads[:] = original.tolist()
        self.factors = None
        try:
            factor, self.backsolve = get_lapack_funcs(("gbtrf", "gbtrs"), (self.bands,))
            factors = []
            for band in self.bands:
                # LAPACK reserves the leading lower-band rows for pivot fill.
                ab = np.zeros((3 * self.bw + 1, self.n), dtype=band.dtype, order="F")
                ab[self.bw:] = band
                lu, pivots, status = factor(ab, self.bw, self.bw, overwrite_ab=True)
                if status:
                    break
                factors.append((lu, pivots))
            else:
                self.factors = factors
        except (ValueError, TypeError, MemoryError):
            pass

    def local(self, global_vector):
        p = global_vector.reshape(self.S, self.L, self.N, 3).transpose(0, 2, 1, 3)
        return np.stack(
            (
                p[..., 0],
                p[..., 1] * self.cos + p[..., 2] * self.sin,
                -p[..., 1] * self.sin + p[..., 2] * self.cos,
            ),
            axis=-1,
        ).reshape(self.S, self.n)

    def cartesian(self, loc):
        p = loc.reshape(self.S, self.N, self.L, 3)
        return np.ascontiguousarray(
            np.stack(
                (
                    p[..., 0],
                    p[..., 1] * self.cos - p[..., 2] * self.sin,
                    p[..., 1] * self.sin + p[..., 2] * self.cos,
                ),
                axis=-1,
            ).transpose(0, 2, 1, 3)
        ).ravel()

    def solve(self, f):
        rhs = np.fft.rfft(self.local(f), axis=0)
        if self.factors is not None:
            modes = np.empty_like(rhs)
            try:
                for k, (lu, pivots) in enumerate(self.factors):
                    solution, status = self.backsolve(lu, self.bw, self.bw, rhs[k,:,None].copy(),
                                                      pivots, overwrite_b=True)
                    if status:
                        raise ValueError("LAPACK band backsolve failed")
                    modes[k] = solution[:, 0]
            except (ValueError, TypeError):
                self.factors = None
        if self.factors is None:
            modes = np.array([solve_banded((self.bw, self.bw), band, vec, check_finite=False)
                              for band, vec in zip(self.bands, rhs)])
        return self.cartesian(np.fft.irfft(modes, n=self.S, axis=0))

    def product(self, v):
        rhs = np.fft.rfft(self.local(v), axis=0)
        vals = np.zeros_like(rhs)
        for offset in range(-self.bw, self.bw + 1):
            cols = np.arange(max(0, -offset), min(self.n, self.n - offset))
            vals[:, cols + offset] += (
                self.bands[:, self.bw + offset, cols] * rhs[:, cols]
            )
        return self.cartesian(np.fft.irfft(vals, n=self.S, axis=0))


class StructureEquilibrium:
    def __init__(self, *, retry_reduced_ramp=False):
        if type(retry_reduced_ramp) is not bool:
            raise ValueError("The reduced-ramp confirmation option must be boolean")
        self.retry_reduced_ramp = retry_reduced_ramp
        self.source = None
        self.structural_source = None
        self.checkpoint_writer = None
        self.static = None
        self.buffers = tyre_build_structure_buffers.StructureBuffers()
        self.observations = tyre_build_structure_observation.StructuralObservation(self.buffers)
        self.point = None
        self.unloaded = self.unloaded_mesh = self.tangent = None
        self.identity = dict(
            schemaVersion=1,
            method="banded_and_fourier_newton_with_native_confirmation",
            solverSha256=sha(Path(__file__)),
            buffersSha256=sha(tyre_build_structure_buffers.__file__),
            observationSha256=sha(tyre_build_structure_observation.__file__),
            numpyVersion=np.__version__,
            scipyVersion=scipy.__version__,
            axisGateSteps=1000,
            fullGateSteps=100,
            fallback="native_controller_from_original_start",
        )
        if retry_reduced_ramp:
            self.identity["experimentalReducedRampConfirmation"] = dict(
                retrySteps=100, maximumGateSteps=200, requiresNativeRampDecrease=True)

    def configure_source(self, core):
        self.source = load_source_preparation(core)
        self.structural_source = (tyre_build_structure_storage.StructureSource(self.source.library)
                                  if self.source is not None else None)
        self.checkpoint_writer = tyre_build_structure_storage.StructureCheckpointWriter.open(core)
        storage = dict(adapterSha256=sha(tyre_build_structure_storage.__file__),
                       loaderSha256=sha(tyre_build_native_sidecar.__file__))
        if self.checkpoint_writer is not None:
            storage["writer"] = self.checkpoint_writer.identity
        self.identity["structuralStorage"] = storage
        self.identity.pop("sourcePreparation", None)
        if self.source is not None:
            self.identity["sourcePreparation"] = self.source.identity
        self.identity.pop("staticResidual", None)
        try:
            self.static = tyre_build_patch_static.static_library(SimpleNamespace(path=core))
        except (OSError, ValueError, AttributeError):
            self.static = None
        if self.static is not None:
            self.identity["staticResidual"] = dict(
                binarySha256=self.static.binary_sha256, manifestSha256=self.static.manifest_sha256,
                adapterSha256=sha(tyre_build_patch_static.__file__),
                loaderSha256=sha(tyre_build_native_sidecar.__file__),
            )

    def calibrate(self, model, base):
        if self.source is None:
            return source_calibration(model, base)
        return self.source.calibrate(model, base)

    def preparation_cache(self, max_templates):
        if self.structural_source is None:
            return StructuralPreparationCache(max_templates)
        return self.structural_source.cache(max_templates)

    def bind_backend(self, pipeline, bulk):
        if self.structural_source is None:
            return bind_backend(pipeline, bulk)
        return self.buffers.bind(self.structural_source, pipeline, bulk)

    def write_checkpoint(self, path, state, **settings):
        if isinstance(state, tyre_build_structure_observation.NativeAxisView):
            state = state.materialize()
        groups = state.bulk_groups
        if (self.checkpoint_writer is not None and isinstance(groups, _ConfirmedRotationGroups)
                and groups.rotations is not None):
            try:
                return self.checkpoint_writer.write(path, state, groups.rotations, tuple(map(len, groups.groups)),
                                                    **settings)
            except (ValueError, MemoryError):
                pass
        return write_checkpoint(path, state, **settings)

    def observe(self, pipeline, case):
        return self.observations.observe(pipeline, case)

    @staticmethod
    def axis_observation_state(solver):
        return (tyre_build_structure_observation.NativeAxisView(solver),
                tuple(solver._state.contact[:solver.count]))

    def try_axis(
        self, point, case, pipeline, schedule, library, options, stats, *, deadline
    ):
        return self._attempt(
            self.axis,
            (point, case, pipeline, schedule, library, options),
            stats,
            deadline,
        )

    def try_full(
        self,
        point,
        resident,
        workspace,
        bind_options,
        schedule,
        workers,
        stats,
        *,
        deadline,
        max_steps=100,
    ):
        return self._attempt(
            self.full,
            (point, resident, workspace, bind_options, schedule, workers, max_steps),
            stats,
            deadline,
        )

    def _attempt(self, solve, args, stats, deadline):
        try:
            if _time_left(deadline) <= 1.0:
                raise ValueError("Insufficient time to check a structural candidate")
            result = solve(*args, stats, deadline)
        except (
            ValueError,
            ArithmeticError,
            RuntimeError,
            np.linalg.LinAlgError,
            MemoryError,
        ) as error:
            stats["reason"] = str(error) or type(error).__name__
            return None
        stats.update(status="accepted", reason=None)
        return result

    def axis(self, point, case, pipeline, schedule, library, options, stats, deadline):
        if case == 0:
            self.point = point
            self.unloaded = self.unloaded_mesh = self.tangent = None
        elif point != self.point or self.unloaded is None:
            raise ValueError("No certified unloaded seed in this invocation")
        fresh_mesh = self.structural_source is not None and any(
            pipeline.state.bulk_groups is mesh.groups for mesh in self.structural_source.meshes.values())
        adapter = self.buffers.axis if fresh_mesh else NativeAxisymmetric
        trial = adapter(library, pipeline.prepared, pipeline.state, pipeline.contact)
        func = StaticResidual(trial, deadline)
        x0 = func.source.copy() if case == 0 else self.unloaded.copy()
        x, history = equilibrate(func, x0, case != 0)
        err = merit(func(x))
        stats.update(
            method="axisymmetric_banded_newton",
            nonlinearIterations=len(history) - 1,
            forceAssemblies=func.calls,
            freshResidualN=err,
        )
        if not np.isfinite(err) or err > 2.0e-6:
            raise ValueError(
                "Fresh axisymmetric residual exceeds the experimental tolerance"
            )
        # Set the entire candidate mesh before running the native display schedule.
        trial.apply_display(7)
        full = func.positions.copy().ravel() if case == 0 else None
        trial._state.counter = pipeline.state.step_counter
        trial._state.ramp, trial._state.damping = (
            pipeline.state.ramp,
            pipeline.state.damping,
        )
        gate = schedule.axis(
            trial,
            pipeline.history,
            **options,
            max_steps=1000,
            max_seconds=_time_left(deadline),
        )
        stats.update(
            gateSteps=gate.steps,
            gateResidualN=None if gate.metric is None else gate.metric.combined_error,
        )
        if (
            gate.stopped != "converged_block"
            or gate.steps != 1000
            or not gate.metric
            or not gate.metric.complete
        ):
            raise ValueError(
                "Original 1000-step axisymmetric controller declined the candidate"
            )
        if case == 0:
            self.unloaded, self.unloaded_mesh = x.copy(), full
        return trial, gate

    def full(
        self,
        point,
        resident,
        workspace,
        bind_options,
        schedule,
        workers,
        max_steps,
        stats,
        deadline,
    ):
        if type(max_steps) is not int or max_steps < 100:
            raise ValueError("Insufficient step budget for a full native confirmation")
        if point != self.point or self.unloaded_mesh is None:
            raise ValueError("No certified unloaded seed in this invocation")
        with ExitStack() as scratch:
            model = (PhysicalResidual(resident, deadline) if self.static is None else
                     _PreparedPhysicalResidual(resident, deadline, self.static, workers, scratch))
            return self._full_candidate(model, workspace, bind_options, schedule, workers,
                                        max_steps, stats, deadline)

    def _full_candidate(self, model, workspace, bind_options, schedule, workers, max_steps,
                        stats, deadline):
        x = self.unloaded_mesh.copy()
        t = monotonic()
        if self.tangent is None:
            self.tangent = FourierTangent(model, x)
            stats["tangentSeconds"] = monotonic() - t
        else:
            stats["tangentSeconds"] = 0.0
        tangent = self.tangent
        krylov = []
        for step in range(15):
            force = model(x)
            err = merit(force)
            if not np.isfinite(err) or err > 1.0e5:
                raise ValueError("Nonfinite or excessive full-grid residual")
            if err < 2.0e-5:
                break
            if step == 0:
                dx = tangent.solve(-force)
            else:

                def product(vec):
                    direction = tangent.solve(vec)
                    size = 2.0e-9 / max(abs(direction).max(), 1.0e-30)
                    return (
                        model(x + size * direction) - model(x - size * direction)
                    ) / (2 * size)

                op = LinearOperator((x.size, x.size), matvec=product, dtype=float)
                inner = []
                values, info = gmres(
                    op,
                    -force,
                    restart=12,
                    maxiter=2,
                    rtol=0.035,
                    atol=0.0,
                    callback=lambda v: inner.append(float(v)),
                    callback_type="pr_norm",
                )
                if info != 0 or not np.all(np.isfinite(values)):
                    raise ValueError("Krylov convergence failed")
                krylov.append(len(inner))
                dx = tangent.solve(values)
            x += dx * min(1.0, 0.0015 / max(abs(dx).max(), 1.0e-30))
        force = model(x)
        err = merit(force)
        stats.update(
            method="full_fourier_newton_gmres",
            nonlinearIterations=step,
            krylovIterations=krylov,
            forceAssemblies=model.calls,
            freshResidualN=err,
        )
        if not np.isfinite(err) or err > 2.0e-5:
            raise ValueError(
                "Fresh full-grid residual exceeds the experimental tolerance"
            )
        # The candidate owns a second workspace. The ordinary solver and its
        # initial records remain available until the candidate gate succeeds.
        with ResidentPatch(workspace, **bind_options) as trial:
            def apply_static_candidate():
                # The native block swaps its active buffers. Read its current
                # view on every application and preserve all regulator state.
                for dest, array in (
                    (trial.view.positions, x),
                    (trial.view.velocities, model.v),
                    (trial.view.forces, force),
                    (trial.view.contact, model.contact),
                    (trial.view.records, model.records),
                ):
                    ct.memmove(dest, array.ctypes.data, array.nbytes)

            apply_static_candidate()
            trial.set_worker_count(workers)
            expected_steps = 100
            gate = schedule.workspace(
                trial, max_steps=100, max_seconds=_time_left(deadline)
            )
            if self.retry_reduced_ramp:
                first = gate.last_metric
                initial_ramp = bind_options["state"].ramp
                native_ramp = trial.view.control[0]
                stats.update(firstGateSteps=gate.steps, firstGateResidualN=None if first is None else first.combined_error,
                             initialRamp=initial_ramp, rampAfterFirstGate=native_ramp, retryGateSteps=0)
                if (max_steps >= 200 and gate.steps == 100 and gate.stopped == "step_limit"
                        and first is not None and not first.complete and 0. < native_ramp < initial_ramp):
                    apply_static_candidate()
                    gate = schedule.workspace(trial, max_steps=100, max_seconds=_time_left(deadline))
                    expected_steps = 200
                    stats.update(retryGateSteps=gate.steps-100, rampAfterRetry=trial.view.control[0])
            metric = gate.last_metric
            stats.update(
                gateSteps=gate.steps,
                gateResidualN=None if metric is None else metric.combined_error,
            )
            if (
                gate.stopped != "converged_block"
                or gate.steps != expected_steps
                or not metric
                or not metric.complete
            ):
                raise ValueError(
                    "Original full-grid controller declined the candidate"
                )
            return gate, _confirmed_progress(trial)
