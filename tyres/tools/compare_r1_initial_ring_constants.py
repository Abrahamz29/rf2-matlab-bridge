"""Source initial lookup, ring mass/inertia and damping for linked R1 capture."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]
from compare_r1_initial_segments import _source_query, _field
from compare_r1_linked_ring_coupling import fields
from tyres.reconstruction.runtime_ring_damping import initial_ring_damping


def source_constants(tgm: Path, *, gauge_pressure_pa: float, temperature_k: float):
    lookup, model = _source_query(tgm, (gauge_pressure_pa, temperature_k, 0.0))
    return constants_from_lookup(model, lookup['runtime52'])


def constants_from_lookup(model, runtime52):
    multipliers = _field(model, 'Realtime', 'MassInertiaMultiplier', 4)
    if multipliers != (1.0, 1.0, 1.0, 1.0):
        raise NotImplementedError('This R1 constructor check admits unit multipliers only')
    mass = _field(model, 'QuasiStaticAnalysis', 'RingMass', 1)[0]
    inertia = tuple(_field(model, 'QuasiStaticAnalysis', 'RingInertiaStandard', 3))
    ratios = tuple(_field(model, 'Realtime', 'TemporaryRingDamper', 6))
    damping = initial_ring_damping(runtime52, mass=mass,
                                   principal_inertia=inertia, damping_ratios=ratios)
    return dict(mass=mass, principal_inertia=inertia, stiffness=(1.0,) * 6,
                damping=damping, runtime52=runtime52, damping_ratios=ratios)


def compare(folder: Path, *, gauge_pressure_pa=150000.0, temperature_k=298.15):
    manifest = json.loads((folder / 'manifest.json').read_text())
    before = json.loads((folder / 'before.json').read_text())
    tgm = Path(before['target_tgm'])
    if hashlib.sha256(tgm.read_bytes()).hexdigest() != manifest['target_tgm_sha256']:
        raise ValueError('Pinned source TGM changed')
    meta = json.loads((folder / 'thermal/016.json').read_text())
    raw = (folder / 'thermal/016.bin').read_bytes()
    if (meta['phase'], meta['edge'], meta['step'], meta['runtime'], meta['thread'],
            meta['sha256']) != ('constructor', 'leave', 0, manifest['runtime'],
                               manifest['thread'], hashlib.sha256(raw).hexdigest()):
        raise ValueError('Linked constructor phase required')
    source = source_constants(tgm, gauge_pressure_pa=gauge_pressure_pa,
                               temperature_k=temperature_k)
    native = dict(mass=struct.unpack_from('<d', raw, 0xf68)[0],
                  principal_inertia=struct.unpack_from('<3d', raw, 0xf50),
                  stiffness=struct.unpack_from('<6d', raw, 0x1370),
                  damping=struct.unpack_from('<6d', raw, 0x13a0))
    observed = fields({key: source[key] for key in native}, native)
    native52 = struct.unpack_from('<52f', raw, 0x1020)
    exact52 = sum(struct.pack('<f', a) == struct.pack('<f', b)
                  for a, b in zip(source['runtime52'], native52))
    return dict(capture=str(folder), scenario_gauge_pressure_pa=gauge_pressure_pa,
                scenario_temperature_k=temperature_k, initial_rotation_squared=0.0,
                exact_scalars=sum(v['bitwise_equal'] for v in observed.values()),
                total_scalars=len(observed), runtime52_exact=exact52,
                runtime52_fields=52, fields=observed, source_constants=source,
                scope='Pinned R1 with unit mass/inertia multipliers and default unit '
                      'ring spring multipliers. Start P/T are explicit scene inputs; '
                      'start lookup uses zero rotation, not later UI/ring speed.')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('capture', type=Path)
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error('Choose a fresh report path')
    report = compare(a.capture)
    a.out.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    print(json.dumps({key: report[key] for key in ('exact_scalars', 'total_scalars',
                                                 'runtime52_exact')}, indent=2))
