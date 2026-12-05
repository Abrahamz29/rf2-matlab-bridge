"""Hash-bound checkpoint for the independent Sport225 Case-3 source trajectory."""
from __future__ import annotations

from dataclasses import asdict
import hashlib
import json
import math
from pathlib import Path

from tyres.reconstruction.qsa_automated import AdaptiveHistory
from tyres.tools.qsa_replay_checkpoint import active_source_paths, runtime_identity
from tyres.tools.run_qsa_relaxation import read_checkpoint, write_checkpoint


FIRST_STEP = 1
STEP_LIMIT = 30000
SCHEDULER_START = 98000


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def provenance(root: Path, entry_manifest: Path, firststep_manifest: Path,
               tgm_sha: str, exe_sha: str, *, backend: str) -> dict:
    if backend not in ('python', 'compiled'):
        raise ValueError('Case-3 backend')
    paths = set(active_source_paths(root))
    paths.update(root / "tyres/tools" / name for name in (
        "solve_sport_case3_bounded.py", "sport_case3_checkpoint.py",
        "capture_source_sport_case3_entry.py", "capture_source_sport_case3_firststep.py",
        "solve_sport_case1_bounded.py", "run_qsa_relaxation.py",
    ))
    artifacts = () if backend == 'python' else (
        'rf2_bulk.dll', 'rf2_bulk.build.json',
        'rf2_qsa_stages.dll', 'rf2_qsa_stages.build.json',
        'rf2_sse.dll', 'rf2_sse.build.json')
    return {"entry_manifest_sha256": digest(entry_manifest),
            "firststep_manifest_sha256": digest(firststep_manifest),
            "tgm": tgm_sha, "executable": exe_sha, "backend": backend,
            "accelerator_artifacts": {
                name: digest(root / 'tyres/output/reconstruction/native' / name)
                for name in artifacts},
            "python_runtime": runtime_identity(),
            "source_files": {p.relative_to(root).as_posix(): digest(p)
                             for p in sorted(paths)}}


def _controls(contact, history, steps, display_counter, rows, count):
    if (len(contact) != count or any(not isinstance(x, (float, int)) or
            not math.isfinite(x) for x in contact) or
            type(history) is not AdaptiveHistory or
            type(steps) is not int or not FIRST_STEP <= steps <= STEP_LIMIT or
            history.counter != SCHEDULER_START + steps or
            type(display_counter) is not int or not 0 <= display_counter <= 0xffffffff or
            type(rows) is not list):
        raise ValueError("Case-3 checkpoint controls invalid")
    return {"contact": list(contact), "adaptive_history": asdict(history),
            "steps": steps, "display_counter": display_counter, "trend": rows}


def _settings_digest(source: dict) -> str:
    return hashlib.sha256(json.dumps(source, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode()).hexdigest()


def save(folder: Path, state, template, contact, history, steps, display_counter,
         rows, *, source: dict, count: int) -> None:
    if folder.exists():
        raise FileExistsError("Fresh Case-3 checkpoint folder required")
    control = _controls(contact, history, steps, display_counter, rows, count)
    if state.step_counter != (steps - 1) & 0xffffffff:
        raise ValueError("Case-3 checkpoint step counter mismatch")
    folder.mkdir(parents=True)
    state_path = folder / "state.json.gz"
    write_checkpoint(state_path, state, iteration=steps,
                     source_sha256=source["tgm"],
                     settings_sha256=_settings_digest(source),
                     observation_mode="sport_case3")
    control_raw = json.dumps(control, sort_keys=True, separators=(",", ":"),
                             allow_nan=False).encode()
    (folder / "control.json").write_bytes(control_raw)
    manifest = {"schema": 1, "state_sha256": digest(state_path),
                "control_sha256": hashlib.sha256(control_raw).hexdigest(),
                "provenance": source}
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n",
                                         encoding="utf-8")


def load(folder: Path, template, *, expected_source: dict, count: int):
    manifest_path = folder / "manifest.json"
    if manifest_path.stat().st_size > 65536:
        raise ValueError("Case-3 manifest too large")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schema") != 1 or manifest.get("provenance") != expected_source:
        raise ValueError("Case-3 checkpoint provenance mismatch")
    state_path, control_path = folder / "state.json.gz", folder / "control.json"
    if state_path.stat().st_size > 30_000_000 or control_path.stat().st_size > 1_000_000:
        raise ValueError("Case-3 checkpoint size bound")
    if (digest(state_path) != manifest.get("state_sha256") or
            digest(control_path) != manifest.get("control_sha256")):
        raise ValueError("Case-3 checkpoint digest mismatch")
    control = json.loads(control_path.read_text(encoding="utf-8"))
    hd = control["adaptive_history"]
    if set(hd) != set(AdaptiveHistory.__dataclass_fields__):
        raise ValueError("Case-3 adaptive history shape")
    history = AdaptiveHistory(**hd)
    contact = tuple(control["contact"])
    steps, display_counter, rows = (control[k] for k in
                                    ("steps", "display_counter", "trend"))
    _controls(contact, history, steps, display_counter, rows, count)
    state, iteration = read_checkpoint(
        state_path, template, source_sha256=expected_source["tgm"],
        settings_sha256=_settings_digest(expected_source),
        observation_mode="sport_case3")
    if iteration != steps or state.step_counter != (steps - 1) & 0xffffffff:
        raise ValueError("Case-3 checkpoint step mismatch")
    return state, contact, history, steps, display_counter, rows
