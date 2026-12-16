"""Hash-bound, resumable PatchV1 checkpoint with a bound step ceiling.

Old V5 checkpoints remain owned by patch_contact_checkpoint.py and are
loaded only by the explicit V5-to-V6 migration.
"""
from __future__ import annotations

from dataclasses import asdict
import hashlib
import json
import math
from pathlib import Path

from tyres.reconstruction.qsa_automated import AdaptiveHistory
from tyres.reconstruction.qsa_patch_resident import MAX_FULL_STEPS
from tyres.tools.run_qsa_relaxation import read_checkpoint, write_checkpoint


TANGENTIAL_STEP_LIMIT = 300_000


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _settings_sha(provenance: dict) -> str:
    return _sha(json.dumps(provenance, sort_keys=True, separators=(",", ":"),
                           allow_nan=False).encode())


def _control(contact, history, steps, count, *, step_limit=60000):
    if (type(history) is not AdaptiveHistory or type(steps) is not int or
            type(step_limit) is not int or step_limit not in (60000, MAX_FULL_STEPS, TANGENTIAL_STEP_LIMIT) or
            not 1 <= steps <= step_limit or len(contact) != count or
            any(type(value) not in (int, float) or not math.isfinite(value)
                for value in contact)):
        raise ValueError("Invalid Patch contact checkpoint control")
    return {"contact": list(contact), "adaptive_history": asdict(history),
            "steps": steps}


def save(folder: Path, progress, *, provenance: dict) -> None:
    folder = Path(folder)
    if folder.exists():
        raise FileExistsError("Fresh Patch contact checkpoint folder required")
    control = _control(progress.contact, progress.history, progress.steps,
                       len(progress.state.positions), step_limit=provenance.get("patchStepLimit", 60000))
    if progress.state.step_counter != (progress.steps - 1) & 0xffffffff:
        raise ValueError("Patch contact step counter mismatch")
    folder.mkdir(parents=True)
    state_path = folder / "state.json.gz"
    write_checkpoint(state_path, progress.state, iteration=progress.steps,
                     source_sha256=provenance["tgm_sha256"],
                     settings_sha256=_settings_sha(provenance),
                     observation_mode="patch_contact", compression_level=3)
    control_bytes = json.dumps(control, sort_keys=True, separators=(",", ":"),
                               allow_nan=False).encode()
    (folder / "control.json").write_bytes(control_bytes)
    manifest = {"schema": 1, "provenance": provenance,
                "state_sha256": _sha(state_path.read_bytes()),
                "control_sha256": _sha(control_bytes)}
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


def load(folder: Path, template, *, expected_provenance: dict):
    folder = Path(folder)
    manifest_path = folder / "manifest.json"
    if manifest_path.stat().st_size > 65536:
        raise ValueError("Patch contact manifest too large")
    manifest = json.loads(manifest_path.read_text())
    if manifest.get("schema") != 1 or manifest.get("provenance") != expected_provenance:
        raise ValueError("Patch contact provenance mismatch")
    state_path, control_path = folder / "state.json.gz", folder / "control.json"
    if state_path.stat().st_size > 30000000 or control_path.stat().st_size > 1000000:
        raise ValueError("Patch contact checkpoint size bound")
    if (_sha(state_path.read_bytes()) != manifest.get("state_sha256") or
            _sha(control_path.read_bytes()) != manifest.get("control_sha256")):
        raise ValueError("Patch contact checkpoint digest mismatch")
    control = json.loads(control_path.read_text())
    raw_history = control["adaptive_history"]
    if set(raw_history) != set(AdaptiveHistory.__dataclass_fields__):
        raise ValueError("Patch contact adaptive history shape")
    history = AdaptiveHistory(**raw_history)
    contact = tuple(control["contact"])
    steps = control["steps"]
    _control(contact, history, steps, len(template.positions),
             step_limit=expected_provenance.get("patchStepLimit", 60000))
    state, iteration = read_checkpoint(
        state_path, template, source_sha256=expected_provenance["tgm_sha256"],
        settings_sha256=_settings_sha(expected_provenance),
        observation_mode="patch_contact")
    if iteration != steps or state.step_counter != (steps - 1) & 0xffffffff:
        raise ValueError("Patch contact checkpoint step mismatch")
    return state, contact, history, steps
