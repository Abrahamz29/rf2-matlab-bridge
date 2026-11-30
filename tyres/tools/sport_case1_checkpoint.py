"""Hash-bound data-only checkpoint for independent Sport225 structural Case 1."""
from __future__ import annotations

from dataclasses import asdict
import hashlib
import json
import math
from pathlib import Path

from tyres.reconstruction.qsa_automated import AdaptiveHistory
from tyres.tools.qsa_replay_checkpoint import active_source_paths, runtime_identity
from tyres.tools.run_qsa_relaxation import read_checkpoint, write_checkpoint


CASE0_STEPS = 20000
CASE1_STEP_LIMIT = 60000


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def provenance(root: Path, before_sha: str, tgm_sha: str, exe_sha: str,
               case0_report_sha: str, case0_manifest_sha: str,
               entry_recomputes: int, display_start: int) -> dict:
    if type(entry_recomputes) is not int or not 0 <= entry_recomputes <= 3:
        raise ValueError("Case-1 entry recompute count must be 0..3")
    if type(display_start) is not int or not 0 <= display_start <= 0xffffffff:
        raise ValueError("Case-1 display start must be uint32")
    paths = set(active_source_paths(root))
    paths.update(root / "tyres/tools" / name for name in (
        "solve_sport_case1_bounded.py", "sport_case1_checkpoint.py",
        "pilot_sport_case1_from_case0.py", "predict_sport_case0_first4.py",
        "run_qsa_relaxation.py", "sport_case0_checkpoint.py",
    ))
    return {"native_snapshot": before_sha, "tgm": tgm_sha,
            "executable": exe_sha, "case0_report": case0_report_sha,
            "case0_checkpoint_manifest": case0_manifest_sha,
            "entry_recomputes": entry_recomputes,
            "display_start": display_start,
            "python_runtime": runtime_identity(),
            "source_files": {p.relative_to(root).as_posix(): digest(p.read_bytes())
                             for p in sorted(paths)}}


def _controls(contact, history, steps, display_counter, rows, count):
    if (len(contact) != count or any(not isinstance(x, (float, int)) or
            not math.isfinite(x) for x in contact) or
            type(steps) is not int or not 0 <= steps <= CASE1_STEP_LIMIT or
            type(display_counter) is not int or not 0 <= display_counter <= 0xffffffff or
            type(history) is not AdaptiveHistory or
            history.counter != CASE0_STEPS + steps or type(rows) is not list):
        raise ValueError("Case-1 checkpoint controls invalid")
    return {"contact": list(contact), "adaptive_history": asdict(history),
            "steps": steps, "display_counter": display_counter, "trend": rows}


def _settings_digest(source: dict) -> str:
    return digest(json.dumps(source, sort_keys=True, separators=(",", ":"),
                             allow_nan=False).encode())


def save(folder: Path, state, template, contact, history, steps, display_counter,
         rows, *, source: dict, count: int) -> None:
    if folder.exists():
        raise FileExistsError("Fresh Case-1 checkpoint folder required")
    control = _controls(contact, history, steps, display_counter, rows, count)
    if state.step_counter != (steps - 1) & 0xffffffff:
        raise ValueError("Case-1 checkpoint step counter mismatch")
    folder.mkdir(parents=True)
    state_path = folder / "state.json.gz"
    write_checkpoint(state_path, state, iteration=steps,
                     source_sha256=source["tgm"],
                     settings_sha256=_settings_digest(source),
                     observation_mode="sport_case1")
    control_raw = json.dumps(control, sort_keys=True, separators=(",", ":"),
                             allow_nan=False).encode()
    (folder / "control.json").write_bytes(control_raw)
    manifest = {"schema": 1, "state_sha256": digest(state_path.read_bytes()),
                "control_sha256": digest(control_raw), "provenance": source}
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n",
                                         encoding="utf-8")


def load(folder: Path, template, *, expected_source: dict, count: int):
    manifest_path = folder / "manifest.json"
    if manifest_path.stat().st_size > 65536:
        raise ValueError("Case-1 manifest too large")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schema") != 1 or manifest.get("provenance") != expected_source:
        raise ValueError("Case-1 checkpoint provenance mismatch")
    state_path, control_path = folder / "state.json.gz", folder / "control.json"
    if state_path.stat().st_size > 30_000_000 or control_path.stat().st_size > 1_000_000:
        raise ValueError("Case-1 checkpoint size bound")
    if (digest(state_path.read_bytes()) != manifest.get("state_sha256") or
            digest(control_path.read_bytes()) != manifest.get("control_sha256")):
        raise ValueError("Case-1 checkpoint digest mismatch")
    control = json.loads(control_path.read_text(encoding="utf-8"))
    hd = control["adaptive_history"]
    if set(hd) != set(AdaptiveHistory.__dataclass_fields__):
        raise ValueError("Case-1 adaptive history shape")
    history = AdaptiveHistory(**hd)
    contact = tuple(control["contact"])
    steps, display_counter, rows = (control[k] for k in
                                    ("steps", "display_counter", "trend"))
    _controls(contact, history, steps, display_counter, rows, count)
    state, iteration = read_checkpoint(
        state_path, template, source_sha256=expected_source["tgm"],
        settings_sha256=_settings_digest(expected_source),
        observation_mode="sport_case1")
    if iteration != steps or state.step_counter != (steps - 1) & 0xffffffff:
        raise ValueError("Case-1 checkpoint step mismatch")
    return state, contact, history, steps, display_counter, rows
