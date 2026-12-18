"""Process-local, authenticated Patch preparation and resident continuation.

This is an additive integration helper, not a new checkpoint/report format.
Construct once per process; ``prepare`` returns the original per-test provenance
and ``open_test``/``advance`` retain C work areas across bounded invocations.
Persist each returned progress with the existing V6 writer/report code. After
persisting a terminal result, close the test and pass that result to ``prepare``.
A new process must construct a new helper and use ``prepare(resume=...)``: no
serialized cache or in-memory state bypasses the existing admission routines.

Closing a test parks its native workspace. Opening the successor uses the
public reset API to retain all C arenas, including prepared bulk coefficients.
The immutable static arrays for the new test are separately prepared; the old
arrays stay alive until reset succeeds. Leaving the context frees the workspace.
"""
from __future__ import annotations

from array import array
from collections import OrderedDict
from dataclasses import asdict, dataclass, replace
import hashlib
import itertools
import json
import math
from pathlib import Path
import sys
from time import monotonic
from types import MappingProxyType

from tyres.tools import tyre_build_grid_patch as legacy
from tyres.tools.tyre_build_grid_patch_packing import CachedPatchBulkBatch
from tyres.tools.tyre_build_patch_terminal import converged_progress
from tyres.reconstruction.qsa_patch_preparation_cache import PatchPreparationCache
from tyres.reconstruction.qsa_patch_resident import MAX_WORKERS, ResidentPatch, StructuralResidentPatch
from tyres.reconstruction.qsa_patch_warm_start_v1 import _positions, PatchWarmStart, patch_auto_id


def _freeze(value):
    if isinstance(value, dict):
        return MappingProxyType({key: _freeze(item) for key, item in value.items()})
    if isinstance(value, list):
        return tuple(_freeze(item) for item in value)
    return value


def _fingerprints(path, folder):
    meta = (folder / "manifest.json").read_bytes()
    payload = legacy._checkpoint_state_file(folder, json.loads(meta))
    if payload.name == "state.bin" and payload.stat().st_size > legacy._BINARY_CHECKPOINT_MAX_BYTES:
        raise ValueError("Binary Patch payload size bound")
    return (legacy.sha(path), hashlib.sha256(meta).hexdigest(), legacy.sha(payload),
            legacy.sha(folder / "control.json"))


def _xyz_digest(rows):
    words = array("d", itertools.chain.from_iterable(rows))
    if sys.byteorder != "little":
        words.byteswap()
    return hashlib.sha256(words).hexdigest()


@dataclass(frozen=True)
class _Coordinates:
    rows: tuple
    digest: str

    @classmethod
    def verified(cls, positions):
        rows = _positions(positions, name="Patch coordinates")
        return cls(rows, _xyz_digest(rows))


def _select_verified(case, test, structural_count, fresh, latest, earlier):
    """Canonical native-order sequence; predecessor IDs and V6 files are verified by prepare."""
    auto_id = patch_auto_id(case, test, structural_test_count=structural_count)
    proof = dict(case=case, test=test, requested_auto_id=auto_id, structural_test_count=structural_count,
                 node_count=len(fresh.rows), fresh_sha256=fresh.digest, native_route="0x14099f260.c:2343-2501")
    if test == 0:
        return PatchWarmStart(fresh.rows, "fresh_test0",
                              dict(proof, branch="fresh_test0", selected_sha256=fresh.digest, cache_used=False))
    if latest is None or latest.row[1]["ordinal"] != auto_id - structural_count - 1:
        raise ValueError("Latest terminal ID must be the immediate predecessor")
    current = latest.coordinates
    if len(current.rows) != len(fresh.rows):
        raise ValueError("Latest terminal position count differs from reset mesh")
    prior = earlier.coordinates if earlier is not None else None
    index_valid = earlier is not None and earlier.row[1]["ordinal"] == latest.row[1]["ordinal"] - 1
    shape_valid = prior is not None and len(prior.rows) == len(fresh.rows)
    if index_valid and shape_valid:
        # Keep the separate binary64 multiplication and subtraction, including signed zeros.
        rows = tuple((2.0 * a[0] - b[0], 2.0 * a[1] - b[1], 2.0 * a[2] - b[2])
                     for a, b in zip(current.rows, prior.rows, strict=True))
        if not all(map(math.isfinite, itertools.chain.from_iterable(rows))):
            raise ValueError("Extrapolated Patch position is nonfinite")
        branch, selected = "extrapolated_two_terminal", _Coordinates(rows, _xyz_digest(rows))
    else:
        branch = "restored_latest_test1" if test == 1 else "restored_latest_cache_fallback"
        selected = current
    proof.update(branch=branch, cache_used=True, latest_auto_id=auto_id - 1, latest_sha256=current.digest,
                 previous_auto_id=structural_count + earlier.row[1]["ordinal"] if earlier else None,
                 previous_sha256=prior.digest if prior else None, cache_index_valid=index_valid,
                 cache_shape_valid=shape_valid, selected_sha256=selected.digest)
    return PatchWarmStart(selected.rows, branch, proof)


@dataclass(frozen=True)
class _Terminal:
    row: tuple
    state: object
    fingerprints: tuple
    coordinates: _Coordinates

    @classmethod
    def verified(cls, row, positions, ramp, damping, fingerprints):
        coordinates = _Coordinates.verified(positions)
        state = MappingProxyType(dict(positions=coordinates.rows, ramp=ramp, damping=damping))
        return cls(row, state, fingerprints, coordinates)


@dataclass(frozen=True)
class PreparedContact:
    """Existing seven preparation outputs plus admitted resume state/control."""
    prepared: object
    settings: dict
    sweep: dict
    state: object
    history: object
    provenance: dict
    position_proof: dict
    contact: tuple
    steps: int
    previous_getters: int
    resumed_manifest_sha256: str | None


class TangentialPatchWorkspace(StructuralResidentPatch):
    step_limit = legacy.TANGENTIAL_STEP_LIMIT


class ResidentGridPatch:
    """Single-threaded owner of one admitted grid and at most one live test.

    Existing source objects and prepared objects must not be mutated by callers.
    The terminal cache holds immutable successor coordinates and controls.
    Every cache hit hashes the four durable files. States written by this
    process enter the cache with the writer's digests and need no gzip decoding.
    A fresh process verifies and decodes the checkpoint from disk.
    """

    def __init__(self, structural_result, library, *, workers=1, start_policy="reference",
                 short_patch_confirmation=False, use_structural_time_scale=False, time_scale_override=None):
        if type(workers) is not int or not 1 <= workers <= MAX_WORKERS:
            raise ValueError(f"Patch workers must be an integer in 1..{MAX_WORKERS}")
        self.source = legacy.admit_structure(structural_result, library, start_policy=start_policy,
                                             short_patch_confirmation=short_patch_confirmation,
                                             use_structural_time_scale=use_structural_time_scale,
                                             time_scale_override=time_scale_override)
        if workers > self.source.workspace.max_workers:
            raise ValueError(f"Patch worker count exceeds this native library's limit of {self.source.workspace.max_workers}")
        self.start_policy = start_policy
        self.equilibrium = None
        self._fast_binding = None
        self._reserve_temperature_owners = start_policy == "equilibrium" and self.source.preparation is not None
        if start_policy == "equilibrium":
            from tyres.tools.tyre_build_patch_equilibrium import PatchEquilibriumSolver
            self.equilibrium = PatchEquilibriumSolver(include_tangential=True)
            if self.source.preparation is not None:
                from tyres.tools.tyre_build_patch_fast_binding import PatchFastBinding
                self._fast_binding = PatchFastBinding()
        elif start_policy == "continuation":
            solver_libraries = self.source.identity["patchSolverLibraries"]
            if solver_libraries["numpy"] is not None and solver_libraries["scipy"] is not None:
                from tyres.tools.tyre_build_patch_continuation import PatchContinuationSolver
                self.equilibrium = PatchContinuationSolver(include_tangential=True)
        self._preparation = PatchPreparationCache(self.source.grid.model, self.source.grid.profiles,
                                                 source_preparation=self.source.preparation)
        self._workers = workers
        self._identity = json.dumps(self.source.identity, sort_keys=True)
        self._base = json.dumps(self.source.base, sort_keys=True)
        self._terminals = {}
        self._fresh_origin = self._fresh_coordinates = None
        self._published_fingerprints = {}
        self._packed_meshes = OrderedDict()
        self._bulk = None
        self._resident = None
        self._parked = None
        self._prepared = None
        self._prior_getters = 0
        self._schedule = None
        if hasattr(self.source.workspace.dll, "rf2_qsa_schedule_workspace"):
            from tyres.reconstruction.native_structural_schedule import NativeStructuralSchedule
            self._schedule = NativeStructuralSchedule(self.source.workspace.path)
        self.stats = dict(structural_admissions=1, terminal_decodes=0, terminal_publications=0,
                          terminal_cache_hits=0, native_creates=0, native_resets=0,
                          native_advances=0, native_workers=workers,
                          preparation_hits=0, preparation_misses=0)

    @property
    def workers(self):
        return self._workers

    def set_workers(self, workers):
        """Adjust the native lane count between tests."""
        limit = self.source.workspace.max_workers
        if (self._resident is not None or type(workers) is not int or
                not 1 <= workers <= limit):
            raise ValueError(f"An idle Patch session and 1..{limit} workers are required")
        if workers != self._workers and self._parked is not None:
            self._parked.set_worker_count(workers)
        self._workers = workers
        self.stats["native_workers"] = workers

    terminal_fingerprints = staticmethod(_fingerprints)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close_test(release=True)
        if self._fast_binding is not None:
            self._fast_binding.clear()
        pool = getattr(self, "_normal_prediction_pool", None)
        if pool is not None:
            pool.close()

    def _check_source(self):
        if (json.dumps(self.source.identity, sort_keys=True) != self._identity or
                json.dumps(self.source.base, sort_keys=True) != self._base):
            raise ValueError("The admitted grid identity or base controls were mutated")

    def terminal(self, path, *, expected_link=None):
        """Authenticate a terminal result and retain its immutable deformation."""
        self._check_source()
        path = Path(path).resolve(strict=True)
        retained = self._terminals.get(path)
        if retained is not None:
            if _fingerprints(path, retained.row[2]) != retained.fingerprints:
                raise ValueError("A cached terminal report or checkpoint changed")
            self.stats["terminal_cache_hits"] += 1
        else:
            row = legacy._read_test(path, self.source, terminal=True)
            before = _fingerprints(path, row[2])
            if self._published_fingerprints.get(path, before) != before:
                raise ValueError("A published terminal report or checkpoint changed")
            # Bind the parsed report/control to the before/after digest window.
            row = legacy._read_test(path, self.source, terminal=True)
            state = legacy._terminal_positions(row, self.source)
            if _fingerprints(path, row[2]) != before:
                raise ValueError("Terminal files changed during admission")
            retained = _Terminal.verified((row[0], _freeze(row[1]), row[2], _freeze(row[3])),
                state["positions"], state["ramp"], state["damping"], before)
            self.stats["terminal_decodes"] += 1
        link = dict(report=str(path), reportSha256=retained.fingerprints[0],
                    manifestSha256=retained.row[1]["checkpointManifestSha256"])
        if expected_link is not None and dict(expected_link) != link:
            raise ValueError("Patch predecessor report or manifest digest changed")
        self._retain(retained)
        return retained

    def _retain(self, retained):
        self._terminals[retained.row[0]] = retained
        while len(self._terminals) > 2:
            oldest = min(self._terminals, key=lambda key: self._terminals[key].row[1]["ordinal"])
            del self._terminals[oldest]

    def remember_published(self, receipt, path, report, report_sha):
        """Bind an in-process solved state to the exact bytes published by its writer."""
        self._check_source()
        path = Path(path).resolve(strict=True)
        row = legacy._read_test(path, self.source, terminal=True)
        progress = receipt.progress
        state = progress.state
        count = len(self.source.grid.reference["positions"])
        io = getattr(self.source.workspace, "fast_io", None)
        if io is not None and io.has_reductions and isinstance(state, legacy.ConfirmedState):
            completion = io.completion(state.force_bytes, self.source.grid.total_mass, count)
        else:
            completion = legacy.completion_metric(state.forces, total_mass=self.source.grid.total_mass,
                                                  full_state_count=count)
        if (row[1] != report or row[2] != receipt.directory
                or report["checkpointManifestSha256"] != receipt.manifest_sha256
                or report["patchSteps"] != progress.steps or state.step_counter != progress.steps - 1
                or tuple(state.masses) != tuple(self.source.grid.reference["masses"])
                or len(state.positions) != count or tuple(row[3]["contact"]) != progress.contact
                or row[3]["adaptive_history"] != asdict(progress.history)
                or not completion.complete or asdict(completion) != report["completion"]
                or not all(math.isfinite(x) and 0 <= x <= 1 for x in (state.ramp, state.damping))):
            raise ValueError("Invalid completed numerical handoff")
        # A concurrent internally consistent replacement cannot change these
        # digests, captured from the writer before publication.
        stamps = (report_sha, receipt.manifest_sha256, receipt.state_sha256, receipt.control_sha256)
        if _fingerprints(path, row[2]) != stamps:
            raise ValueError("Published terminal files changed before cache admission")
        self._published_fingerprints[path] = stamps
        frozen = (path, _freeze(row[1]), row[2], _freeze(row[3]))
        self._retain(_Terminal.verified(frozen, state.positions, state.ramp, state.damping, stamps))
        self.stats["terminal_publications"] += 1
        if self.equilibrium is not None:
            self.equilibrium.remember_terminal(self, path, report, report_sha)

    def _linked(self, link):
        if not isinstance(link, (dict, MappingProxyType)) or set(link) != {
                "report", "reportSha256", "manifestSha256"}:
            raise ValueError("A consecutive Patch predecessor link is required")
        return self.terminal(link["report"], expected_link=link)

    def _test_inputs(self, ordinal, base):
        case, test = divmod(ordinal, legacy.TESTS_PER_CASE)
        prepared, settings, sweep = self._preparation.prepare(base, case=case, test=test,
            normal=legacy.PLANE_NORMAL)
        if self._reserve_temperature_owners and self.source.preparation.meshes:
            # Normal predictions can visit every temperature during the very first test.
            # The prepared templates already own the Python cell groups; retain only
            # up to 32 MiB of additional constructor arrays for those same groups.
            import ctypes
            source = self.source.preparation
            mesh = next(iter(source.meshes.values()))
            names = ("indices", "reference", "scales", "maps", "records", "ends")
            packed_bytes = sum(ctypes.sizeof(getattr(mesh, name)) for name in names)
            temperatures = {condition[1] for condition in self.source.grid.patch_conditions}
            slots = max(0, len(temperatures) - source.capacity)
            source.capacity += min(slots, (32 * 1024**2) // packed_bytes)
            self._reserve_temperature_owners = False
        self.stats['preparation_hits'] = self._preparation.hits
        self.stats['preparation_misses'] = self._preparation.misses
        return prepared, settings, sweep

    def prepare_case_proposal(self, ordinal, latest, earlier):
        """Prepare local C work from the source grid and the same case's solved tests."""
        self._check_source()
        if self._resident is not None or not 0 <= ordinal < legacy.TOTAL:
            raise ValueError("A proposal needs an idle workspace and a valid Patch test")
        case, test = divmod(ordinal, legacy.TESTS_PER_CASE)
        if (latest is None) != (test == 0) or (earlier is None) != (test < 2):
            raise ValueError("A proposal needs its own consecutive same-case endpoints")
        base = self.source.base
        history = legacy.AdaptiveHistory(0, 0., 0., 0., 0)
        if latest is not None:
            base = {**base, "ramp": latest.state.ramp, "damping": latest.state.damping}
            history = latest.history
        prepared, settings, sweep = self._test_inputs(ordinal, base)
        count = self.source.identity["structuralTests"]
        cache = None if latest is None else legacy.PatchPositionCache(count + ordinal - 1, latest.state.positions,
            count + ordinal - 2 if earlier is not None else None, earlier.state.positions if earlier is not None else None)
        selected = legacy.select_patch_start_positions(case=case, test=test,
            structural_test_count=count, fresh_positions=prepared.state.positions, cache=cache)
        # An empty provenance means this preparation cannot publish a V6.
        self._prepared = PreparedContact(prepared, settings, sweep,
            replace(prepared.state, positions=selected.positions), history, {},
            selected.proof, prepared.plane_magnitudes, 0, 0, None)
        return self._prepared

    def prepare(self, *, previous_report=None, resume=None):
        """Reproduce legacy preparation, reusing only authenticated prior states."""
        if self._resident is not None:
            raise ValueError("Close the current native test before preparing another")
        self._check_source()
        source = self.source
        retained = None
        if resume is not None:
            path = Path(resume).resolve(strict=True)
            retained = legacy._read_test(path.parent / "result.json" if path.is_dir() else path,
                                         source, terminal=False)
            if path.is_dir() and retained[2] != path:
                raise ValueError("Partial Patch report points to a different checkpoint")
            link = retained[1]["provenance"]["previous"]
            if previous_report is not None and (link is None or
                    Path(previous_report).resolve(strict=True) != Path(link["report"])):
                raise ValueError("Explicit predecessor differs from the partial Patch report")
            previous = self._linked(link) if link is not None else None
        else:
            previous = self.terminal(previous_report) if previous_report is not None else None
        ordinal = previous.row[1]["ordinal"] + 1 if previous else 0
        if ordinal >= legacy.TOTAL:
            raise ValueError("The final Patch test has no successor")
        case, test = divmod(ordinal, legacy.TESTS_PER_CASE)
        base, history = source.base, source.history
        if previous:
            history = legacy.AdaptiveHistory(**previous.row[3]["adaptive_history"])
            base = {**base, "ramp": previous.state["ramp"], "damping": previous.state["damping"]}
        earlier = self._linked(previous.row[1]["provenance"]["previous"]) if test >= 2 else None
        if earlier and earlier.row[1]["ordinal"] != ordinal - 2:
            raise ValueError("Warm position cache is not consecutive")
        prepared, settings, sweep = self._test_inputs(ordinal, base)
        fresh = prepared.state.positions
        if self._fresh_coordinates is None or self._fresh_origin is not fresh:
            self._fresh_coordinates = _Coordinates.verified(fresh)
            # Only exact immutable source tuples may reuse a previous validation.
            self._fresh_origin = fresh if type(fresh) is tuple and all(type(row) is tuple for row in fresh) else None
        selected = _select_verified(case, test, source.identity["structuralTests"],
                                    self._fresh_coordinates, previous, earlier)
        # Source preparation can take time; recheck the files supplying ancestry
        # before emitting its unchanged legacy link/provenance.
        if previous:
            self.terminal(previous.row[0])
        provenance = dict(grid=source.identity, tgm_sha256=source.grid.model.sha256, ordinal=ordinal,
            previous=legacy._link(*previous.row[:2]) if previous else None,
            settingsSha256=legacy.settings_digest(settings),
            selectedPositionsSha256=selected.proof["selected_sha256"], positionBranch=selected.branch,
            initializedAdaptiveCounter=history.counter)
        limit = self.step_limit(ordinal)
        if limit != legacy.STEPS_PER_TEST:
            provenance["patchStepLimit"] = limit
        state = replace(prepared.state, positions=selected.positions)
        contact, steps, previous_getters, resumed_sha = prepared.plane_magnitudes, 0, 0, None
        entry = PreparedContact(prepared, settings, sweep, state, history, provenance,
                                selected.proof, contact, steps, previous_getters, resumed_sha)
        if retained:
            retained_provenance = retained[1]["provenance"]
            checkpoint_provenance = dict(entry.provenance, grid=retained_provenance["grid"])
            if "patchStepLimit" in retained_provenance:
                checkpoint_provenance["patchStepLimit"] = retained_provenance["patchStepLimit"]
            else:
                checkpoint_provenance.pop("patchStepLimit", None)
            state, contact, history, steps = legacy.load(retained[2], prepared.state,
                                                       expected_provenance=checkpoint_provenance)
            if steps >= limit:
                raise ValueError("The unconverged Patch test reached its step limit")
            entry = replace(entry, state=state, contact=contact, history=history, steps=steps,
                            previous_getters=retained[1]["totalGetterCalls"],
                            resumed_manifest_sha256=retained[1]["checkpointManifestSha256"])
        self._prepared = entry
        return self._prepared

    def step_limit(self, ordinal):
        return legacy.patch_step_limit(self.source.identity, ordinal)

    def native_arguments(self, prepared):
        # Repacking the previous fast.packed would invalidate its borrowed
        # buffers before reset can validate/commit. Keep both graphs alive here.
        mesh = None
        if self.source.preparation is not None:
            mesh = next((item for item in self.source.preparation.meshes.values()
                         if item.groups is prepared.state.bulk_groups), None)
        # A V6 resume can carry refreshed cell rotations. Only the exact initial
        # group object owns the constructor's packed records.
        bulk = mesh.private_copy() if mesh is not None else CachedPatchBulkBatch(
            legacy.NATIVE / "rf2_bulk_batch.dll", self._packed_meshes)
        inputs = {**prepared.prepared.assembly_inputs, "bulk_batch_kernel": bulk}
        path = legacy.NATIVE / "rf2_qsa_fast.dll"
        if self._fast_binding is not None and mesh is not None and prepared.resumed_manifest_sha256 is None:
            fast = self._fast_binding.bind(path, mesh, prepared.state, inputs)
        else:
            fast = legacy.FastQsaBackend(path, state=prepared.state, assembly_inputs=inputs)
        settings = prepared.settings
        arguments = dict(fast=fast,
            state=prepared.state, contact=prepared.contact, history=prepared.history, steps=prepared.steps,
            gas=prepared.prepared.gas, step_factor=settings["step_factor"],
            time_scale_s=settings["time_scale_s"], goal_load_n=settings["goal_load_n"])
        return bulk, arguments

    def open_test(self, prepared):
        """Bind/reset once per test, retaining C allocation across successors."""
        if prepared is not self._prepared or self._resident is not None:
            raise ValueError("Only the current admitted preparation can open a test")
        self._check_source()
        ordinal = prepared.position_proof["requested_auto_id"] - self.source.identity["structuralTests"]
        solver = {
            ResidentPatch.step_limit: ResidentPatch,
            StructuralResidentPatch.step_limit: StructuralResidentPatch,
            TangentialPatchWorkspace.step_limit: TangentialPatchWorkspace,
        }[self.step_limit(ordinal)]
        if self._parked is not None and type(self._parked) is not solver:
            self.close_test(release=True)
        bulk, arguments = self.native_arguments(prepared)
        if self._parked is None:
            self._resident = solver(self.source.workspace, **arguments)
            self._resident.set_worker_count(self._workers)
            self.stats["native_creates"] += 1
        else:
            self._parked.reset(**arguments)
            self._resident, self._parked = self._parked, None
            self.stats["native_resets"] += 1
        self._bulk = bulk
        self._prior_getters = prepared.previous_getters

    @property
    def total_getter_calls(self):
        return self._prior_getters + (self._resident.getter_calls if self._resident else 0)

    def advance(self, *, max_steps=10000, max_seconds=120., for_publication=False):
        """Return a V6-writable progress; getter_calls counts this invocation only."""
        resident = self._resident
        if resident is None:
            raise ValueError("Open an admitted test first")
        if (type(max_steps) is not int or not 1 <= max_steps <= resident.step_limit or
                type(max_seconds) not in (int, float) or not math.isfinite(max_seconds) or
                not 1 <= max_seconds <= 7200):
            raise ValueError("Bounded resident Patch step and time limits required")
        if resident.steps >= resident.step_limit or (resident.recent_completion and resident.recent_completion.complete):
            raise ValueError("The current test is terminal and cannot advance")
        first, getters, started = resident.steps, resident.getter_calls, monotonic()
        limit, stopped = min(resident.step_limit, first + max_steps), "step_limit"
        if self._schedule is not None:
            stage = self._schedule.workspace(resident, max_steps=limit-first, max_seconds=max_seconds)
            stopped = stage.stopped
            self.stats["native_advances"] += 1
        else:
            while resident.steps < limit:
                if resident.steps > first and monotonic() - started >= max_seconds:
                    stopped = "wall_time_limit"
                    break
                block = resident.advance(min(100, limit - resident.steps))
                self.stats["native_advances"] += 1
                if block.completion and block.completion.complete:
                    break
        progress = None
        if for_publication and resident.recent_completion and resident.recent_completion.complete:
            progress = converged_progress(resident)
        if progress is None:
            progress = resident.materialize(stopped=stopped)
        return replace(progress, getter_calls=resident.getter_calls - getters)

    def close_test(self, *, release=False):
        """Park between tests; release=True also frees all retained C arenas."""
        if self._resident is not None:
            self._prior_getters += self._resident.getter_calls
            self._parked = self._resident
            self._resident = None
        if release and self._parked is not None:
            self._parked.close()
            self._parked = None
            self._bulk = None
