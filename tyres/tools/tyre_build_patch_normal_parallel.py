"""Synchronous, separately bound normal-Patch RHS solves on one qualified MID factor."""
from concurrent.futures import ThreadPoolExecutor, wait
from time import monotonic

from tyres.tools import tyre_build_timeline as trace
from tyres.tools.tyre_build_patch_observation import TESTS_PER_CASE
from tyres.tools.tyre_build_patch_normal_runtime import job_owns_runtime, qualified_runtime, single_threaded_blas
from tyres.tools.tyre_build_patch_static_pool import normal_group_fits


_CASE_SECONDS = .6
_BIND_ERRORS = (ValueError, TypeError, AttributeError, OSError, MemoryError)
_TEAM_ERRORS = (*_BIND_ERRORS, RuntimeError)


@trace.traced("normal.bind_group")
def _bind_group(session, pool, ordinals, target_at, source_force, deadline, numerical_errors):
    bound = []
    try:
        for ordinal in ordinals:
            if monotonic() >= deadline:
                return None, "binding_deadline"
            try:
                target = target_at(ordinal)
            except numerical_errors:
                continue
            if target is None:
                continue
            residual = pool.bind(session, target, source_force.np, dict(forceCalls=0, factorizations=0),
                                 deadline, type(source_force))
            if residual is None:
                return None, "unavailable_workspace"
            bound.append((ordinal, residual))
    finally:
        # A failed bind or park may close every slot. No consumer is running yet.
        pool.park()
    live = {id(slot.residual) for slot in pool.slots.values()}
    handles = {residual.static.handle.value for _, residual in bound}
    if (len(bound) < 2 or None in handles or len(handles) != len(bound)
            or any(id(residual) not in live for _, residual in bound)):
        return None, "unavailable_or_aliased_workspace"
    return bound, None


def _solve_group(pool, bound, workers, point, graph, factor, deadline, broyden, coefficient_digest,
                 numerical_errors):
    def solve(ordinal, residual):
        case, depth = divmod(ordinal, TESTS_PER_CASE)
        with trace.test(ordinal, case, depth), trace.span("normal.worker"):
            residual.start = point
            x, _, _ = broyden(residual, graph, factor, deadline=min(deadline, monotonic() + _CASE_SECONDS),
                              updates=24)
            x.flags.writeable = False
            digest = coefficient_digest(residual)
            trace.mark("normal.ready", force_calls=getattr(residual, "diagnostics", {}).get("forceCalls"))
            return ordinal, (digest, x)

    lanes = min(4, workers // 2, len(bound))
    predictions = {}
    with ThreadPoolExecutor(max_workers=lanes) as executor:
        for offset in range(0, len(bound), lanes):
            if monotonic() >= deadline:
                break
            wave = bound[offset:offset + lanes]
            team_size = workers // len(wave)
            futures = []
            try:
                for _, residual in wave:
                    residual.static.set_worker_count(team_size)
                for ordinal, residual in wave:
                    if monotonic() < deadline:
                        case, depth = divmod(ordinal, TESTS_PER_CASE)
                        trace.mark("normal.release", ordinal=ordinal, case=case, depth=depth, lanes=team_size)
                        futures.append(executor.submit(solve, ordinal, residual))
                for future in futures:
                    try:
                        ordinal, prediction = future.result()
                        predictions[ordinal] = prediction
                        case, depth = divmod(ordinal, TESTS_PER_CASE)
                        trace.mark("normal.retrieve", ordinal=ordinal, case=case, depth=depth)
                    except numerical_errors:
                        continue
            finally:
                # This also drains a partial wave if allocating a thread fails.
                wait(futures)
                try:
                    for _, residual in wave:
                        residual.static.set_worker_count(1)
                except _TEAM_ERRORS as error:
                    pool.close()
                    raise ValueError("Could not park the completed prediction team") from error
    return predictions


def try_predictions(session, pool, ordinals, target_at, point, source_force, graph, factor, deadline,
                    diagnostics, *, broyden, coefficient_digest, numerical_errors):
    """Return None for the ordinary serial path; missing individual hints keep its native fallback."""
    if (pool is None or session.workers < 4 or len(ordinals) < 2 or not job_owns_runtime()
            or getattr(session, "_normal_parallel_unavailable", False)
            or deadline - monotonic() < _CASE_SECONDS):
        return None
    if not normal_group_fits(source_force.fast.count, source_force.config.cell_count, len(ordinals)):
        diagnostics["pooledRhsReason"] = "pool_capacity"
        return None
    runtime = qualified_runtime()
    if (runtime is None or type(factor) is not runtime[1] or factor.shape != (point.size, point.size)
            or point.dtype != source_force.np.float64):
        diagnostics["pooledRhsReason"] = "unqualified_runtime"
        return None
    try:
        bound, reason = _bind_group(session, pool, ordinals, target_at, source_force, deadline, numerical_errors)
        if bound is None:
            diagnostics["pooledRhsReason"] = reason
            if reason != "binding_deadline":
                session._normal_parallel_unavailable = True
            return None
        with single_threaded_blas(runtime):
            try:
                predictions = _solve_group(pool, bound, session.workers, point, graph, factor, deadline,
                                           broyden, coefficient_digest, numerical_errors)
            except RuntimeError as error:
                # Optional thread/native team setup failed. The executor has joined.
                raise ValueError("Cannot run the normal prediction team") from error
    except _BIND_ERRORS:
        diagnostics["pooledRhsReason"] = "team_setup_failed"
        session._normal_parallel_unavailable = True
        return None
    diagnostics.update(pooledRhsConcurrent=True, pooledRhsEntries=len(bound),
                       pooledRhsForegroundWorkers=session.workers, pooledRhsReason="parallel")
    return predictions
