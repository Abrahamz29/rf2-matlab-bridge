from contextlib import nullcontext
from math import inf
from types import SimpleNamespace

from tyres.tools import tyre_build_ultra_prefetch as prefetch


def test_workers_take_earliest_rows_and_discard_late_hint_needed_by_successor(monkeypatch):
    seen = []
    sent = []
    next_case = SimpleNamespace(value=0, get_lock=nullcontext)
    passed = SimpleNamespace(value=76)
    rows = {}

    def solve(_session, case, _seed, _digest, _deadline, publish, _begin, obsolete):
        seen.append(case)
        if case == 7:
            assert not obsolete()
            publish(6, "late", "equation", 4, 1, .2)
            publish(7, "ready", "equation", 3, 0, .1)
            passed.value = 79
            assert obsolete()

    monkeypatch.setattr(prefetch, "_solve_chain", solve)
    prefetch._work_cases(None, [7, 8, 9], rows, None, None, inf, next_case, passed,
                        SimpleNamespace(send=sent.append))
    assert seen == [7, 8, 9]
    assert rows == {7: "ready"}
    assert sent == [
        ("ready", 76, None, 4, 1, .2, True),
        ("ready", 77, "equation", 3, 0, .1, False),
    ]


def test_wait_stays_inside_the_current_foreground_budget(monkeypatch):
    prefetcher = object.__new__(prefetch.UltraPatchPrefetch)
    prefetcher.running = {77: (123, 10.0)}
    prefetcher.samples = {False: .2}
    prefetcher.fallback_seconds = .4
    prefetcher.deadline = 20.
    prefetcher.counts = dict(waitedTests=0, waitSeconds=0.)
    prefetcher.ready = {}
    prefetcher._active = lambda: [(SimpleNamespace(pid=123), "pipe")]
    prefetcher._collect = lambda: prefetcher.ready.update({77: "equation"})
    waited = []
    monkeypatch.setattr(prefetch, "monotonic", lambda: 10.12)
    monkeypatch.setattr(prefetch, "wait", lambda pipes, timeout: waited.append(timeout) or pipes)

    assert prefetcher._wait_for(77, 7, .05)
    assert len(waited) == 1
    assert abs(waited[0] - .05) < 1e-12
    assert prefetcher.counts["waitedTests"] == 1
    assert prefetcher._wait_for(78, 8, .05) is None
