"""Capture linked Sport225 Case-3 display/success and Case-4 setup.

Arm a virgin idle one-point tTool process. The operator starts Run Automated;
this recorder only reads target memory and detaches after Case-4 setup.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import struct
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from capture_rf2_qsa_matrix import SOURCE_SHA as EXE_SHA, digest, save_json
from capture_rf2_qsa_snapshot import capture
from capture_rf2_sport_qsa_matrix_probe import AXES, NODES, PROBE_SHA, probe_record
from capture_rf2_sport_patch_rotation_refresh import validate_bulk_idle
from capture_rf2_sport_case0_force_phases import PROLOGUES
from capture_rf2_sport_case2_success import (
    BASE_BYTES, CASE2_BYTES, FULL_BYTES, STATE_COUNT,
    validate_capture as validate_case2,
)
from tyres.reconstruction.qsa_convergence import completion_metric

HEADER3 = 0x3d8
EXTRA = HEADER3 - 0x2a0
CASE3_BYTES = CASE2_BYTES + EXTRA
KINDS = ("case3_setup_exit", "case3_first_step_enter",
         "case3_first_step_exit", "case3_first_step_scheduled")


def validate_capture(out: Path, before: dict) -> dict:
    prior = validate_case2(out, before)
    matrix_meta = json.loads((out / "case2_matrix.json").read_text())
    matrix_raw = (out / "case2_matrix.bin").read_bytes()
    success = json.loads((out / "case2_success.json").read_text())
    if (len(matrix_raw) != EXTRA or matrix_meta["total_bytes"] != EXTRA or
            matrix_meta["sha256"] != digest(matrix_raw) or
            matrix_meta["qsa"] != before["qsa"] or
            matrix_meta["thread"] != success["thread"] or
            matrix_meta["test_id"] != 2 or
            matrix_meta["step"] != success["step"] or
            matrix_meta["scheduler_counter"] != success["scheduler"]["counter"] or
            matrix_meta["display_counter"] != success["display_counter"] or
            int(matrix_meta["address"], 16) != int(before["qsa"], 16) + 0x2a0):
        raise ValueError("Case-2 same-callback matrix packet")
    matrix = struct.unpack_from("<36d", matrix_raw, 0x18)
    case3_completion = json.loads((out / "case3_completion.json").read_text())
    rows = []
    previous_calls = success["ui_getter_calls"]
    allocations = None
    for kind in KINDS:
        meta = json.loads((out / f"{kind}.json").read_text())
        raw = (out / f"{kind}.bin").read_bytes()
        expected_ranges = ("qsa_header_matrix", "scheduler_globals", "states",
                           "profile", "controller", "selected_bulk")
        if (len(raw) != CASE3_BYTES or meta["total_bytes"] != CASE3_BYTES or
                meta["sha256"] != digest(raw) or
                meta["qsa"] != before["qsa"] or
                meta["controller"] != before["controller"] or
                meta["thread"] != success["thread"] or
                tuple(r["label"] for r in meta["ranges"]) != expected_ranges or
                meta["ranges"][0]["size"] != HEADER3 or
                meta["ranges"][1]["offset"] != HEADER3 or
                meta["ranges"][2]["offset"] != HEADER3 + 0x30 or
                meta["ranges"][5]["offset"] != FULL_BYTES + EXTRA or
                meta["selected_sections"] != [0, 1, 121] or
                meta["cells_per_section"] != NODES - 1 or
                meta["cell_size"] != 0xbf8):
            raise ValueError(f"{kind}: packet identity/layout")
        current_allocations = (meta["state_begin"], meta["profile_begin"],
                               meta["cells_begin"])
        if allocations is None:
            allocations = current_allocations
        elif current_allocations != allocations:
            raise ValueError("Case-3 allocation changed within first step")
        header = raw[:HEADER3]
        step = struct.unpack_from("<I", header, 4)[0]
        test = struct.unpack_from("<I", header, 0x258)[0]
        counter = struct.unpack_from("<I", raw, HEADER3 + 0x18)[0]
        if (step != meta["step"] or test != meta["test_id"] or
                counter != meta["scheduler"]["counter"] or
                struct.unpack_from("<II", header, 0x118) != (2, 122) or
                (kind != "case3_setup_exit" and
                 (header[0] != 0 or test != 3 or header[0x40] != 1 or
                  struct.unpack_from("<d", header, 0x48)[0] !=
                  AXES["GaugePressure"] + 101325. or
                  struct.unpack_from("<d", header, 0x60)[0] !=
                  AXES["CarcassTemperature"] or
                  struct.unpack_from("<d", header, 0x68)[0] !=
                  AXES["RotationSquared"] or
                  struct.unpack_from("<3d", header, 0xc8) !=
                  (0., before["total_mass"] * 40., 0.) or
                  struct.unpack_from("<3d", header, 0xe0) != (0., 0., 0.)))):
            raise ValueError(f"{kind}: Case-3 full-3D condition")
        calls = meta["ui_getter_calls"]
        if (meta["ui_getter_count"] != len(calls) or len(calls) > 400 or
                calls[:len(previous_calls)] != previous_calls or
                any(c["index"] != i or c["thread"] != meta["thread"]
                    for i, c in enumerate(calls))):
            raise ValueError(f"{kind}: getter chronology")
        previous_calls = calls
        rows.append({"kind": kind, "packet_sha256": digest(raw),
                     "state_sha256": digest(raw[HEADER3+0x30:BASE_BYTES+EXTRA]),
                     "step": step, "test_id": test,
                     "scheduler_counter": counter,
                     "display_counter": meta["display_counter"],
                     "getter_count": len(calls)})
    if ([(r["step"], r["scheduler_counter"]) for r in rows] !=
            [(0xffffffff, 98000), (0xffffffff, 98000),
             (0, 98000), (0, 98001)] or
            case3_completion.get("case0_steps") != 20000 or
            case3_completion.get("case1_steps") != 48000 or
            case3_completion.get("case2_steps") != 30000 or
            case3_completion.get("case3_steps_seen") != 1 or
            case3_completion.get("getter_count") != rows[-1]["getter_count"]):
        raise ValueError("Case-3 first-step phase chronology")
    return {"same_invocation": True, "case2": prior,
            "case2_matrix_sha256": digest(matrix_raw),
            "case2_matrix_c_3_0": matrix[18],
            "case2_matrix_c_3_3": matrix[21],
            "case3_phases": rows}


validate_firststep = validate_capture


def validate_capture(out: Path, before: dict) -> dict:
    first = validate_firststep(out, before)
    prior = json.loads((out / 'case3_first_step_scheduled.json').read_text())
    names = ('case3_first_display_exit', 'case3_first_display_scheduled',
             'case3_success', 'case4_setup_exit')
    rows = []
    calls = prior['ui_getter_calls']
    for name in names:
        meta = json.loads((out / f'{name}.json').read_text())
        raw = (out / f'{name}.bin').read_bytes()
        if (len(raw) != CASE3_BYTES or meta['total_bytes'] != CASE3_BYTES or
                meta['sha256'] != digest(raw) or
                meta['qsa'] != before['qsa'] or
                meta['controller'] != before['controller'] or
                meta['thread'] != prior['thread'] or
                meta['state_begin'] != prior['state_begin'] or
                meta['profile_begin'] != prior['profile_begin'] or
                meta['cells_begin'] != prior['cells_begin'] or
                meta['selected_sections'] != [0, 1, 121] or
                tuple(r['label'] for r in meta['ranges']) !=
                ('qsa_header_matrix', 'scheduler_globals', 'states',
                 'profile', 'controller', 'selected_bulk') or
                meta['ranges'][5]['offset'] != FULL_BYTES + EXTRA or
                meta['ui_getter_count'] != len(meta['ui_getter_calls']) or
                meta['ui_getter_calls'][:len(calls)] != calls):
            raise ValueError(f'{name}: packet identity/layout/getter chronology')
        calls = meta['ui_getter_calls']
        rows.append(dict(kind=name, packet_sha256=digest(raw),
                         state_sha256=digest(raw[HEADER3+0x30:BASE_BYTES+EXTRA]),
                         selected_bulk_sha256=digest(raw[FULL_BYTES+EXTRA:]),
                         test_id=meta['test_id'], step=meta['step'],
                         scheduler_counter=meta['scheduler']['counter'],
                         display_counter=meta['display_counter'],
                         getter_count=len(calls)))
    exit_, scheduled, success, setup = rows
    steps = success['step'] + 1
    if (exit_['test_id'] != 3 or scheduled['test_id'] != 3 or
            exit_['step'] != scheduled['step'] != 99 or
            exit_['scheduler_counter'] != 98099 or
            scheduled['scheduler_counter'] != 98100 or
            success['test_id'] != 3 or
            not 100 <= steps <= 30000 or steps % 100 or
            success['scheduler_counter'] != 98000 + steps or
            setup['step'] != 0xffffffff or
            setup['scheduler_counter'] != success['scheduler_counter']):
        raise ValueError('Case-3 boundary/success and Case-4 setup timing')
    success_notice = json.loads((out / 'case3_success_completion.json').read_text())
    setup_notice = json.loads((out / 'case4_setup_completion.json').read_text())
    if (success_notice['case2_steps'] != 30000 or
            success_notice['case3_steps'] != steps or
            success_notice['getter_count'] != success['getter_count'] or
            setup_notice['case3_steps'] != steps or
            setup_notice['getter_count'] != setup['getter_count']):
        raise ValueError('Case-3/4 completion messages')
    success_raw = (out / 'case3_success.bin').read_bytes()
    state = success_raw[HEADER3+0x30:BASE_BYTES+EXTRA]
    forces = tuple(struct.unpack_from('<3d', state, i * 0xb0)
                   for i in range(STATE_COUNT))
    metric = completion_metric(forces, total_mass=before['total_mass'],
                               full_state_count=STATE_COUNT,
                               section_count=122, axisymmetric=False)
    if not metric.complete:
        raise ValueError('Native Case-3 successful return not force-converged')
    matrix_meta = json.loads((out / 'case3_matrix.json').read_text())
    matrix_raw = (out / 'case3_matrix.bin').read_bytes()
    if (len(matrix_raw) != EXTRA or matrix_meta['sha256'] != digest(matrix_raw) or
            matrix_meta['qsa'] != before['qsa'] or
            matrix_meta['thread'] != prior['thread'] or
            matrix_meta['test_id'] != 3 or
            matrix_meta['step'] != success['step'] or
            matrix_meta['scheduler_counter'] != success['scheduler_counter'] or
            matrix_meta['display_counter'] != success['display_counter'] or
            int(matrix_meta['address'], 16) != int(before['qsa'], 16) + 0x2a0):
        raise ValueError('Case-3 same-callback matrix packet')
    matrix = struct.unpack_from('<36d', matrix_raw, 0x18)
    first_exit_meta = json.loads((out / 'case3_first_display_exit.json').read_text())
    first_scheduled_meta = json.loads((out / 'case3_first_display_scheduled.json').read_text())
    first_display_getters = first_scheduled_meta['ui_getter_calls'][
        first_exit_meta['ui_getter_count']:]
    setup_getters = json.loads((out / 'case4_setup_exit.json').read_text())[
        'ui_getter_calls'][success['getter_count']:]
    return dict(schema=1, kind='sport225_case3_boundary_success_native',
                firststep=first, milestones=rows,
                case3_completed_steps=steps,
                computed_convergence=dict(error_n=metric.combined_error,
                                          threshold_n=metric.threshold,
                                          complete=metric.complete),
                first_display_getters=first_display_getters,
                case4_setup_getters=setup_getters,
                case3_matrix_sha256=digest(matrix_raw),
                case3_matrix_fy_fz={str(i): matrix[i]
                                     for i in (7, 8, 10, 11, 13, 14, 16, 17)})


def capture_probe(pid: int, tgm: Path, out: Path, *, timeout: int = 7200) -> Path:
    if out.exists() or not 1 <= timeout <= 7200 or digest(tgm.read_bytes()) != PROBE_SHA:
        raise ValueError("Fresh output, bounded timeout, exact one-point TGM required")
    compact = probe_record(tgm)
    before = capture(pid, tgm)
    validate_bulk_idle(before, pid)
    source = Path(before["source"])
    if digest(source.read_bytes()) != EXE_SHA:
        raise ValueError("Installed ModMode executable changed")
    template = Path(__file__).with_suffix(".js").read_text(encoding="utf-8")
    if (template.count("const cfg=CONFIG") != 1 or
            template.count("Interceptor.attach(base.add(0x99f260)") != 1 or
            template.count("Interceptor.attach(base.add(0x9a3cd0)") != 1):
        raise ValueError("Case-3 boundary/success hook template changed")
    cfg = {"base": before["loaded_image_base"], "qsa": before["qsa"],
           "controller": before["controller"], "nodes": NODES,
           "layers": 2, "sections": 122,
           "axes": [AXES["GaugePressure"], AXES["CarcassTemperature"],
                    AXES["RotationSquared"]], "compact_hex": compact.hex(),
           "axis_force_prologue": PROLOGUES["axis_force"],
           "max_getters": 800}
    script = template.replace("const cfg=CONFIG", "const cfg=" + json.dumps(cfg), 1)
    out.mkdir(parents=True)
    save_json(out / "before.json", before)
    request = {"pid": pid, "script": script, "out": str(out.resolve()),
               "qsa": before["qsa"], "controller": before["controller"],
               "timeout": timeout, "max_getters": 800}
    bridge = Path(__file__).with_name("capture_rf2_sport_case3_boundary_success_bridge.mjs")
    subprocess.run(["node", str(bridge)], input=json.dumps(request), text=True, check=True)
    observation = validate_capture(out, before)
    if digest(source.read_bytes()) != EXE_SHA or digest(tgm.read_bytes()) != PROBE_SHA:
        raise ValueError("Executable/TGM changed during Case-3 boundary/success capture")
    save_json(out / "observation.json", observation)
    save_json(out / "manifest.json", {"source_sha256": EXE_SHA,
              "tgm_sha256": PROBE_SHA, "script_sha256": digest(script.encode()),
              "compact_lookup_sha256": digest(compact),
              "case2_matrix_sha256": observation["firststep"]["case2_matrix_sha256"],
              "case3_matrix_sha256": observation["case3_matrix_sha256"],
              "case3_phase_sha256": {row["kind"]: row["packet_sha256"]
                                     for row in observation["firststep"]["case3_phases"]},
              "milestone_sha256": {row["kind"]: row["packet_sha256"]
                                   for row in observation["milestones"]}})
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pid", type=int)
    parser.add_argument("tgm", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--timeout", type=int, default=7200)
    args = parser.parse_args()
    print(capture_probe(args.pid, args.tgm, args.out, timeout=args.timeout))


if __name__ == "__main__":
    main()
