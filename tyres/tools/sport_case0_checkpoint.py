"""Hash-bound, data-only Sport225 case-0 checkpoint with explicit controls."""
from __future__ import annotations

from dataclasses import asdict
import hashlib
import json
import math
from pathlib import Path
import shutil

from tyres.tools.qsa_replay_checkpoint import active_source_paths, runtime_identity
from tyres.tools.run_qsa_relaxation import read_checkpoint, write_checkpoint
from tyres.reconstruction.qsa_automated import AdaptiveHistory


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def provenance(root: Path, before_sha: str, tgm_sha: str, exe_sha: str) -> dict:
    paths = set(active_source_paths(root))
    paths.update(root / "tyres/tools" / name for name in (
        "solve_sport_case0_bounded.py", "sport_case0_checkpoint.py",
        "predict_sport_case0_first4.py", "run_qsa_relaxation.py"))
    return {"native_snapshot": before_sha, "tgm": tgm_sha, "executable": exe_sha,
            "python_runtime": runtime_identity(),
            "source_files": {p.relative_to(root).as_posix(): digest(p.read_bytes())
                             for p in sorted(paths)}}


def _controls(contact, history, steps, display_counter, rows, count):
    if (len(contact) != count or any(not isinstance(x, (float, int)) or
            not math.isfinite(x) for x in contact) or
            type(steps) is not int or not 0 <= steps <= 30000 or
            type(display_counter) is not int or not 0 <= display_counter <= 0xffffffff or
            type(history) is not AdaptiveHistory or history.counter != steps or
            type(rows) is not list):
        raise ValueError("Case-0 checkpoint controls invalid")
    return {"contact": list(contact), "adaptive_history": asdict(history),
            "steps": steps, "display_counter": display_counter, "trend": rows}


def save(folder: Path, state, template, contact, history, steps, display_counter, rows,
         *, source: dict, count: int) -> None:
    if folder.exists():
        raise FileExistsError("Fresh checkpoint folder required")
    control = _controls(contact, history, steps, display_counter, rows, count)
    if state.step_counter != (steps - 1) & 0xffffffff:
        raise ValueError("Checkpoint step counter mismatch")
    folder.mkdir(parents=True)
    state_path = folder / "state.json.gz"
    write_checkpoint(state_path, state, iteration=steps, source_sha256=source["tgm"],
                     settings_sha256=source["native_snapshot"], observation_mode="sport_case0")
    control_raw = json.dumps(control, sort_keys=True, separators=(",", ":"),
                             allow_nan=False).encode()
    (folder / "control.json").write_bytes(control_raw)
    manifest = {"schema": 1, "state_sha256": digest(state_path.read_bytes()),
                "control_sha256": digest(control_raw), "provenance": source}
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def load(folder: Path, template, *, expected_source: dict, count: int):
    manifest_path = folder / "manifest.json"
    if manifest_path.stat().st_size > 32768:
        raise ValueError("Manifest too large")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schema") != 1 or manifest.get("provenance") != expected_source:
        raise ValueError("Checkpoint provenance mismatch")
    state_path, control_path = folder / "state.json.gz", folder / "control.json"
    if state_path.stat().st_size > 30_000_000 or control_path.stat().st_size > 500_000:
        raise ValueError("Checkpoint size bound")
    if (digest(state_path.read_bytes()) != manifest.get("state_sha256") or
            digest(control_path.read_bytes()) != manifest.get("control_sha256")):
        raise ValueError("Checkpoint digest mismatch")
    control = json.loads(control_path.read_text(encoding="utf-8"))
    hd = control["adaptive_history"]
    if set(hd) != set(AdaptiveHistory.__dataclass_fields__):
        raise ValueError("Adaptive history shape")
    history = AdaptiveHistory(**hd)
    contact = tuple(control["contact"])
    steps, display_counter, rows = (control[k] for k in ("steps", "display_counter", "trend"))
    _controls(contact, history, steps, display_counter, rows, count)
    state, iteration = read_checkpoint(state_path, template,
        source_sha256=expected_source["tgm"],
        settings_sha256=expected_source["native_snapshot"], observation_mode="sport_case0")
    if iteration != steps or state.step_counter != (steps - 1) & 0xffffffff:
        raise ValueError("Checkpoint step mismatch")
    return state, contact, history, steps, display_counter, rows
