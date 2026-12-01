"""Capture one R1 reload constructor and its first linked runtime thermal step.

Arm while a supported 49/69-node TGM is loaded and tTool is idle. After
``ARMED``, load the pinned R1 TGM through tTool, then trigger one runtime step.
Importing this module never attaches to a process.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]

from capture_initial_segment_bvh import R1_SHA
from capture_rf2_qsa_snapshot import EXPECTED_SOURCE, capture

FRIDA = Path('C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js')
LABELS = ('runtime', 'pool', 'left', 'right', 'grid', 'materials', 'active',
          'cp_axis', 'cp_values')
FIXED_SIZES = (0x1408, 504 * 0x108, 72 * 0x60, 72 * 0x60, 648 * 8,
               9 * 0x1cf8)
MAX_PACKET = 230_000


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def save(path: Path, value: dict) -> None:
    if path.exists():
        raise ValueError(f'Fresh path required: {path}')
    temp = path.with_name(path.name + '.tmp')
    with temp.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, indent=2, allow_nan=False)
        stream.write('\n')
    temp.rename(path)


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding='utf-8'))


def pointer(raw: bytes, offset: int) -> int:
    return struct.unpack_from('<Q', raw, offset)[0]


def validate_sequence(phases: list[tuple[str, str]], completion: dict) -> None:
    expected = [('constructor_sector', edge) for _ in range(8)
                for edge in ('enter', 'leave')]
    expected += [('constructor', 'leave'), ('runtime', 'enter')]
    position = len(expected)
    if phases[:position] != expected:
        raise ValueError('Missing or unordered constructor/first runtime phase')
    if phases[position:position + 2] == [('runtime_collision', 'enter'),
                                         ('runtime_collision', 'leave')]:
        position += 2
        collision = 1
    else:
        collision = 0
    sector_count = 0
    while phases[position:position + 2] == [('runtime_sector', 'enter'),
                                            ('runtime_sector', 'leave')]:
        position += 2
        sector_count += 1
        if sector_count > 32:
            raise ValueError('Runtime sector call budget')
    if phases[position:] != [('runtime_contacts', 'enter'),
                             ('runtime_contacts', 'leave'),
                             ('runtime_gas', 'enter'),
                             ('runtime_gas', 'leave'),
                             ('runtime', 'leave')]:
        raise ValueError('Missing or unordered contact/gas/runtime tail')
    if (completion['constructor_sectors'] != 8 or
            completion['runtime_sectors'] != sector_count or
            completion['collision_calls'] != collision or
            completion['contact_calls'] != 1 or completion['gas_calls'] != 1):
        raise ValueError('Completion counters differ from phase stream')


def validate_packet(meta: dict, raw: bytes, runtime: int, thread: int,
                    sequence: int) -> dict:
    if (meta.get('kind') != 'packet' or meta.get('runtime') != hex(runtime) or
            meta.get('thread') != thread or meta.get('sequence') != sequence or
            meta.get('total_bytes') != len(raw) or not 0 < len(raw) <= MAX_PACKET or
            meta.get('sha256') != sha(raw)):
        raise ValueError('Packet identity/hash/budget')
    ranges = meta.get('ranges')
    if not isinstance(ranges, list) or len(ranges) != len(LABELS):
        raise ValueError('Packet range count')
    offset = 0
    for i, (row, label) in enumerate(zip(ranges, LABELS)):
        size = row.get('size')
        if (row.get('label') != label or row.get('offset') != offset or
                type(size) is not int or size < 0 or
                (i < len(FIXED_SIZES) and size != FIXED_SIZES[i])):
            raise ValueError(f'Packet range {label}')
        offset += size
    if offset != len(raw):
        raise ValueError('Packet range total')
    header = raw[:0x1408]
    if pointer(header, 0x700) & 0xffffffff != 504:
        raise ValueError('Pool count')
    addresses = (runtime, pointer(header, 0x708), pointer(header, 0xd80),
                 pointer(header, 0xd88), pointer(header, 0xd98),
                 pointer(header, 0x1248), pointer(header, 0xd70),
                 pointer(header, 0x1270), pointer(header, 0x1298))
    for row, address in zip(ranges, addresses):
        if int(row['address'], 16) != address:
            raise ValueError('Packet allocation address')
    pool, left, right, grid, materials = addresses[1:6]
    if any(p < 0x10000 or p % 8 for p in (pool, left, right, grid, materials)):
        raise ValueError('Thermal allocation pointer')
    grid_raw = raw[ranges[4]['offset']:ranges[4]['offset'] + ranges[4]['size']]
    for c in range(72):
        for m in range(9):
            expected = (left + c * 0x60 if m == 0 else
                        right + c * 0x60 if m == 8 else
                        pool + (c * 7 + m - 1) * 0x108)
            if pointer(grid_raw, (c * 9 + m) * 8) != expected:
                raise ValueError('Thermal grid membership')
    active_count = struct.unpack_from('<I', header, 0xd68)[0]
    if (active_count > 504 or meta.get('active_contacts') != active_count or
            ranges[6]['size'] != active_count * 8):
        raise ValueError('Active contact count/size')
    active_raw = raw[ranges[6]['offset']:ranges[6]['offset'] + ranges[6]['size']]
    for i in range(active_count):
        p = pointer(active_raw, i * 8)
        if p < pool or p >= pool + 504 * 0x108 or (p - pool) % 0x108:
            raise ValueError('Active contact pool membership')
    axis_begin, axis_end, axis_cap = struct.unpack_from('<3Q', header, 0x1270)
    value_begin, value_end, value_cap = struct.unpack_from('<3Q', header, 0x1298)
    if not (axis_begin < axis_end <= axis_cap and
            value_begin < value_end <= value_cap and
            (axis_end - axis_begin) % 16 == 0 and
            (value_end - value_begin) % 8 == 0 and
            1 <= (axis_end - axis_begin) // 16 <= 64 and
            (axis_end - axis_begin) // 16 == (value_end - value_begin) // 8 and
            ranges[7]['size'] == axis_end - axis_begin and
            ranges[8]['size'] == value_end - value_begin):
        raise ValueError('Gas Cp vector bounds')
    if meta['phase'] == 'runtime' and meta['edge'] == 'enter':
        xmm1 = meta.get('xmm1')
        if not isinstance(xmm1, str) or len(xmm1) != 16 or not math.isfinite(
                struct.unpack('<d', bytes.fromhex(xmm1))[0]):
            raise ValueError('Actual runtime dt lane')
    return {'sequence': sequence, 'phase': meta['phase'], 'edge': meta['edge'],
            'sha256': meta['sha256'], 'bytes': len(raw),
            'active_contacts': active_count,
            'allocations': tuple(addresses[1:6])}


def validate_directory(folder: Path, before: dict, target_sha: str) -> dict:
    folder = Path(folder)
    start = read_json(folder / 'start.json')
    end = read_json(folder / 'completion.json')
    runtime = int(before['controller'], 16) + 0x1f8
    thread = start.get('thread')
    if (start.get('kind') != 'start' or start.get('runtime') != hex(runtime) or
            type(thread) is not int or thread <= 0 or
            start.get('filename', '').lower() !=
            'ptool\\' + Path(before['target_tgm']).name.lower() or
            end.get('runtime') != hex(runtime) or end.get('thread') != thread):
        raise ValueError('Constructor/runtime identity')
    count = end.get('packets')
    if type(count) is not int or not 23 <= count <= 96:
        raise ValueError('Packet count')
    if len(list(folder.glob('[0-9][0-9][0-9].bin'))) != count:
        raise ValueError('Packet file count')
    records = []
    for i in range(count):
        stem = f'{i:03d}'
        records.append(validate_packet(read_json(folder / (stem + '.json')),
                                       (folder / (stem + '.bin')).read_bytes(),
                                       runtime, thread, i))
    validate_sequence([(row['phase'], row['edge']) for row in records], end)
    initial = records[0]['allocations']
    if any(row['allocations'] != initial for row in records[1:]):
        raise ValueError('Thermal allocation changed between packets')
    return {'status': 'captured', 'source_sha256': before['source_sha256'],
            'loaded_tgm_sha256': before['tgm_sha256'], 'target_tgm_sha256': target_sha,
            'runtime': hex(runtime), 'thread': thread, 'records': [
                {key: value for key, value in row.items() if key != 'allocations'}
                for row in records], 'runtime_sectors': end['runtime_sectors'],
            'collision_calls': end['collision_calls'],
            'scope': 'one constructor and first runtime step; no source parity implied'}


def run(pid: int, loaded_tgm: Path, target_tgm: Path, out: Path,
        *, timeout: int = 120) -> Path:
    if not 10 <= timeout <= 600:
        raise ValueError('Timeout must be 10..600 seconds')
    out, loaded_tgm, target_tgm = map(Path, (out, loaded_tgm, target_tgm))
    if out.exists():
        raise ValueError('Fresh output directory required')
    target_sha = sha(target_tgm.read_bytes())
    if target_sha != R1_SHA or target_tgm.parent.name.lower() != 'ptool':
        raise ValueError('Pinned R1 file in pTool required')
    before = capture(pid, loaded_tgm)
    if before['source_sha256'] != EXPECTED_SOURCE or not FRIDA.is_file():
        raise ValueError('Pinned ModMode/Frida gate failed')
    if sha(loaded_tgm.read_bytes()) != before['tgm_sha256']:
        raise ValueError('Loaded TGM changed during preflight')
    before['target_tgm'] = str(target_tgm.resolve())
    before['target_tgm_sha256'] = target_sha
    runtime = hex(int(before['controller'], 16) + 0x1f8)
    config = {'base': before['loaded_image_base'], 'runtime': runtime,
              'target_filename': 'pTool\\' + target_tgm.name}
    script = Path(__file__).with_suffix('.js').read_text(encoding='utf-8')
    script = script.replace('const cfg=CONFIG', 'const cfg=' + json.dumps(config), 1)
    out.mkdir(parents=True)
    save(out / 'before.json', before)
    request = {'pid': pid, 'script': script, 'out': str(out.resolve()),
               'timeout': timeout, 'frida': str(FRIDA),
               'runtime': runtime, 'target_filename': config['target_filename']}
    subprocess.run(['node', str(Path(__file__).with_name(
        'capture_r1_first_thermal_trajectory_bridge.mjs'))],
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
    parser.add_argument('--timeout', type=int, default=120)
    args = parser.parse_args()
    print(run(args.pid, args.loaded_tgm, args.target_tgm,
              args.out, timeout=args.timeout))
