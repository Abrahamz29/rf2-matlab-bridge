"""Read-only source step 1000 versus linked native Case-2 display boundary."""
from __future__ import annotations

import argparse
from dataclasses import asdict, replace
import json
from pathlib import Path
import struct
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]

from capture_rf2_sport_case2_success import validate_capture  # noqa: E402
from compare_sport_case1_earlysteps import FIELDS, compare_active_previous, compare_vector  # noqa: E402
from compare_sport_case1_late_bracket import selected_bulk  # noqa: E402
from compare_sport_case2_entry_partial import scalar_rows, sha  # noqa: E402
from compare_sport_case2_firststep import contact_rows  # noqa: E402
from solve_sport_case2_bounded import _start, ENTRY, FIRSTSTEP  # noqa: E402
from sport_case2_checkpoint import load  # noqa: E402
from solve_sport_case1_bounded import ACTIVE, COUNT, SECTIONS, refresh_display_getters  # noqa: E402
from tyres.reconstruction.qsa_automated import adaptive_update  # noqa: E402
from tyres.reconstruction.qsa_axisymmetric import axisymmetric_step  # noqa: E402
from tyres.reconstruction.qsa_bulk_topology import AxisymmetricBulkTopology  # noqa: E402
from tyres.reconstruction.qsa_convergence import completion_metric  # noqa: E402
from tyres.reconstruction.qsa_display import update_axisymmetric_display  # noqa: E402

OUT = ROOT / 'tyres/output/reconstruction'
NATIVE = OUT / 'sport225-case2-success-20261204-run2'
SOURCE999 = OUT / 'sport225-case2-source-bounded-999-20261204.checkpoint'


def compare(native_dir: Path, source999: Path) -> dict:
    before = json.loads((native_dir / 'before.json').read_text(encoding='utf-8'))
    observation = validate_capture(native_dir, before)
    if observation != json.loads((native_dir / 'observation.json').read_text(encoding='utf-8')):
        raise ValueError('Native observation changed')
    manifest = json.loads((native_dir / 'manifest.json').read_text(encoding='utf-8'))
    if manifest['source_sha256'] != before['source_sha256'] or manifest['tgm_sha256'] != before['tgm_sha256']:
        raise ValueError('Native executable/TGM identity')
    prior, prepared, settings, _, _, _, source, _ = _start(ENTRY, FIRSTSTEP)
    if source['tgm'] != before['tgm_sha256'] or source['executable'] != before['source_sha256']:
        raise ValueError('Source/native identity')
    state, contact, history, steps, display_counter, _ = load(
        source999, prepared.state, expected_source=source, count=COUNT)
    if steps != 999 or history.counter != 68999 or display_counter != 71:
        raise ValueError('Source 999 control')
    assembly = {**prepared.assembly_inputs,
                'bulk_topology': AxisymmetricBulkTopology.prepare(state.bulk_groups, COUNT)}
    integrated = axisymmetric_step(
        state, assembly_inputs=assembly, gas=prepared.gas,
        step_factor=settings['step_factor'], time_scale=settings['time_scale_s'],
        previous_plane_magnitudes=contact, auto_damping=True,
        goal_load=settings['goal_load_n'], capture_stages=False, _validated=True)
    state = integrated.state
    contact = integrated.assembly.plane_magnitudes
    previous = struct.pack('<' + str(ACTIVE * 3) + 'd',
                           *(x for row in integrated.previous_forces for x in row))
    metric = completion_metric(state.forces[:ACTIVE], total_mass=prior['total_mass'],
                               full_state_count=COUNT, section_count=SECTIONS,
                               axisymmetric=True)
    phases = [('exit', state, contact, history, display_counter, metric)]
    scheduled = adaptive_update(history, mean_force=metric.mean_force_norm,
                                ramp=state.ramp, user_dt_multiplier=settings['step_factor'],
                                round_to_int=round)
    history = scheduled.history
    state = replace(state, ramp=scheduled.ramp)
    if metric.complete:
        raise ValueError('Source 1000 unexpectedly complete before display')
    display = update_axisymmetric_display(
        state, symmetric=True, counter=display_counter,
        profile_count=49, layer_count=2, section_count=SECTIONS)
    state, display_counter = display.state, display.counter
    state, contact = refresh_display_getters(
        state, contact, assembly_inputs=assembly, gas=prepared.gas)
    phases.append(('scheduled', state, contact, history, display_counter,
                   completion_metric(state.forces[:ACTIVE], total_mass=prior['total_mass'],
                                     full_state_count=COUNT, section_count=SECTIONS,
                                     axisymmetric=True)))
    rows = []
    for phase, s, c, h, dc, m in phases:
        name = f'case2_first_display_{phase}'
        meta = json.loads((native_dir / f'{name}.json').read_text(encoding='utf-8'))
        raw = (native_dir / f'{name}.bin').read_bytes()
        if sha(native_dir / f'{name}.bin') != meta['sha256'] or meta['step'] != 999:
            raise ValueError(f'Native {phase} packet identity')
        base = raw[:0x2d0 + COUNT * 0xb0]
        native_forces = tuple(struct.unpack_from('<3d', base, 0x2d0 + i * 0xb0)
                              for i in range(ACTIVE))
        native_metric = completion_metric(native_forces, total_mass=prior['total_mass'],
                                          full_state_count=COUNT, section_count=SECTIONS,
                                          axisymmetric=True)
        rotations = tuple(tuple(tuple(record.rotation for record in cell.tetra_records)
                                for cell in group) for group in s.bulk_groups)
        vectors = {key: compare_vector(base, [list(v) for v in getattr(s, field)], offset)
                   for key, (offset, field) in FIELDS.items()}
        rows.append(dict(phase=phase, native_packet_sha256=meta['sha256'],
                         source_step_counter=s.step_counter,
                         native_display_counter=meta['display_counter'],
                         source_display_counter=dc,
                         native_getter_count=meta['ui_getter_count'],
                         native_case2_getter_count=len(meta['case2_getter_calls']),
                         scheduler_differences={
                             'counter': meta['scheduler']['counter'] - h.counter,
                             'previous_mean': meta['scheduler']['previous_mean'] - h.previous_mean,
                             'previous_previous_mean': meta['scheduler']['previous_previous_mean'] - h.previous_previous_mean,
                             'reference_mean': meta['scheduler']['reference_mean'] - h.reference_mean,
                             'stagnant_samples': meta['scheduler']['stagnant'] - h.stagnant_samples},
                         ramp_difference=struct.unpack_from('<d', base, 0x18)[0] - s.ramp,
                         damping_difference=struct.unpack_from('<d', base, 0x28)[0] - s.damping,
                         convergence=dict(native_error_n=native_metric.combined_error,
                                          source_error_n=m.combined_error,
                                          difference_n=native_metric.combined_error - m.combined_error,
                                          native_complete=native_metric.complete,
                                          source_complete=m.complete),
                         vectors=vectors,
                         mass=scalar_rows(base, 0x48, s.masses),
                         contact=contact_rows(base, struct.pack(f'<{COUNT}d', *c)),
                         active_previous_force=compare_active_previous(base, previous),
                         selected_bulk=selected_bulk(base + raw[-(3 * 48 * 0xbf8):],
                                                     {'bulk_rotations': rotations},
                                                     SimpleNamespace(state=s), int(meta['state_begin'], 16))))
    exit_meta = json.loads((native_dir / 'case2_first_display_exit.json').read_text())
    next_meta = json.loads((native_dir / 'case2_first_display_scheduled.json').read_text())
    appended = next_meta['ui_getter_calls'][exit_meta['ui_getter_count']:]
    if (len(appended) != 2 or [x['test_id'] for x in appended] != [2, 2] or
            any(x['step'] != 999 or x['display_counter'] != 72 or
                x['scheduler_counter'] != 69000 for x in appended)):
        raise ValueError('Native Case-2 first display getter cadence')
    return dict(schema=1, kind='sport225_case2_first_display_source_comparison',
                native_manifest_sha256=sha(native_dir / 'manifest.json'),
                source999_manifest_sha256=sha(source999 / 'manifest.json'),
                source_only_step1000=True,
                native_case2_getter_calls_at_first_display=appended,
                case1_carryover_getter_count_matches=len(appended) == 2,
                rows=rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--native', type=Path, default=NATIVE)
    parser.add_argument('--source999', type=Path, default=SOURCE999)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    result = compare(args.native, args.source999)
    if args.out.exists():
        raise FileExistsError('Fresh report path required')
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    print(json.dumps({'force_exact_rows': [r['vectors']['stored_force']['bitwise_equal_rows']
                                            for r in result['rows']],
                      'getter_count': len(result['native_case2_getter_calls_at_first_display'])}))


if __name__ == '__main__':
    main()
