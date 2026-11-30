"""Replay one R1 9ac770 entry→98f150 rigid-state preparation from TGM."""
from __future__ import annotations

import argparse
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools"), str(ROOT / "tyres/reconstruction")]

from capture_r1_precontact_frame import (ANALYSIS_SHA, EXPECTED_SOURCE, R1_SHA,
                                         RUNTIME_BYTES, expected_config,
                                         instrumented_script, validate_directory)
from compare_r1_segment_frame import _comparison, decode_body
from compare_r1_precontact_inertia import _compare, _momentum
from lookup_query import query_lookup
from tgm_input import load_tgm
from tyres.reconstruction.runtime_inertia_update import force_phase_angular_velocity


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _d(raw: bytes, offset: int) -> float:
    return struct.unpack_from("<d", raw, offset)[0]


def _v(raw: bytes, offset: int, count: int = 3):
    return struct.unpack_from("<" + str(count) + "d", raw, offset)


def _sector_sum(raw: bytes, relative: int):
    value = _d(raw, 0x400 + relative) + 0.0
    for sector in range(1, 8):
        value = value + _d(raw, 0x400 + 0x60 * sector + relative)
    return value


def validate_provenance(before: dict, manifest: dict) -> dict:
    """Check that stored preflight, generated hook and packet allocation agree."""
    config = expected_config(before)
    if (manifest.get("configuration") != config or
            manifest.get("pid") != before.get("pid") or
            manifest.get("source_sha256") != EXPECTED_SOURCE or
            before.get("source_sha256") != EXPECTED_SOURCE or
            manifest.get("tgm_sha256") != R1_SHA or
            before.get("tgm_sha256") != R1_SHA or
            manifest.get("static_gate", {}).get("analysis_sha256") != ANALYSIS_SHA or
            manifest.get("script_sha256") != _sha_bytes(instrumented_script(config).encode())):
        raise ValueError("Precontact preflight/script/manifest identity changed")
    return config


def _sha_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def compare(capture: Path, tgm: Path, table_path: Path, *, manifest_override=None) -> dict:
    capture, tgm, table_path = Path(capture), Path(tgm), Path(table_path)
    before = json.loads((capture / "before.json").read_text(encoding="utf-8"))
    manifest = (json.loads((capture / "manifest.json").read_text(encoding="utf-8"))
                if manifest_override is None else manifest_override)
    table_bytes = table_path.read_bytes()
    table = json.loads(table_bytes)
    model = load_tgm(tgm).require_valid()
    if (model.sha256 != R1_SHA or table["source_sha256"] != R1_SHA):
        raise ValueError("Source, table or executable identity changed")
    config = validate_provenance(before, manifest)
    observed = validate_directory(capture, runtime=config["runtime"], base=config["base"])
    if observed["raw_sha256"] != manifest["raw_sha256"]:
        raise ValueError("Manifest packet hashes differ")
    entry = (capture / "entry.bin").read_bytes()
    native = (capture / "collision.bin").read_bytes()
    if len(entry) != RUNTIME_BYTES or len(native) != RUNTIME_BYTES:
        raise ValueError("Runtime packet size changed")
    prior = decode_body(entry[0xe20:0xe20 + 0x148])
    collision = decode_body(native[0xe20:0xe20 + 0x148])
    if entry[0x13d2] != 1 or native[0x13d2] != 1:
        raise ValueError("Enabled caller branch required")
    # 9ac7f9..9ac84a: sum eight sector temperatures, then multiply once.
    mean_temp = _d(entry, 0x450)
    for sector in range(1, 8):
        mean_temp = mean_temp + _d(entry, 0x450 + 0x60 * sector)
    mean_temp = mean_temp * _d(entry, 0x3f0)
    wx, wy, wz = prior.angular_velocity
    omega_squared = (wx * wx + wy * wy) + wz * wz
    gauge_pressure = _d(entry, 0x12c8) - 101325.0
    source52 = tuple(query_lookup(table, (gauge_pressure, mean_temp, omega_squared),
                                  boundary_policy="r1-native-clamp-20261129")["runtime52"])
    native52 = struct.unpack_from("<52f", native, 0x1020)
    orientation = prior.orientation
    axes = tuple(tuple(orientation[3 * row + column] for row in range(3))
                 for column in range(3))
    first = force_phase_angular_velocity(runtime52=source52,
                                         old_material_inertia=_v(entry, 0xf70),
                                         axis_a=axes[0], axis_b=axes[1], axis_c=axes[2],
                                         angular_momentum=prior.momentum)
    new_cached = tuple(_sector_sum(entry, relative) for relative in (0x38, 0x40, 0x48))
    second = force_phase_angular_velocity(runtime52=source52,
                                          old_material_inertia=new_cached,
                                          axis_a=axes[0], axis_b=axes[1], axis_c=axes[2],
                                          angular_momentum=prior.momentum)
    world = second["inverse_world_inertia"]
    world_six = tuple(world[r][s] for r, s in ((0, 0), (0, 1), (1, 1),
                                              (0, 2), (1, 2), (2, 2)))
    # 9acb45..9acba6: mass subtraction is sequential, then reciprocal.
    mass = _d(entry, 0xf68)
    for sector in range(8):
        mass = mass - _d(entry, 0x418 + 0x60 * sector)
    inverse_mass = 1.0 / mass
    predicted = replace(prior,
                        angular_velocity=first["angular_velocity"],
                        principal_inertia=second["principal_inertia"],
                        inverse_principal_inertia=second["reciprocal_inertia"],
                        inverse_world_inertia=world_six,
                        momentum=_momentum(orientation, first["angular_velocity"],
                                           second["principal_inertia"]),
                        inverse_mass=inverse_mass)
    body = _comparison(predicted, collision)
    checks = dict(runtime52=_compare(source52, native52),
                  mean_temperature=_compare((mean_temp,), (_d(native, 0x12d0),)),
                  cached_sector_inertia=_compare(new_cached, _v(native, 0xf70)),
                  ring_mass=_compare((mass,), (_d(native, 0xe18),)),
                  force_torque_reset=_compare((0.0,) * 6,
                                              _v(native, 0xe20) + _v(native, 0xf38)))
    status = "exact" if (body["exact"] == body["fields"] and
                         all(item["exact"] == item["total"] for item in checks.values())) else "divergent"
    return dict(status=status,
                identity=dict(source_sha256=EXPECTED_SOURCE, tgm_sha256=R1_SHA,
                              manifest_sha256=_sha(capture / "manifest.json"),
                              table_sha256=hashlib.sha256(table_bytes).hexdigest(),
                              raw_sha256=observed["raw_sha256"], thread=observed["thread"]),
                query=dict(gauge_pressure_pa=gauge_pressure,
                           mean_carcase_temperature_k=mean_temp,
                           angular_speed_squared_rad2_s2=omega_squared),
                rigid_body=body, checks=checks,
                scope="One same-call source lookup and entry-state to collision-entry rigid body; no upstream trajectory or terrain/contact replay")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("tgm", type=Path)
    parser.add_argument("runtime_table", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Fresh output path required")
    result = compare(args.capture, args.tgm, args.runtime_table)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({k: result[k] for k in ("status", "rigid_body", "checks")}, indent=2))


if __name__ == "__main__":
    main()
