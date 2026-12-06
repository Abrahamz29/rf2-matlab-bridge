"""Lossless binary payload for a separately identified experimental Patch checkpoint."""
from array import array
import hashlib
import json
import math
import struct
import sys

import numpy as np


_MAGIC = b"RF2PATCHB1\n"
_PREFIX = struct.Struct("<11sI")
_MAX_HEADER = 4096
MAX_STATE_BYTES = 30_000_000
_COMPACT = dict(allow_nan=False, separators=(",", ":"), sort_keys=True)
_FIELDS = ("positions", "velocities", "forces", "masses", "bulk_rotations")
_SCALARS = ("schema_version", "kind", "iteration", "source_sha256", "settings_sha256",
            "observation_mode", "ramp", "step_counter", "damping", "plane_offset",
            "patch_force", "width_parameter")


def _check_shapes(count, group_cells):
    if (type(count) is not int or count < 1 or len(group_cells) != 8
            or any(type(cells) is not int or cells < 0 for cells in group_cells)
            or not sum(group_cells)):
        raise ValueError("Invalid binary Patch dimensions")
    lengths = (count * 3, count * 3, count * 3, count, sum(group_cells) * 90)
    if sum(lengths) * 8 + _PREFIX.size > MAX_STATE_BYTES:
        raise ValueError("Binary Patch state exceeds its size bound")
    return lengths


def _sha(value):
    return type(value) is str and len(value) == 64 and not set(value) - set("0123456789abcdef")


def _header(header):
    if not isinstance(header, dict) or set(header) != {*_SCALARS, "node_count", "group_cells"}:
        raise ValueError("Invalid binary Patch metadata")
    if (type(header["schema_version"]) is not int or header["schema_version"] != 1
            or header["kind"] != "dynamic_qsa_checkpoint"
            or header["observation_mode"] != "patch_contact"
            or not _sha(header["source_sha256"]) or not _sha(header["settings_sha256"])
            or type(header["iteration"]) is not int or not 1 <= header["iteration"] <= 60_000
            or type(header["step_counter"]) is not int or header["step_counter"] != header["iteration"] - 1
            or not isinstance(header["patch_force"], (tuple, list)) or len(header["patch_force"]) != 2):
        raise ValueError("Invalid binary Patch controls")
    for value in (header["ramp"], header["damping"], header["plane_offset"],
                  header["width_parameter"], *header["patch_force"]):
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError("Nonfinite binary Patch control")
    if not isinstance(header["group_cells"], (list, tuple)):
        raise ValueError("Invalid binary Patch group counts")
    return _check_shapes(header["node_count"], header["group_cells"])


def _finite(parts, lengths):
    if any(len(part) != n * 8 for part, n in zip(parts, lengths, strict=True)):
        raise ValueError("Incomplete binary Patch arrays")
    if any(not np.isfinite(np.frombuffer(part, dtype="<f8")).all() for part in parts):
        raise ValueError("Nonfinite binary Patch arrays")


def write_payload(path, state, steps, provenance, *, settings_sha):
    if sys.byteorder != "little":
        raise ValueError("Binary Patch writer requires little-endian arrays")
    header = dict(schema_version=1, kind="dynamic_qsa_checkpoint", iteration=steps,
                  source_sha256=provenance["tgm_sha256"], settings_sha256=settings_sha(provenance),
                  observation_mode="patch_contact", ramp=state.ramp, step_counter=state.step_counter,
                  damping=state.damping, plane_offset=state.plane_offset, patch_force=state.patch_force,
                  width_parameter=state.width_parameter, node_count=len(state.masses),
                  group_cells=state.group_cells)
    lengths = _header(header)
    blocks = (state.position_bytes, state.velocity_bytes, state.force_bytes,
              memoryview(array("d", state.masses)).cast("B"), state.rotation_bytes)
    _finite(blocks, lengths)
    meta = json.dumps(header, **_COMPACT).encode("ascii")
    if len(meta) > _MAX_HEADER or _PREFIX.size + len(meta) + sum(lengths) * 8 > MAX_STATE_BYTES:
        raise ValueError("Binary Patch payload size bound")
    digest = hashlib.sha256()
    with path.open("xb") as file:
        for part in (_PREFIX.pack(_MAGIC, len(meta)), meta, *blocks):
            if file.write(part) != len(part):
                raise OSError("Incomplete binary Patch state write")
            digest.update(part)
    return digest.hexdigest()


def read_payload(path, *, expected_sha):
    with path.open("rb") as file:
        data = file.read(MAX_STATE_BYTES + 1)
    if not _PREFIX.size <= len(data) <= MAX_STATE_BYTES:
        raise ValueError("Binary Patch payload size bound")
    if hashlib.sha256(data).hexdigest() != expected_sha:
        raise ValueError("Binary Patch state digest differs")
    magic, size = _PREFIX.unpack_from(data)
    if magic != _MAGIC or not 1 <= size <= _MAX_HEADER or size > len(data) - _PREFIX.size:
        raise ValueError("Invalid binary Patch header")
    offset = _PREFIX.size + size
    header = json.loads(data[_PREFIX.size:offset])
    lengths = _header(header)
    if offset + 8 * sum(lengths) != len(data):
        raise ValueError("Unexpected binary Patch array lengths")
    blocks = {}
    for key, n in zip(_FIELDS, lengths, strict=True):
        blocks[key] = memoryview(data)[offset:offset + 8 * n]
        offset += 8 * n
    _finite(blocks.values(), lengths)
    return header, blocks


def unpack_state(header, blocks):
    """Reconstruct the normal dynamic checkpoint shape for the existing semantic reader."""
    state = {key: header[key] for key in _SCALARS}
    for key in ("positions", "velocities", "forces"):
        state[key] = np.frombuffer(blocks[key], dtype="<f8").reshape(-1, 3).tolist()
    state["masses"] = np.frombuffer(blocks["masses"], dtype="<f8").tolist()
    rotation = np.frombuffer(blocks["bulk_rotations"], dtype="<f8").reshape(-1, 10, 9)
    start = 0
    groups = []
    for count in header["group_cells"]:
        groups.append(rotation[start:start + count].tolist())
        start += count
    state["bulk_rotations"] = groups
    state["static_coefficients"] = (
        "Reconstruct once from source/settings with matching hashes; checkpoint is not a standalone tyre model"
    )
    return state



def fits(state):
    return (sys.byteorder == "little"
            and _PREFIX.size + _MAX_HEADER + len(state.masses) * 80 + len(state.rotation_bytes)
            <= MAX_STATE_BYTES)


def save(folder, progress, provenance):
    from tyres.tools.patch_contact_checkpoint_v6 import _control, _settings_sha

    control = _control(progress.contact, progress.history, progress.steps, len(progress.state.positions))
    control_bytes = json.dumps(control, **_COMPACT).encode("utf-8")
    folder.mkdir()
    payload = folder / "state.bin"
    expected = write_payload(payload, progress.state, progress.steps, provenance,
                             settings_sha=_settings_sha)
    with payload.open("rb") as file:
        if hashlib.file_digest(file, "sha256").hexdigest() != expected:
            raise ValueError("Binary Patch file changed after write")
    (folder / "control.json").write_bytes(control_bytes)
    manifest = dict(schema=1, provenance=provenance, state_file="state.bin", state_sha256=expected,
                    control_sha256=hashlib.sha256(control_bytes).hexdigest())
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
