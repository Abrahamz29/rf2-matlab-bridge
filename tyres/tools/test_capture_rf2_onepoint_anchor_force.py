"""The saved anchor packets must belong to the requested Fy step."""
from __future__ import annotations

import json
from pathlib import Path
import struct
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_rf2_onepoint_anchor_force as recorder


def _packet(tmp_path: Path, step: int) -> dict:
    count = 69 * 2
    size = count * 0xB0
    before = {"qsa": "0x111", "controller": "0x222"}
    for phase in recorder.PHASES:
        raw = bytearray(size)
        if phase == "post_anchor":
            struct.pack_into("<d", raw, 68 * 0xB0, 5.0)
        (tmp_path / f"{phase}.bin").write_bytes(raw)
        (tmp_path / f"{phase}.json").write_text(json.dumps({
            "kind": "stage", "phase": phase, "qsa": before["qsa"],
            "controller": before["controller"], "target_step": step,
            "thread": 123, "state_begin": "0x333", "total_bytes": size,
            "sha256": recorder.digest(raw), "anchor_pre_rva": "0xb8dfc",
            "anchor_post_rva": "0xb9015",
        }), encoding="utf-8")
    (tmp_path / "completion.json").write_text(json.dumps({
        "kind": "complete", "qsa": before["qsa"],
        "controller": before["controller"], "target_step": step,
        "thread": 123,
    }), encoding="utf-8")
    return before


def test_step_24_capture_and_endpoint_delta(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(recorder, "COUNT", 69 * 2)
    monkeypatch.setattr(recorder, "PAYLOAD_SIZE", 69 * 2 * 0xB0)
    before = _packet(tmp_path, 24)
    result = recorder.validate_capture(tmp_path, before, target_step=24)
    assert result["target_step"] == 24
    assert result["endpoint"]["68"]["max_delta_n"] == 5.0
    assert result["endpoint"]["0"]["max_delta_n"] == 0.0
    with pytest.raises(ValueError, match="Completion identity"):
        recorder.validate_capture(tmp_path, before)


def test_first_step_default_still_accepts_first_step(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(recorder, "COUNT", 69 * 2)
    monkeypatch.setattr(recorder, "PAYLOAD_SIZE", 69 * 2 * 0xB0)
    before = _packet(tmp_path, 1)
    assert recorder.validate_capture(tmp_path, before)["target_step"] == 1
    with pytest.raises(ValueError, match="Unsupported Fy target step"):
        recorder.validate_capture(tmp_path, before, target_step=23)
