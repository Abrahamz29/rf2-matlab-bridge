"""Source TGM lookup and same-run ring state to four collision-entry states."""
from __future__ import annotations

import argparse
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]
from analyze_r1_linked_wear_motion import load
from compare_r1_initial_segments import _source_query, _field
from compare_r1_linked_ring_frame import state, triples
from compare_r1_linked_ring_coupling import fields
from tyres.reconstruction.runtime_caller_prepare import prepare_collision_ring


def replay_step(folder: Path, step: int, *, incoming_state=None,
                incoming_header: bytes | None = None, return_header: bool = False):
    folder = Path(folder)
    manifest = json.loads((folder / 'manifest.json').read_text())
    before = json.loads((folder / 'before.json').read_text())
    tgm = Path(before['target_tgm'])
    if hashlib.sha256(tgm.read_bytes()).hexdigest() != manifest['target_tgm_sha256']:
        raise ValueError('Pinned source TGM changed')
    runtime, thread = manifest['runtime'], manifest['thread']
    _, a = load(folder, step, 'runtime_enter', runtime, thread)
    _, b = load(folder, step, 'collision_enter', runtime, thread)
    entry = a['runtime_header'] if incoming_header is None else incoming_header
    native = b['runtime_header']
    if len(entry) != 0x1408 or len(native) != 0x1408 or entry[0x13d2] != 1:
        raise ValueError('Full header and enabled ring preparation required')
    prior = state(entry[0xe10:0xf68]) if incoming_state is None else incoming_state
    temperatures = [triples(entry, 0x450 + i * 0x60, 1)[0] for i in range(8)]
    mean = temperatures[0]
    for temperature in temperatures[1:]:
        mean = mean + temperature
    mean = mean * triples(entry, 0x3f0, 1)[0]
    x, y, z = prior.angular_velocity
    omega_squared = (x * x + y * y) + z * z
    query = (triples(entry, 0x12c8, 1)[0] - 101325.0, mean, omega_squared)
    lookup, model = _source_query(tgm, query)
    if _field(model, 'Realtime', 'MassInertiaMultiplier', 4) != (1.0, 1.0, 1.0, 1.0):
        raise NotImplementedError('This R1 preparation admits unit multipliers only')
    source_base_mass = _field(model, 'QuasiStaticAnalysis', 'RingMass', 1)[0]
    source52 = tuple(lookup['runtime52'])
    result = prepare_collision_ring(
        prior, source52, old_cached_inertia=triples(entry, 0xf70),
        sector_inertias=tuple(triples(entry, 0x438 + i * 0x60) for i in range(8)),
        base_mass=source_base_mass,
        sector_removed_masses=tuple(triples(entry, 0x418 + i * 0x60, 1)[0]
                                    for i in range(8)))
    comparisons = fields(dict(state=asdict(result.state),
                              cached_inertia=result.cached_inertia,
                              mass=result.mass, force=result.force, torque=result.torque,
                              mean_temperature=mean),
                         dict(state=asdict(state(native[0xe10:0xf68])),
                              cached_inertia=triples(native, 0xf70),
                              mass=triples(native, 0xe18, 1)[0],
                              force=triples(native, 0xe20), torque=triples(native, 0xf38),
                              mean_temperature=triples(native, 0x12d0, 1)[0]))
    native52 = struct.unpack_from('<52f', native, 0x1020)
    exact52 = sum(struct.pack('<f', x) == struct.pack('<f', y)
                  for x, y in zip(source52, native52))
    header = bytearray(entry)
    for offset, key, count in ((0xe50, 'position', 3), (0xe38, 'velocity', 3),
            (0xea0, 'orientation', 9), (0xf20, 'momentum', 3),
            (0xef0, 'angular_velocity', 3), (0xe68, 'inverse_mass', 1),
            (0xf50, 'principal_inertia', 3), (0xf08, 'inverse_principal_inertia', 3),
            (0xe70, 'inverse_world_inertia', 6)):
        value = getattr(result.state, key)
        struct.pack_into('<' + str(count) + 'd', header, offset,
                         *((value,) if count == 1 else value))
    struct.pack_into('<I', header, 0xee8, result.state.rotation_counter)
    struct.pack_into('<d', header, 0xe18, result.mass)
    struct.pack_into('<3d', header, 0xf70, *result.cached_inertia)
    struct.pack_into('<3d', header, 0xe20, *result.force)
    struct.pack_into('<3d', header, 0xf38, *result.torque)
    struct.pack_into('<d', header, 0x12d0, mean)
    struct.pack_into('<52f', header, 0x1020, *source52)
    report = dict(step=step, fields=comparisons,
                                exact_scalars=sum(v['bitwise_equal']
                                                  for v in comparisons.values()),
                                total_scalars=len(comparisons),
                                source_runtime52_exact=exact52,
                                query=query,
                                source_base_ring_mass=source_base_mass,
                                incoming_source_ring=incoming_state is not None,
                                incoming_source_header=incoming_header is not None,
                                header_exact_bytes=sum(x == y for x, y in zip(header, native)),
                                header_total_bytes=len(native),
                                max_abs_error=max(abs(v['error'])
                                                  for v in comparisons.values()))
    return (result, lookup, report, bytes(header)) if return_header else (result, lookup, report)


def compare(folder: Path):
    manifest = json.loads((folder / 'manifest.json').read_text())
    rows = [replay_step(folder, step)[2]
            for step in range(1, manifest['motion']['runtime_steps'] + 1)]
    return dict(capture=str(folder), rows=rows,
                exact_scalars=sum(r['exact_scalars'] for r in rows),
                total_scalars=sum(r['total_scalars'] for r in rows),
                runtime52_exact=sum(r['source_runtime52_exact'] for r in rows),
                runtime52_fields=52 * len(rows),
                scope='TGM lookup and captured runtime-entry ring/sector/gas/cache '
                      'inputs produce collision-entry ring state; no contact or '
                      'sector evolution is generated in this comparator.')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('capture', type=Path)
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error('Choose a fresh report path')
    report = compare(a.capture)
    a.out.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    print(json.dumps({k: v for k, v in report.items() if k != 'rows'}, indent=2))
