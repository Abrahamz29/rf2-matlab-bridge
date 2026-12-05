"""Carry source gas state through linked R1 gas/volume updates."""
from __future__ import annotations

import argparse
from dataclasses import asdict, replace
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]
from analyze_r1_linked_wear_motion import load
from compare_r1_initial_segments import _source_query
from tyres.reconstruction.gas_state import GasState, initialize_gas
from tyres.reconstruction.lookup_runtime import evaluate_cubic
from tyres.reconstruction.runtime_gas_pressure import PreparedGasCp, update_gas_pressure
from tyres.reconstruction.runtime_source_gas_cp import source_gas_cp_records
from tyres.reconstruction.runtime_source_gas_factor import source_gas_factor
from tyres.reconstruction.tgm_input import load_tgm


def initial_state(folder: Path, *, gauge_pressure_pa=150000.0, temperature_k=298.15):
    before = json.loads((folder / 'before.json').read_text())
    manifest = json.loads((folder / 'manifest.json').read_text())
    source = Path(before['target_tgm'])
    if hashlib.sha256(source.read_bytes()).hexdigest() != manifest['target_tgm_sha256']:
        raise ValueError('Pinned source TGM changed')
    lookup, _ = _source_query(source, (gauge_pressure_pa, temperature_k, 0.0))
    volume = evaluate_cubic(lookup['coefficients_float64'], 0.0)
    return initialize_gas(volume, gauge_pressure_pa, temperature_k)


def contact_load_from_force(force_replay: dict) -> float:
    """Native 989870 +12d8 adds nonnegative patch half-load before dispatch."""
    replay = force_replay.get('replay', force_replay)
    total = 0.0
    for row in replay['contacts']:
        for bristle in row['result']['bristles']:
            normal = bristle['replay'].get('stages', {}).get('normal')
            if normal is not None:
                total = normal['diagnostic_12d8'] + total
    return total


def replay_step(folder: Path, step: int, *, incoming_state: GasState | None = None,
                incoming_temperature: float | None = None,
                rotation_squared: float | None = None,
                carcass_temperature: float | None = None,
                contact_load_n: float | None = None):
    folder = Path(folder)
    manifest = json.loads((folder / 'manifest.json').read_text())
    before = json.loads((folder / 'before.json').read_text())
    tgm = Path(before['target_tgm'])
    model = load_tgm(tgm).require_valid()
    if model.sha256 != manifest['target_tgm_sha256']:
        raise ValueError('Pinned source gas TGM mismatch')
    runtime, thread = manifest['runtime'], manifest['thread']
    _, a = load(folder, step, 'gas_enter', runtime, thread)
    _, b = load(folder, step, 'gas_leave', runtime, thread)
    _, entry = load(folder, step, 'runtime_enter', runtime, thread)
    raw, native = a['runtime_header'], b['runtime_header']
    d = lambda off: struct.unpack_from('<d', raw, off)[0]
    seed = (GasState(*(d(o) for o in (0x12b0, 0x12b8, 0x12c0, 0x12c8)))
            if incoming_state is None else incoming_state)
    if incoming_temperature is not None:
        seed = replace(seed, temperature_k=incoming_temperature)
    cp_source = source_gas_cp_records(model)
    cp = PreparedGasCp(cp_source['axis'], cp_source['values'],
                       struct.unpack_from('<4f', raw, 0x1288))
    if rotation_squared is None:
        x, y, z = struct.unpack_from('<3d', entry['runtime_header'], 0xef0)
        rotation_squared = (x * x + y * y) + z * z
    queries = []

    def coefficients(p, t, w):
        query, _ = _source_query(tgm, (p, t, w))
        queries.append((p, t, w))
        return query['coefficients_float64']

    result = update_gas_pressure(
        seed, thermal_enabled=bool(raw[0x13d0]), cp=cp,
        gas_factor_1268=source_gas_factor(model)['factor_1268'],
        carcass_temperature=d(0x12d0) if carcass_temperature is None else carcass_temperature,
        rotation_squared=rotation_squared,
        contact_normal_load=d(0x12d8) if contact_load_n is None else contact_load_n,
        volume_coefficients=coefficients)
    values = tuple(asdict(result.state).values())
    expected = tuple(struct.unpack_from('<d', native, off)[0]
                     for off in (0x12b0, 0x12b8, 0x12c0, 0x12c8))
    exact = tuple(struct.pack('<d', x) == struct.pack('<d', y)
                  for x, y in zip(values, expected))
    report = dict(step=step, exact_fields=sum(exact), total_fields=4,
                  source_state=asdict(result.state), native_state=dict(
                      zip(asdict(result.state), expected)),
                  max_abs_error=max(abs(x - y) for x, y in zip(values, expected)),
                  queries=len(queries), source_state_carry=incoming_state is not None,
                  source_sector_temperature=incoming_temperature is not None,
                  source_contact_load=contact_load_n is not None,
                  source_carcass_temperature=carcass_temperature is not None,
                  cp_boundary_policy='captured static reader descriptor',
                  iterations=result.iterations)
    return result, report


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('capture', type=Path)
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error('Choose a fresh report path')
    manifest = json.loads((a.capture / 'manifest.json').read_text())
    reports = [replay_step(a.capture, step)[1]
               for step in range(1, manifest['motion']['runtime_steps'] + 1)]
    a.out.write_text(json.dumps(dict(rows=reports), indent=2, allow_nan=False) + '\n')
    print(json.dumps([dict(step=r['step'], exact_fields=r['exact_fields'],
                           max_abs_error=r['max_abs_error']) for r in reports], indent=2))
