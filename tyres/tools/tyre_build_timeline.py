"""Optional Ultra-Fast diagnostics. Trace timestamps share the system monotonic clock."""

from contextlib import contextmanager, nullcontext
from contextvars import ContextVar
from functools import lru_cache, wraps
import json
import os
from pathlib import Path
from threading import get_native_id
from time import monotonic_ns, process_time_ns, thread_time_ns


_session = None
_patch = ContextVar("timeline_patch", default=None)
_off = nullcontext()


@contextmanager
def capture(directory, role):
    """Keep process-local journals so tracing never stalls a candidate pipe."""
    global _session
    if directory is None:
        yield
        return
    if _session is not None:
        raise RuntimeError("Only one Ultra-Fast trace is supported per process")
    directory = Path(directory)
    with (directory / f"{role}-{os.getpid()}.jsonl").open("x", encoding="utf-8") as journal:
        _session = (journal, [], role)
        try:
            with span(role + ".lifetime", process_cpu=True):
                resources()
                yield
        finally:
            resources()
            flush()
            _session = None


def directory():
    return Path(_session[0].name).parent if _session else None


def _append(name, phase, stamp, args, duration=None):
    scope = _patch.get()
    if scope is not None:
        ordinal, case, depth = scope
        args = {"ordinal": ordinal, "case": case, "depth": depth, **args}
    row = dict(name=name, cat=_session[2], ph=phase, pid=os.getpid(), tid=get_native_id(),
               monotonic_ns=stamp, args=args)
    if duration is not None:
        row["duration_ns"] = duration
    _session[1].append(row)


def mark(name, *, at=None, **args):
    if _session is not None:
        _append(name, "i", monotonic_ns() if at is None else at, args)


@contextmanager
def _span(name, process_cpu, args):
    start = monotonic_ns()
    thread = thread_time_ns()
    process = process_time_ns() if process_cpu else None
    try:
        yield
    except Exception as error:
        args["error"] = str(error)[:200]
        raise
    finally:
        elapsed = monotonic_ns() - start
        args["thread_cpu_ns"] = thread_time_ns() - thread
        if process is not None:
            args["process_cpu_ns"] = process_time_ns() - process
        _append(name, "X", start, args, elapsed)


def span(name, *, process_cpu=False, **args):
    return _span(name, process_cpu, args) if _session is not None else _off


def traced(name, *, process_cpu=False):
    def decorate(function):
        @wraps(function)
        def timed(*args, **kwargs):
            if _session is None:
                return function(*args, **kwargs)
            with _span(name, process_cpu, {}):
                return function(*args, **kwargs)
        return timed
    return decorate


@contextmanager
def _test(ordinal, case, depth):
    token = _patch.set((ordinal, case, depth))
    try:
        yield
    finally:
        _patch.reset(token)


def test(ordinal, case, depth):
    return _test(ordinal, case, depth) if _session is not None else _off


def flush():
    if _session is not None:
        journal, events, _ = _session
        batch = events.copy()
        del events[:len(batch)]
        journal.writelines(json.dumps(row, separators=(",", ":"), allow_nan=False) + "\n" for row in batch)
        journal.flush()


@lru_cache(maxsize=1)
def _windows_working_set():
    import ctypes as ct

    class Counters(ct.Structure):
        _fields_ = [("cb", ct.c_ulong), ("faults", ct.c_ulong)] + [
            (name, ct.c_size_t) for name in (
                "peak", "current", "peak_paged", "paged", "peak_nonpaged", "nonpaged",
                "pagefile", "peak_pagefile")
        ]

    api = ct.WinDLL("kernel32", use_last_error=True)
    api.GetCurrentProcess.restype = ct.c_void_p
    api.K32GetProcessMemoryInfo.argtypes = (ct.c_void_p, ct.POINTER(Counters), ct.c_ulong)
    return api, api.GetCurrentProcess(), Counters(cb=ct.sizeof(Counters))


def _working_set():
    if os.name == "nt":
        import ctypes as ct

        api, process, row = _windows_working_set()
        if api.K32GetProcessMemoryInfo(process, ct.byref(row), row.cb):
            return dict(rss_bytes=row.current, peak_rss_bytes=row.peak)
    elif Path("/proc/self/status").is_file():
        fields = {}
        for line in Path("/proc/self/status").read_text().splitlines():
            if line.startswith(("VmHWM:", "VmRSS:")):
                key, value, _ = line.split()
                fields["peak_rss_bytes" if key == "VmHWM:" else "rss_bytes"] = int(value) * 1024
        return fields
    return {}


def resources(**args):
    if _session is not None:
        mark("resources", process_cpu_ns=process_time_ns(), **_working_set(), **args)


def _duration(intervals):
    """Measure the union, even if a thread or nested phase occurs twice."""
    end = total = 0
    for lower, upper in sorted(intervals):
        total += max(0, upper - max(lower, end))
        end = max(end, upper)
    return total


def _seconds(ns):
    return None if ns is None else ns / 1e9


def _interval(event):
    start = event["monotonic_ns"]
    return start, start + event["duration_ns"]


def _overlap(windows, interval):
    start, end = interval
    return _duration((max(start, lo), min(end, hi)) for lo, hi in windows if lo < end and start < hi)


def summarize(events):
    """Report observed wall intervals and CPU counters with distinct denominators."""
    spans = {}
    candidates = {}
    normal_jobs = {}
    process_samples = {}
    lane_samples = []
    for row in events:
        name, args = row["name"], row["args"]
        if row["ph"] == "X":
            spans.setdefault(name, []).append(row)
        if name == "resources":
            process_samples.setdefault((row["pid"], row["cat"]), []).append(row)
            if "foreground_workers" in args:
                lane_samples.append(dict(monotonic_ns=row["monotonic_ns"],
                                         foreground=args["foreground_workers"],
                                         background=args["background_workers"]))
        ordinal = args.get("ordinal")
        if ordinal is not None and (name.startswith("candidate.") or name == "background.candidate"):
            candidates.setdefault(ordinal, {}).setdefault(name, []).append(row)
        if ordinal is not None and name in ("normal.release", "normal.worker", "normal.ready", "normal.retrieve"):
            normal_jobs.setdefault(ordinal, {}).setdefault(name, []).append(row)

    def first(rows, name):
        return min((r["monotonic_ns"] for r in rows.get(name, [])), default=None)

    def details(rows, name):
        return next((r["args"] for r in rows.get(name, [])), {})

    phase_totals = {}
    for name, rows in sorted(spans.items()):
        phase_totals[name] = dict(count=len(rows),
            wall_union_seconds=_seconds(_duration(map(_interval, rows))),
            thread_cpu_seconds=_seconds(sum(r["args"]["thread_cpu_ns"] for r in rows)))
    output = []
    for ordinal, rows in sorted(candidates.items()):
        requested = first(rows, "candidate.request")
        ready = first(rows, "candidate.ready")
        start = first(rows, "background.candidate")
        ran = next(iter(rows.get("background.candidate", ())), None)
        fallbacks = rows.get("candidate.fallback", [])
        fallback = details(rows, "candidate.fallback")
        completed = details(rows, "candidate.ready")
        attempts = rows.get("candidate.wait", [])
        output.append(dict(ordinal=ordinal, case=next(iter(rows.values()))[0]["args"]["case"],
            depth=next(iter(rows.values()))[0]["args"]["depth"],
            release_ns=first(rows, "candidate.release"), start_ns=start, ready_ns=ready,
            request_ns=requested, collected_ns=first(rows, "candidate.collected"),
            retrieved_ns=first(rows, "candidate.retrieve"),
            slack_seconds=_seconds(requested - ready if requested is not None and ready is not None else None),
            accepted="candidate.accept" in rows, fallback_reason=fallback.get("reason"),
            worker_force_calls=completed.get("force_calls"), worker_factorizations=completed.get("factorizations"),
            background_pid=ran["pid"] if ran else None, background_tid=ran["tid"] if ran else None,
            background_wall_seconds=_seconds(ran["duration_ns"] if ran else None),
            background_process_cpu_seconds=_seconds(ran["args"]["process_cpu_ns"] if ran else None),
            wait_wall_seconds=_seconds(_duration(map(_interval, attempts))),
            fallback_wall_seconds=_seconds(_duration(map(_interval, fallbacks))),
            foreground_fallback_overlap_seconds=_seconds(_overlap(list(map(_interval, fallbacks)), _interval(ran)))
                if ran else None))
    normal = []
    for ordinal, rows in sorted(normal_jobs.items()):
        work = next(iter(rows.get("normal.worker", ())), None)
        normal.append(dict(ordinal=ordinal, release_ns=first(rows, "normal.release"),
            start_ns=first(rows, "normal.worker"), ready_ns=first(rows, "normal.ready"),
            retrieved_ns=first(rows, "normal.retrieve"), lanes=details(rows, "normal.release").get("lanes"),
            wall_seconds=_seconds(work["duration_ns"] if work else None),
            thread_cpu_seconds=_seconds(work["args"]["thread_cpu_ns"] if work else None),
            worker_tid=work["tid"] if work else None,
            force_calls=details(rows, "normal.ready").get("force_calls"),
            rejection=work["args"].get("error") if work else None))
    processes = []
    for (pid, role), samples in sorted(process_samples.items()):
        elapsed = max(r["monotonic_ns"] for r in samples) - min(r["monotonic_ns"] for r in samples)
        cpu = [r["args"]["process_cpu_ns"] for r in samples]
        peak = [r["args"]["peak_rss_bytes"] for r in samples if "peak_rss_bytes" in r["args"]]
        processes.append(dict(pid=pid, role=role, sampled_wall_seconds=_seconds(elapsed),
            cpu_seconds=_seconds(max(cpu) - min(cpu)), peak_rss_bytes=max(peak, default=None)))
    foreground = [_interval(r) for r in spans.get("patch.solver", [])]
    background = [_interval(r) for r in spans.get("background.candidate", [])]
    return dict(schema_version=1, clock="monotonic_ns", seconds_are_wall_unless_labeled_cpu=True,
        phase_totals_are_nonadditive=True, phases=phase_totals, candidates=output,
        normal_jobs=normal, processes=processes,
        allocated_lanes=sorted(lane_samples, key=lambda row: row["monotonic_ns"]),
        foreground_solver_wall_seconds=_seconds(_duration(foreground)),
        background_candidate_wall_seconds=_seconds(_duration(background)),
        foreground_solver_background_overlap_seconds=_seconds(
            _duration(foreground) + _duration(background) - _duration(foreground + background)))


def export(directory):
    path = Path(directory)
    events = []
    for journal in path.glob("*.jsonl"):
        with journal.open(encoding="utf-8") as stream:
            for line in stream:
                if line.endswith("\n"):
                    events.append(json.loads(line))
    events.sort(key=lambda row: row["monotonic_ns"])
    origin = events[0]["monotonic_ns"]
    (path / "critical-path.json").write_text(json.dumps(summarize(events), indent=2) + "\n", encoding="utf-8")
    for row in events:
        row["ts"] = (row.pop("monotonic_ns") - origin) / 1000
        if row["ph"] == "X":
            row["dur"] = row.pop("duration_ns") / 1000
        else:
            row["s"] = "t"
    (path / "chrome-trace.json").write_text(json.dumps(dict(traceEvents=events, displayTimeUnit="ms"),
        separators=(",", ":")) + "\n", encoding="utf-8")
