"""Offline boundaries for the first-Fy native trig recorder."""
from __future__ import annotations

import hashlib
import math
from pathlib import Path
import struct
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from capture_rf2_fy_anchor_angles import (
    ANALYSIS_PE_SHA, CALLS, IMAGE_BASE, validate_trace,
)


def pe_offset(pe: bytes, va: int) -> int:
    header = struct.unpack_from("<I", pe, 0x3c)[0]
    count = struct.unpack_from("<H", pe, header + 6)[0]
    optional_size = struct.unpack_from("<H", pe, header + 20)[0]
    for i in range(count):
        entry = header + 24 + optional_size + 40 * i
        raw_size, raw_start = struct.unpack_from("<II", pe, entry + 16)
        rva = struct.unpack_from("<I", pe, entry + 12)[0]
        if rva <= va - IMAGE_BASE < rva + raw_size:
            return raw_start + (va - IMAGE_BASE - rva)
    raise AssertionError("Callsite outside retained PE")


def test_callsites_target_native_trig_helpers():
    pe_path = Path(__file__).resolve().parents[1] / "output/reconstruction/modmode-runtime/modmode.analysis.pe"
    pe = pe_path.read_bytes()
    assert hashlib.sha256(pe).hexdigest() == ANALYSIS_PE_SHA
    for _, kind, rva, expected in CALLS:
        va = IMAGE_BASE + rva
        raw = pe[pe_offset(pe, va):pe_offset(pe, va) + 5]
        assert raw.hex() == expected
        assert raw[0] == 0xe8
        target = va + 5 + struct.unpack_from("<i", raw, 1)[0]
        assert target == (0x14055EED0 if kind == "sin" else 0x14055E720)


def fixture(site=1):
    qsa, controller = "0x10000000", "0x20000000"
    rows = []
    for section in range(210):
        angle = float(section) * math.tau / 210.0
        for kind, value in (("sin", math.sin(angle)), ("cos", math.cos(angle))):
            rva = next(r for s, k, r, _ in CALLS if s == site and k == kind)
            rows.append({"site": site, "kind": kind, "return_rva": hex(rva + 5),
                         "input_le64": struct.pack("<d", angle).hex(),
                         "output_le64": struct.pack("<d", value).hex()})
    return {"kind": "angle_trace", "qsa": qsa, "controller": controller,
            "target_step": 1, "force_callsite_rva": "0x9a3edd", "thread": 42,
            "events": rows}, {"qsa": qsa, "controller": controller}


def test_accepts_exact_bounded_210_pair_sequence():
    trace, before = fixture()
    report = validate_trace(trace, before)
    assert report["events"] == 420
    assert report["candidate_sites"] == [1]
    assert len(report["candidate_210_pairs"][0]["pairs"]) == 210


def test_rejects_wrong_callsite_or_angle():
    trace, before = fixture()
    trace["events"][7]["return_rva"] = "0xdead"
    with pytest.raises(ValueError, match="callsite"):
        validate_trace(trace, before)
    trace, before = fixture()
    trace["events"][7]["input_le64"] = struct.pack("<d", 0.123).hex()
    with pytest.raises(ValueError, match="pair order or input"):
        validate_trace(trace, before)


def test_rejects_nonsection_angle_sequence():
    trace, before = fixture()
    for event in trace["events"][4:6]:
        event["input_le64"] = struct.pack("<d", 0.123).hex()
    with pytest.raises(ValueError, match="No 210-section"):
        validate_trace(trace, before)
