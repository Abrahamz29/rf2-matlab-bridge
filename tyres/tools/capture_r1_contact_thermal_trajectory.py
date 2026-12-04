"""Capture R1 construction through its first contact-active runtime sector.

Arm while a supported non-R1 TGM is loaded and tTool is idle. After ARMED,
load pinned pTool/r1.tgm, set a contact-producing realtime deflection, then
enable Run Physics. This read-only recorder stops after the qualifying step's
gas phase; it fails after 32 runtime calls or the bounded timeout.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import struct
import subprocess

from capture_initial_segment_bvh import R1_SHA
from capture_rf2_qsa_snapshot import EXPECTED_SOURCE, capture
from capture_r1_first_thermal_trajectory import (FRIDA, sha, save,
                                                 validate_packet as validate_base_packet)

LABELS = ('runtime', 'pool', 'left', 'right', 'grid', 'materials', 'active',
          'cp_axis', 'cp_values', 'volume_pressure_axis',
          'volume_temperature_axis', 'volume_rotation_axis', 'volume_table')
AXIS_COUNTS = (5, 3, 4)
MAX_STEPS = 32
MAX_PACKETS = 512
MAX_PACKET_BYTES = 250_000


def _read(folder: Path, name: str) -> dict:
    return json.loads((folder / name).read_text(encoding='utf-8'))


def validate_packet(meta: dict, raw: bytes, runtime: int, thread: int,
                    sequence: int) -> dict:
    if (meta.get('kind') != 'packet' or meta.get('runtime') != hex(runtime) or
            meta.get('thread') != thread or meta.get('sequence') != sequence or
            meta.get('total_bytes') != len(raw) or len(raw) > MAX_PACKET_BYTES or
            meta.get('sha256') != sha(raw)):
        raise ValueError('Packet identity/hash/budget')
    ranges = meta.get('ranges')
    if not isinstance(ranges, list) or len(ranges) != len(LABELS):
        raise ValueError('Packet range count')
    prefix_size = ranges[9]['offset']
    base_meta = {**meta, 'total_bytes': prefix_size,
                 'sha256': sha(raw[:prefix_size]), 'ranges': ranges[:9]}
    base = validate_base_packet(base_meta, raw[:prefix_size], runtime, thread,
                                sequence)
    header = raw[:0x1408]
    offset = prefix_size
    all_axes = []
    for row, name, descriptor, count in zip(ranges[9:12], LABELS[9:12],
                                            (0x1130, 0x1158, 0x1180), AXIS_COUNTS):
        begin, end, cap = struct.unpack_from('<3Q', header, descriptor)
        policy = struct.unpack_from('<4f', header, descriptor + 24)
        size = count * 16
        if (row['label'] != name or row['offset'] != offset or
                row['size'] != size or int(row['address'], 16) != begin or
                end - begin != size or cap < end or
                not all(map(math.isfinite, policy))):
            raise ValueError('Prepared volume axis allocation/policy')
        payload = raw[offset:offset + size]
        values = struct.unpack('<' + str(count * 2) + 'd', payload)
        if (not all(map(math.isfinite, values)) or
                any(values[2 * i] >= values[2 * (i + 1)] for i in range(count - 1))):
            raise ValueError('Prepared volume axis records')
        all_axes.append((begin, payload))
        offset += size
    table = ranges[12]
    table_ptr = struct.unpack_from('<Q', header, 0x11b0)[0]
    size = 60 * 208
    if (struct.unpack_from('<I', header, 0x11a8)[0] != 7 or
            table['label'] != 'volume_table' or table['offset'] != offset or
            table['size'] != size or int(table['address'], 16) != table_ptr or
            offset + size != len(raw)):
        raise ValueError('Prepared volume table allocation')
    values = struct.unpack('<3120f', raw[offset:])
    if not all(map(math.isfinite, values)):
        raise ValueError('Prepared volume table finiteness')
    step = meta.get('step')
    if type(step) is not int or not 0 <= step <= MAX_STEPS:
        raise ValueError('Runtime step index')
    return {**base, 'step': step, 'active_contacts': meta['active_contacts'],
            'volume_table_sha256': sha(raw[offset:]),
            'volume_axis_sha256': [sha(payload) for _, payload in all_axes],
            'thermal_enabled': bool(header[0x13d0]),
            'wear_enabled': bool(header[0x13d1])}


def validate_directory(folder: Path, before: dict, target_sha: str) -> dict:
    folder = Path(folder)
    start, end = _read(folder, 'start.json'), _read(folder, 'completion.json')
    runtime = int(before['controller'], 16) + 0x1f8
    thread = start.get('thread')
    if (start.get('kind') != 'start' or start.get('runtime') != hex(runtime) or
            type(thread) is not int or thread <= 0 or
            start.get('filename', '').lower() !=
            'ptool\\' + Path(before['target_tgm']).name.lower() or
            end.get('runtime') != hex(runtime) or end.get('thread') != thread):
        raise ValueError('Constructor/runtime identity')
    count = end.get('packets')
    if type(count) is not int or not 1 <= count <= MAX_PACKETS or len(
            list(folder.glob('[0-9][0-9][0-9].bin'))) != count:
        raise ValueError('Packet count')
    metas = [_read(folder, f'{i:03d}.json') for i in range(count)]
    records = [validate_packet(meta, (folder / f'{i:03d}.bin').read_bytes(),
                               runtime, thread, i) for i, meta in enumerate(metas)]
    expected_constructor = [('constructor_sector', edge) for _ in range(8)
                            for edge in ('enter', 'leave')]
    if ([(m['phase'], m['edge']) for m in metas[:16]] != expected_constructor or
            (metas[16]['phase'], metas[16]['edge']) != ('constructor', 'leave') or
            any(m['step'] != 0 for m in metas[:17])):
        raise ValueError('Constructor sector sequence')
    if any((row['volume_table_sha256'], tuple(row['volume_axis_sha256'])) !=
           (records[0]['volume_table_sha256'], tuple(records[0]['volume_axis_sha256']))
           for row in records[1:]):
        raise ValueError('Prepared volume data changed within capture')
    constructor_allocations = records[0]['allocations']
    runtime_allocations = records[17]['allocations']
    if (any(row['allocations'] != constructor_allocations
            for row in records[1:17]) or
            any(row['allocations'] != runtime_allocations
                for row in records[18:])):
        raise ValueError('Thermal allocation changed within constructor or runtime epoch')
    allocation_transition = [
        {'label': label, 'constructor': hex(old), 'runtime': hex(new),
         'changed': old != new}
        for label, old, new in zip(('pool', 'left', 'right', 'grid', 'materials'),
                                   constructor_allocations, runtime_allocations)]
    cursor = 17
    first_active = None
    first_active_sector = None
    step_counts = []

    def pair(phase: str, step: int) -> bool:
        nonlocal cursor
        if (cursor + 1 < count and
                [(metas[cursor + j]['phase'], metas[cursor + j]['edge'],
                  metas[cursor + j]['step']) for j in (0, 1)] ==
                [(phase, 'enter', step), (phase, 'leave', step)]):
            cursor += 2
            return True
        return False

    for step in range(1, end['runtime_steps'] + 1):
        if (cursor >= count or
                (metas[cursor]['phase'], metas[cursor]['edge'], metas[cursor]['step']) !=
                ('runtime', 'enter', step)):
            raise ValueError('Runtime step entry sequence')
        dt_raw = metas[cursor].get('xmm1')
        if (not isinstance(dt_raw, str) or len(dt_raw) != 16 or
                not 0 < struct.unpack('<d', bytes.fromhex(dt_raw))[0] <= 0.1):
            raise ValueError('Runtime step dt')
        cursor += 1
        pair('runtime_collision', step)
        sectors = 0
        while cursor + 1 < count and (metas[cursor]['phase'], metas[cursor]['edge']) == (
                'runtime_sector', 'enter'):
            active = records[cursor]['active_contacts']
            if active > 0 and first_active_sector is None:
                first_active_sector = step
                if not records[cursor]['thermal_enabled']:
                    raise ValueError('First active sector has thermal disabled')
            if not pair('runtime_sector', step):
                raise ValueError('Runtime sector pair')
            sectors += 1
            if sectors > 32:
                raise ValueError('Runtime sector per-step budget')
        if not pair('runtime_contacts', step):
            raise ValueError('Runtime contact pair')
        active_after_contacts = records[cursor - 1]['active_contacts']
        if active_after_contacts > 0 and first_active is None:
            first_active = step
        if not pair('runtime_gas', step):
            raise ValueError('Runtime gas pair')
        if (cursor >= count or
                (metas[cursor]['phase'], metas[cursor]['edge'], metas[cursor]['step']) !=
                ('runtime', 'leave', step)):
            raise ValueError('Runtime step return sequence')
        cursor += 1
        step_counts.append(sectors)
    if (cursor != count or first_active is None or first_active_sector is None or
            first_active_sector <= first_active or
            first_active != end['first_active_step'] or
            first_active_sector != end['target_step'] or
            end['runtime_steps'] != end['target_step'] or
            step_counts[-1] != end['target_step_sectors'] or
            sum(step_counts) != end['runtime_sectors'] or
            end['constructor_sectors'] != 8):
        raise ValueError('First active-contact/sector completion')
    return {'status': 'captured', 'source_sha256': before['source_sha256'],
            'loaded_tgm_sha256': before['tgm_sha256'],
            'target_tgm_sha256': target_sha, 'runtime': hex(runtime),
            'thread': thread, 'records': [{k: v for k, v in row.items()
                                         if k != 'allocations'} for row in records],
            'runtime_steps': end['runtime_steps'],
            'first_active_step': first_active,
            'first_active_sector_step': first_active_sector,
            'sector_calls_per_step': step_counts,
            'allocation_transition': allocation_transition,
            'volume_table_sha256': records[0]['volume_table_sha256'],
            'volume_axis_sha256': records[0]['volume_axis_sha256'],
            'scope': 'one constructor through first active runtime sector and following gas; no source parity implied'}


def run(pid: int, loaded_tgm: Path, target_tgm: Path, out: Path,
        *, timeout: int = 180) -> Path:
    if not 30 <= timeout <= 600:
        raise ValueError('Timeout must be 30..600 seconds')
    out, loaded_tgm, target_tgm = map(Path, (out, loaded_tgm, target_tgm))
    if out.exists():
        raise ValueError('Fresh output directory required')
    target_sha = sha(target_tgm.read_bytes())
    if target_sha != R1_SHA or target_tgm.parent.name.lower() != 'ptool':
        raise ValueError('Pinned R1 file in pTool required')
    before = capture(pid, loaded_tgm)
    if (before['source_sha256'] != EXPECTED_SOURCE or not FRIDA.is_file() or
            before['nodes'] not in (49, 69) or
            before['tgm_sha256'] == target_sha or
            before['realtime_controller']['pending_single_step'] or
            any(before['ui_flags'].values()) or
            not before['automatic_scheduler']['adaptive_history_stable']):
        raise ValueError('Pinned ModMode/Frida or idle preflight gate failed')
    if sha(loaded_tgm.read_bytes()) != before['tgm_sha256']:
        raise ValueError('Loaded TGM changed during preflight')
    before['target_tgm'] = str(target_tgm.resolve())
    before['target_tgm_sha256'] = target_sha
    runtime = hex(int(before['controller'], 16) + 0x1f8)
    config = {'base': before['loaded_image_base'], 'runtime': runtime,
              'target_filename': 'pTool\\' + target_tgm.name}
    template = Path(__file__).with_suffix('.js').read_text(encoding='utf-8')
    if template.count('const cfg=CONFIG') != 1:
        raise ValueError('Hook template changed')
    script = template.replace('const cfg=CONFIG',
                              'const cfg=' + json.dumps(config), 1)
    out.mkdir(parents=True)
    save(out / 'before.json', before)
    request = {'pid': pid, 'script': script, 'out': str(out.resolve()),
               'timeout': timeout, 'frida': str(FRIDA), 'runtime': runtime,
               'target_filename': config['target_filename']}
    subprocess.run(['node', str(Path(__file__).with_name(
        'capture_r1_contact_thermal_trajectory_bridge.mjs'))],
        input=json.dumps(request), text=True, check=True)
    result = validate_directory(out, before, target_sha)
    if sha(target_tgm.read_bytes()) != target_sha:
        raise ValueError('Target TGM changed during capture')
    result['script_sha256'] = sha(script.encode('utf-8'))
    save(out / 'manifest.json', result)
    return out


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pid', type=int)
    parser.add_argument('loaded_tgm', type=Path)
    parser.add_argument('target_tgm', type=Path)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--timeout', type=int, default=180)
    args = parser.parse_args()
    print(run(args.pid, args.loaded_tgm, args.target_tgm,
              args.out, timeout=args.timeout))
