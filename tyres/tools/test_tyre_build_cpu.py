import pytest

from tyres.tools.tyre_build_cpu import select_threads
from tyres.tools import tyre_build_grid_patch as patch


def test_smt_stays_within_six_cores():
    cores = [3 << (2*i) for i in range(8)]
    assert select_threads(cores, 6, 6) == 0x5550
    assert select_threads(cores, 6, 12) == 0xfff0
    assert select_threads(cores, 6, 8) == 0x55f0
    for workers in range(1, 13):
        assert select_threads(cores, 6, workers).bit_count() == workers
    with pytest.raises(ValueError):
        select_threads(cores, 6, 13)


def test_limited_mask_and_core_count():
    assert select_threads([1, 4, 16, 128], 2, 2) == 144
    assert select_threads([3, 12, 16, 128], 2, 4) == 15
    with pytest.raises(ValueError):
        select_threads([1, 4, 16, 128], 2, 3)
    with pytest.raises(ValueError):
        select_threads([1, 4, 16, 128], 5, 1)


def test_archived_worker_configuration_requires_a_complete_source_inventory():
    writer = "tyres/tools/tyre_build_grid_patch.py"
    expected = {"sources": {name: "f"*64 for name in (writer, *patch._PRE_SCALING_SOURCES)}}
    old = {"sources": {name: hashes[0] for name, hashes in patch._PRE_SCALING_SOURCES.items()}}
    old["sources"][writer] = next(iter(patch._PRE_SCALING_WRITERS))
    assert patch._matches_grid(old, expected)
    mixed = {"sources": {**old["sources"], patch._RESIDENT_SOURCE: "f"*64}}
    assert not patch._matches_grid(mixed, expected)
