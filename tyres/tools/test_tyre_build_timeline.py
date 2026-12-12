import json

from tyres.tools import tyre_build_timeline as trace


def test_candidate_slack_and_overlap_use_the_shared_wall_clock(tmp_path):
    with trace.capture(tmp_path, "foreground"):
        with trace.test(72, 7, 2):
            trace.mark("candidate.release", at=1_000_000_000, ordinal=72, case=7, depth=2)
            trace.mark("candidate.request", at=1_200_000_000)
            trace._append("candidate.fallback", "X", 1_200_000_000,
                          dict(reason="unavailable_at_request", thread_cpu_ns=45_000_000), 130_000_000)
            trace._append("patch.solver", "X", 1_180_000_000, dict(thread_cpu_ns=50_000_000), 160_000_000)
    with trace.capture(tmp_path, "background"):
        with trace.test(72, 7, 2):
            trace._append("background.candidate", "X", 1_100_000_000,
                          dict(thread_cpu_ns=90_000_000, process_cpu_ns=90_000_000), 140_000_000)
            trace.mark("candidate.ready", at=1_240_000_000, force_calls=12, factorizations=1)
    trace.export(tmp_path)
    summary = json.loads((tmp_path / "critical-path.json").read_text())
    candidate, = summary["candidates"]
    assert candidate["slack_seconds"] == -0.040
    assert candidate["foreground_fallback_overlap_seconds"] == 0.040
    assert candidate["worker_force_calls"] == 12
    assert summary["foreground_solver_wall_seconds"] == 0.160
    assert summary["background_candidate_wall_seconds"] == 0.140
    assert summary["foreground_solver_background_overlap_seconds"] == 0.060
    assert all("ts" in event for event in json.loads((tmp_path / "chrome-trace.json").read_text())["traceEvents"])


def test_normal_job_trace_keeps_the_target_ordinal(tmp_path):
    with trace.capture(tmp_path, "foreground"):
        with trace.test(2, 0, 2):
            trace.mark("normal.release", ordinal=12, case=1, depth=2, lanes=2)
            with trace.test(12, 1, 2), trace.span("normal.worker"):
                trace.mark("normal.ready", force_calls=3)
            trace.mark("normal.retrieve", ordinal=12, case=1, depth=2)
    trace.export(tmp_path)
    summary = json.loads((tmp_path / "critical-path.json").read_text())
    job, = summary["normal_jobs"]
    assert job["ordinal"] == 12
    assert job["release_ns"] <= job["start_ns"] <= job["ready_ns"] <= job["retrieved_ns"]
    assert job["lanes"] == 2
    assert job["force_calls"] == 3
