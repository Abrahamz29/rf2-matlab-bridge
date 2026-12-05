"""Audit same-run R1 motion/wear packets without filling missing source state."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct


PHASES = ('runtime_enter', 'collision_enter', 'collision_leave',
          'force_enter', 'force_leave', 'gas_enter', 'gas_leave',
          'coupling_enter', 'coupling_leave', 'frame_enter',
          'frame_leave', 'runtime_leave')
POOL_BYTES = 504 * 0x108


def load(folder: Path, step: int, phase: str, runtime: str, thread: int):
    sub = folder / 'motion' / f'{step:02d}'
    meta = json.loads((sub / f'{phase}-ranges.json').read_text())
    raw = (sub / f'{phase}.bin').read_bytes()
    if (meta['phase'], meta['step'], meta['runtime'], meta['thread']) != (
            phase, step, runtime, thread) or \
            meta['sha256'] != hashlib.sha256(raw).hexdigest():
        raise ValueError(f'Linked motion packet identity/hash {step}/{phase}')
    ranges = {x['label']: raw[x['offset']:x['offset'] + x['size']]
              for x in meta['ranges']}
    if sum(x['size'] for x in meta['ranges']) != len(raw):
        raise ValueError('Motion packet extent')
    return meta, ranges


def thickness_changes(before: bytes, after: bytes):
    if len(before) != POOL_BYTES or len(after) != POOL_BYTES:
        raise ValueError('Complete 504-record pool required')
    rows = []
    for i in range(504):
        old = struct.unpack_from('<d', before, i * 0x108 + 0x30)[0]
        new = struct.unpack_from('<d', after, i * 0x108 + 0x30)[0]
        if old != new:
            rows.append(dict(pool_index=i, before_m=old, after_m=new,
                             removal_m=old - new))
    return rows


def vector(runtime: bytes, offset: int) -> tuple[float, float, float]:
    return struct.unpack_from('<3d', runtime, offset)


def analyze(folder: Path) -> dict:
    folder = Path(folder)
    manifest = json.loads((folder / 'manifest.json').read_text())
    motion = manifest['motion']
    runtime, thread = manifest['runtime'], manifest['thread']
    if (motion['runtime'], motion['thread']) != (runtime, thread):
        raise ValueError('Motion/primary runtime owner mismatch')
    steps = motion['runtime_steps']
    rows = []
    for step in range(1, steps + 1):
        phases = {phase: load(folder, step, phase, runtime, thread)
                  for phase in PHASES}
        m = {phase: pair[0] for phase, pair in phases.items()}
        r = {phase: pair[1] for phase, pair in phases.items()}
        changes = thickness_changes(r['force_enter']['pool'],
                                    r['force_leave']['pool'])
        positive = [x for x in changes if x['removal_m'] > 0]
        if len(positive) != m['force_leave']['positive_wear_cells']:
            raise ValueError('Wear event count differs from native recorder')
        if positive and max(x['removal_m'] for x in positive) != m[
                'force_leave']['max_removal_m']:
            raise ValueError('Wear event magnitude differs from native recorder')
        rows.append(dict(
            step=step,
            collision_pool_to_force_entry_exact=(
                r['collision_leave']['pool'] == r['force_enter']['pool']),
            force_leave_to_gas_entry_pool_exact=(
                r['force_leave']['pool'] == r['gas_enter']['pool']),
            gas_entry_to_leave_pool_exact=(
                r['gas_enter']['pool'] == r['gas_leave']['pool']),
            force_to_gas_force_exact=(
                vector(r['force_leave']['runtime_header'], 0xe20) ==
                vector(r['gas_enter']['runtime_header'], 0xe20)),
            gas_to_coupling_force_exact=(
                vector(r['gas_leave']['runtime_header'], 0xe20) ==
                vector(r['coupling_enter']['ring_body'], 0x10)),
            coupling_to_frame_body_exact=(
                r['coupling_leave']['ring_body'] == r['frame_enter']['ring_body']),
            frame_to_runtime_body_exact=(
                r['frame_leave']['ring_body'] == r['runtime_leave']['ring_body']),
            positive_wear_cells=len(positive), thickness_changes=changes,
            collision_active=struct.unpack_from('<I',
                r['collision_leave']['runtime_header'], 0xd68)[0],
            force_active=struct.unpack_from('<I',
                r['force_enter']['runtime_header'], 0xd68)[0],
            coupled_body=m['coupling_enter']['coupled_body'],
            external_acceleration=struct.unpack('<3d',
                r['frame_enter']['external_acceleration']),
            ring_position_enter=vector(r['runtime_enter']['runtime_header'], 0xe50),
            ring_position_leave=vector(r['runtime_leave']['runtime_header'], 0xe50)))
    first = {phase: load(folder, 1, phase, runtime, thread)
             for phase in ('force_enter', 'force_leave')}
    pre = first['force_enter'][1]
    if any(label not in pre for label in (
            'terrain_material_0', 'terrain_material_1', 'default_rgba')):
        raise ValueError('Terrain descriptors absent before first force')
    first_positive = next((x['step'] for x in rows if x['positive_wear_cells']), None)
    if first_positive != motion['wear_step']:
        raise ValueError('First positive wear step mismatch')
    return dict(capture=str(folder), runtime=runtime, thread=thread,
                result=motion['result'], steps=steps,
                pre_force_descriptor_lengths={key: len(pre[key]) for key in
                    ('terrain_material_0','terrain_material_1','default_rgba')},
                pre_force_descriptor_sha256={key: hashlib.sha256(pre[key]).hexdigest()
                    for key in ('terrain_material_0','terrain_material_1','default_rgba')},
                first_positive_wear_step=first_positive,
                post_wear_followup_present=(first_positive is not None and
                                            first_positive < steps),
                rows=rows,
                boundary='Native linked provenance and physical state continuity; '
                         'source ring/collision/heat/wear replay comparison remains separate')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('capture', type=Path)
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error('Choose a fresh report path')
    result = analyze(a.capture)
    a.out.write_text(json.dumps(result, indent=2, allow_nan=False))
    print(json.dumps({key: result[key] for key in (
        'result', 'steps', 'first_positive_wear_step',
        'post_wear_followup_present')}, indent=2))
