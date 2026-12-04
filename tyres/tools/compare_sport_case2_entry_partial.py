"""Compare a partial native Case-2 handoff with the source-only entry."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import struct
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from capture_rf2_sport_case2_firststep import BASE_BYTES, FULL_BYTES, CASE2_BYTES  # noqa: E402
from capture_rf2_sport_case1_entry import decode_case0_success, decode_entry  # noqa: E402
from compare_sport_case1_earlysteps import FIELDS, compare_vector  # noqa: E402
from compare_sport_case1_late_bracket import selected_bulk  # noqa: E402
from compare_sport_step538_bulk_history import _Stats  # noqa: E402

OUT = ROOT / "tyres/output/reconstruction"
NATIVE = OUT / "sport225-case2-firststep-display69-20261201-run2"
SOURCE = OUT / "sport225-case2-source-entry-20261201"
COUNT = 11956
SECTIONS = (0, 1, 121)
GROUP_LENGTHS = (1464, 1464, 0, 0, 1464, 1464, 0, 0)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def source_bulk_subset(path: Path):
    wanted = {((profile & 1) + 4 * (section & 1),
               (section // 2) * 24 + profile // 2)
              for section in SECTIONS for profile in range(48)}
    groups = [[None] * length for length in GROUP_LENGTHS]
    seen = set()
    total = 0
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            key = row["group"], row["index"]
            check(0 <= key[0] < 8 and 0 <= key[1] < GROUP_LENGTHS[key[0]],
                  "Source bulk group/index bounds")
            total += 1
            if key in wanted:
                check(key not in seen, "Duplicate selected bulk cell")
                cell = row["cell"]
                groups[key[0]][key[1]] = SimpleNamespace(
                    nodes=cell["nodes"],
                    reference_positions=cell["reference_positions"],
                    thermal_scale=cell["thermal_scale"],
                    tetra_records=[SimpleNamespace(**record)
                                   for record in cell["tetra_records"]])
                seen.add(key)
    check(total == 5856 and seen == wanted, "Source full/selected bulk coverage")
    return SimpleNamespace(state=SimpleNamespace(bulk_groups=tuple(groups)))


def scalar_rows(raw: bytes, offset: int, expected: list) -> dict:
    stats = _Stats()
    for i, value in enumerate(expected):
        stats.add(f"node={i}",
                  struct.unpack_from("<d", raw, 0x2d0 + i * 0xb0 + offset)[0],
                  value)
    return stats.report()


def compare(native_dir: Path, source_dir: Path) -> dict:
    before = json.loads((native_dir / "before.json").read_text())
    manifest = json.loads((source_dir / "manifest.json").read_text())
    control = json.loads((source_dir / "control.json").read_text())
    for name, digest in manifest["files"].items():
        check(sha(source_dir / name) == digest, f"Source entry hash {name}")
    with gzip.open(source_dir / "state.json.gz", "rt") as stream:
        state = json.load(stream)
    check(manifest["provenance"]["tgm_sha256"] == before["tgm_sha256"] and
          manifest["provenance"]["executable_sha256"] == before["source_sha256"],
          "Pinned native/source executable and TGM")
    check(state["source_sha256"] == before["tgm_sha256"] and
          state["iteration"] == 0 and state["step_counter"] == 0xffffffff and
          control["global_scheduler_counter"] == 68000,
          "Source Case-2 entry state/control")
    packets = {}
    for name in ("case0_success", "case1_entry", "case1_success",
                 "case2_setup_exit", "case2_first_step_enter",
                 "case2_first_step_exit"):
        meta = json.loads((native_dir / f"{name}.json").read_text())
        raw = (native_dir / f"{name}.bin").read_bytes()
        check(meta["sha256"] == hashlib.sha256(raw).hexdigest(),
              f"Native partial packet hash {name}")
        packets[name] = meta, raw
    scheduled_path = native_dir / "case2_first_step_scheduled.bin"
    scheduled = None
    if scheduled_path.exists():
        scheduled_meta = json.loads((native_dir / "case2_first_step_scheduled.json").read_text())
        scheduled_raw = scheduled_path.read_bytes()
        check(scheduled_meta["sha256"] == hashlib.sha256(scheduled_raw).hexdigest() and
              len(scheduled_raw) == CASE2_BYTES and
              scheduled_meta["step"] == 0 and
              scheduled_meta["test_id"] == 2 and
              scheduled_meta["scheduler"]["counter"] == 68001,
              "Native scheduled packet identity")
        scheduled = scheduled_meta["sha256"]
    c0 = decode_case0_success(*packets["case0_success"], before)
    c1 = decode_entry(*packets["case1_entry"], before)
    success = packets["case1_success"][0]
    setup, setup_raw = packets["case2_setup_exit"]
    enter, enter_raw = packets["case2_first_step_enter"]
    exit_meta, exit_raw = packets["case2_first_step_exit"]
    check(c0["completed_steps"] == 20000 and
          c1["scheduler"]["counter"] == 20000 and
          success["scheduler"]["counter"] == 68000 and
          success["display_counter"] == control["carried_case1_display_counter"] == 69 and
          success["step"] == 47999 and
          success["ui_getter_count"] == 136 and
          all(m["qsa"] == before["qsa"] and m["controller"] == before["controller"]
              for m, _ in packets.values()) and
          len({m["thread"] for m, _ in packets.values()}) == 1,
          "Native same-process Case-0/1 provenance")
    check(all(len(raw) == CASE2_BYTES and meta["total_bytes"] == CASE2_BYTES
              for meta, raw in (packets[n] for n in (
                  "case2_setup_exit", "case2_first_step_enter",
                  "case2_first_step_exit"))), "Native Case-2 packet sizes")
    check(setup["test_id"] == 1 and setup["display_counter"] == 70 and
          enter["test_id"] == 2 and enter["display_counter"] == 71 and
          setup["step"] == enter["step"] == 0xffffffff and
          exit_meta["test_id"] == 2 and exit_meta["step"] == 0 and
          setup["scheduler"]["counter"] == enter["scheduler"]["counter"] == 68000 and
          setup["ui_getter_count"] == enter["ui_getter_count"] == 138 and
          len(setup["ui_getter_calls"]) == 138 and
          setup["ui_getter_calls"] == enter["ui_getter_calls"] and
          setup["ui_getter_calls"][:136] == success["ui_getter_calls"] and
          [(x["test_id"], x["step"]) for x in setup["ui_getter_calls"][136:]] ==
          [(1, 47999), (1, 47999)] and
          not setup["case2_getter_calls"] and not enter["case2_getter_calls"],
          "Native Case-2 setup/getter chronology")
    check(setup_raw[0x2d0:BASE_BYTES] == enter_raw[0x2d0:BASE_BYTES] and
          setup_raw[FULL_BYTES:] == enter_raw[FULL_BYTES:],
          "Native setup-to-first-enter state/bulk changed")
    bulk = source_bulk_subset(source_dir / "bulk.jsonl.gz")
    phases = []
    for meta, raw in ((setup, setup_raw), (enter, enter_raw)):
        header = raw[:0x2a0]
        check(struct.unpack_from("<I", header, 4)[0] == 0xffffffff and
              struct.unpack_from("<3d", header, 0xc8) == (0., 0., 0.) and
              struct.unpack_from("<3d", header, 0xe0) ==
              tuple(control["selected_torque_nm"]) and
              struct.unpack_from("<d", header, 0x48)[0] == control["pressure_pa"] and
              struct.unpack_from("<d", header, 0x60)[0] ==
              control["carcass_temperature_k"], "Native Case-2 condition/header")
        base = raw[:BASE_BYTES]
        vectors = {key: compare_vector(base, state[source_name], offset)
                   for key, (offset, source_name) in FIELDS.items()}
        previous_zero = sum(base[0x2d0 + i * 0xb0 + 0x98:
                                 0x2d0 + i * 0xb0 + 0xb0] == bytes(24)
                            for i in range(COUNT))
        phases.append({
            "kind": meta["kind"], "packet_sha256": meta["sha256"],
            "test_id": meta["test_id"], "display_counter": meta["display_counter"],
            "getter_count": meta["ui_getter_count"],
            "ramp_difference": struct.unpack_from("<d", header, 0x18)[0] - state["ramp"],
            "damping_difference": struct.unpack_from("<d", header, 0x28)[0] - state["damping"],
            "scheduler_differences": {
                "counter": meta["scheduler"]["counter"] - control["global_scheduler_counter"],
                "previous_mean": meta["scheduler"]["previous_mean"] -
                control["adaptive_history"]["previous_mean"],
                "previous_previous_mean": meta["scheduler"]["previous_previous_mean"] -
                control["adaptive_history"]["previous_previous_mean"],
                "reference_mean": meta["scheduler"]["reference_mean"] -
                control["adaptive_history"]["reference_mean"],
                "stagnant_samples": meta["scheduler"]["stagnant"] -
                control["adaptive_history"]["stagnant_samples"]},
            "vectors": vectors,
            "mass": scalar_rows(base, 0x48, state["masses"]),
            "plane_contact": scalar_rows(base, 0x90, [0.] * COUNT),
            "previous_force_zero_rows": previous_zero,
            "selected_bulk": selected_bulk(
                raw[FULL_BYTES - BASE_BYTES:], state, bulk,
                int(meta["state_begin"], 16)),
        })
    return {"schema": 1, "kind": "sport_case2_native_source_entry_comparison",
            "status": ("entry_comparison_full_native_packet_set" if scheduled else
                       "provisional_partial_recorder_missing_scheduled_packet"),
            "source_manifest_sha256": sha(source_dir / "manifest.json"),
            "native_case1_success_sha256": success["sha256"],
            "setup_to_enter_node_and_bulk_bitwise_equal": True,
            "case2_first_step_exit_packet_sha256": exit_meta["sha256"],
            "case2_first_step_scheduled_packet_sha256": scheduled,
            "phases": phases}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native", type=Path, default=NATIVE)
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = compare(args.native, args.source)
    if args.out.exists():
        raise ValueError("Fresh report path required")
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(json.dumps({"status": result["status"],
                      "node_forces_equal": [p["vectors"]["stored_force"]["bitwise_equal_rows"]
                                            for p in result["phases"]]}))


if __name__ == "__main__":
    main()
