"""One read-only R1 step through terrain and six updated-segment BVH rows.

No process is attached on import. The existing combined recorder and its
validator remain the prefix; this runner owns a distinct script and bridge.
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
from capture_rf2_qsa_snapshot import capture, EXPECTED_SOURCE
from capture_r1_precontact_frame import FRIDA, R1_SHA
from capture_r1_precontact_terrain import (
    ANALYSIS, signatures as prefix_signatures, validate_combined_directory,
    verify_combined_static,
)

ROW_SIGNATURES = (
    (0x9907c9, 'f20f10b8c8feffff488b4c246048894d'),
    (0x9908c4, '4c8bd8488d85201b00004c2bd849c1fb'),
    (0x990a66, '8d5ef4895dc0498bc4488945d0b90600'),
)
PHASES = tuple(name for i in range(6)
               for name in (f'broadphase_query_{i}', f'broadphase_buckets_{i}'))


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def save(path: Path, value: dict) -> None:
    if path.exists():
        raise ValueError('Fresh output required')
    tmp = path.with_name(path.name + '.tmp')
    with tmp.open('x', encoding='utf-8') as out:
        json.dump(value, out, indent=2, allow_nan=False)
        out.write('\n')
    tmp.rename(path)


def verify_static(image: Path = ANALYSIS) -> dict:
    prior = verify_combined_static(image)
    data = Path(image).read_bytes()
    pe = struct.unpack_from('<I', data, 0x3c)[0]
    count = struct.unpack_from('<H', data, pe + 6)[0]
    section_base = pe + 24 + struct.unpack_from('<H', data, pe + 20)[0]
    sections = [struct.unpack_from('<4I', data, section_base + 40 * i + 8)
                for i in range(count)]
    for rva, signature in ROW_SIGNATURES:
        size = len(signature) // 2
        offsets = [raw + rva - start for _, start, extent, raw in sections
                   if start <= rva and rva + size <= start + extent]
        if len(offsets) != 1 or data[offsets[0]:offsets[0] + size].hex() != signature:
            raise ValueError(f'Broadphase instruction signature differs at {rva:#x}')
    return {**prior, 'broadphase_code_signatures': len(ROW_SIGNATURES)}


def phase(folder: Path, name: str, *, runtime: str, thread: int, frame: str,
          terrain: str, caller: str, ceiling: int):
    meta = json.loads((folder / f'{name}-ranges.json').read_text(encoding='utf-8'))
    raw = (folder / f'{name}.bin').read_bytes()
    if (meta.get('kind') != 'snapshot' or meta.get('phase') != name or
            meta.get('runtime') != runtime or meta.get('thread') != thread or
            meta.get('frame') != frame or meta.get('terrain') != terrain or
            meta.get('caller_return') != caller or
            meta.get('total_bytes') != len(raw) or len(raw) > ceiling or
            meta.get('sha256') != sha(raw)):
        raise ValueError(f'{name} identity/hash/budget')
    offset = 0
    rows = meta.get('ranges')
    if not isinstance(rows, list):
        raise ValueError(f'{name} missing ranges')
    for row in rows:
        size, address = row.get('size'), int(row.get('address', '0'), 16)
        if (type(size) is not int or size < 1 or row.get('offset') != offset or
                not 0x10000 <= address < 0x800000000000 - size or
                offset + size > len(raw)):
            raise ValueError(f'{name} range coverage')
        offset += size
    if offset != len(raw):
        raise ValueError(f'{name} trailing bytes')
    return meta, raw


def exact_range(row: dict, label: str, address: int, size: int, offset: int) -> None:
    if (row.get('label') != label or int(row['address'], 16) != address or
            row.get('size') != size or row.get('offset') != offset):
        raise ValueError(f'Broadphase range differs: {label}')


def validate_broadphase(folder: Path, *, runtime: str, thread: int, frame: str,
                        terrain: str, caller: str) -> dict:
    folder = Path(folder)
    rt, fp = int(runtime, 16), int(frame, 16)
    tree, raw = phase(folder, 'segment_bvh', runtime=runtime, thread=thread,
                      frame=frame, terrain=terrain, caller=caller, ceiling=68000)
    root = int(tree['root'], 16)
    segments, mapping, inverse = (int(tree[key], 16)
                                  for key in ('segments', 'mapping', 'inverse'))
    nodes = tree.get('node_count')
    if (type(nodes) is not int or not 1 <= nodes <= 2048 or
            len(raw) != 40 + nodes * 32 + 1008 * 2 + 8 or
            len(tree['ranges']) != 5 or
            struct.unpack_from('<Q', raw, 0)[0] != root or
            struct.unpack_from('<I', raw, 8)[0] != nodes or
            struct.unpack_from('<Q', raw, 16)[0] != segments or
            struct.unpack_from('<Q', raw, 24)[0] != mapping or
            struct.unpack_from('<Q', raw, 32)[0] != inverse):
        raise ValueError('Updated segment BVH header/allocation')
    sizes = (40, nodes * 32, 1008, 1008, 8)
    addresses = (rt + 0xde8, root, mapping, inverse, rt + 0x728)
    labels = ('segment BVH header', 'updated segment BVH nodes',
              'source to slot map', 'slot to source map', 'inverse row spacing')
    offset = 0
    for row, label, address, size in zip(tree['ranges'], labels, addresses, sizes):
        exact_range(row, label, address, size, offset)
        offset += size
    map_words = struct.unpack_from('<504H', raw, 40 + nodes * 32)
    allowed = set(map_words)
    spacing = struct.unpack_from('<d', raw, len(raw) - 8)[0]
    if not math.isfinite(spacing) or spacing <= 0:
        raise ValueError('Invalid native inverse spacing')
    result = []
    for i in range(6):
        row_id = 7 * i
        query, qr = phase(folder, f'broadphase_query_{i}', runtime=runtime,
                          thread=thread, frame=frame, terrain=terrain, caller=caller,
                          ceiling=27000)
        n = query.get('index_count')
        ids = query.get('segment_ids')
        if (type(n) is not int or not 0 <= n <= 504 or query.get('row') != row_id or
                query.get('query_address') != hex(fp - 0x70) or
                not isinstance(ids, list) or len(ids) != len(set(ids)) or
                any(type(x) is not int or x not in allowed or x > 4095 for x in ids) or
                len(query['ranges']) != 2 + bool(n) + len(ids) or
                len(qr) != 32 + 4 * n + 48 * len(ids)):
            raise ValueError('Broadphase query layout/count')
        exact_range(query['ranges'][0], 'binary32 row query', fp - 0x70, 24, 0)
        exact_range(query['ranges'][1], 'row origin', fp + 0x420 + row_id * 24, 8, 24)
        bounds = struct.unpack_from('<6f', qr)
        if not all(map(math.isfinite, bounds)) or any(bounds[j] > bounds[j + 3]
                                                        for j in range(3)):
            raise ValueError('Broadphase query bounds')
        origin = struct.unpack_from('<d', qr, 24)[0]
        if not math.isfinite(origin):
            raise ValueError('Broadphase row origin')
        cursor = 32
        if n:
            exact_range(query['ranges'][2], 'ordered broadphase indices',
                        fp + 0x1b20, 4 * n, cursor)
        ordered = struct.unpack_from(f'<{n}I', qr, cursor)
        cursor += 4 * n
        if any(index not in allowed for index in ordered) or tuple(dict.fromkeys(ordered)) != tuple(ids):
            raise ValueError('Broadphase returned index outside mapping/order')
        for j, index in enumerate(ids):
            exact_range(query['ranges'][2 + bool(n) + j],
                        f'referenced segment {index}', segments + 48 * index,
                        48, cursor)
            if not all(map(math.isfinite, struct.unpack_from('<6d', qr, cursor))):
                raise ValueError('Nonfinite referenced segment')
            cursor += 48
        buckets, br = phase(folder, f'broadphase_buckets_{i}', runtime=runtime,
                            thread=thread, frame=frame, terrain=terrain, caller=caller,
                            ceiling=12200)
        if (buckets.get('row') != row_id or buckets.get('index_count') != n or
                len(br) < 96 or len(buckets['ranges']) < 2):
            raise ValueError('Broadphase bucket identity')
        exact_range(buckets['ranges'][0], 'six bucket starts', fp, 48, 0)
        exact_range(buckets['ranges'][1], 'six bucket ends', fp + 0x50, 48, 48)
        starts = struct.unpack_from('<6Q', br)
        ends = struct.unpack_from('<6Q', br, 48)
        cursor, extra = 96, 2
        for j, (start, end) in enumerate(zip(starts, ends)):
            if (start != fp + 0x1b20 + (j + 1) * n * 4 or
                    not start <= end <= start + n * 4 or (end - start) % 4):
                raise ValueError('Broadphase bucket slab')
            size = end - start
            if size:
                exact_range(buckets['ranges'][extra], f'ordered bucket {j}',
                            start, size, cursor)
                values = struct.unpack_from(f'<{size // 4}I', br, cursor)
                if any(value not in ordered for value in values):
                    raise ValueError('Bucket index absent from broadphase result')
                cursor += size
                extra += 1
        if cursor != len(br) or extra != len(buckets['ranges']):
            raise ValueError('Broadphase bucket trailing bytes/ranges')
        result.append(dict(row=row_id, query_sha256=query['sha256'],
                           buckets_sha256=buckets['sha256'], count=n,
                           bucket_count=sum((end - start) // 4 for start, end in zip(starts, ends))))
    return dict(status='captured', updated_bvh_sha256=tree['sha256'],
                node_count=nodes, inverse_spacing=spacing, rows=result,
                scope='Six native row queries/returns and buckets; no source parity yet')


def validate_directory(folder: Path, *, runtime: str, base: str) -> dict:
    prefix = validate_combined_directory(folder, runtime=runtime, base=base)
    pre, terrain = prefix['precontact'], prefix['terrain']
    rows = validate_broadphase(folder, runtime=runtime, thread=pre['thread'],
                               frame=terrain['frame'], terrain=terrain['terrain'],
                               caller=pre['caller_return'])
    complete = json.loads((Path(folder) / 'completion.json').read_text(encoding='utf-8'))
    if complete.get('broadphase_rows') != 6:
        raise ValueError('Incomplete six-row invocation')
    return dict(prefix=prefix, broadphase=rows)


def run(pid: int, tgm: Path, out: Path, *, timeout: int = 60) -> Path:
    if type(pid) is not int or pid <= 0 or not 1 <= timeout <= 120:
        raise ValueError('Positive PID and timeout 1..120 required')
    tgm, out = Path(tgm), Path(out)
    if out.exists() or sha(tgm.read_bytes()) != R1_SHA:
        raise ValueError('Fresh output and exact stock R1 TGM required')
    static = verify_static()
    before = capture(pid, tgm, runtime_contacts=True)
    ctrl = before['realtime_controller']
    if (before['source_sha256'] != EXPECTED_SOURCE or before['tgm_sha256'] != R1_SHA or
            before['nodes'] != 69 or before['runtime_contacts']['pool_count'] != 504 or
            any(before['ui_flags'].values()) or ctrl['test_mode'] > -2 or
            ctrl['pending_single_step'] or not math.isfinite(ctrl['sample_rate']) or
            ctrl['sample_rate'] <= 0 or not math.isfinite(ctrl['single_step_dt']) or
            ctrl['single_step_dt'] != 1. / ctrl['sample_rate']):
        raise ValueError('Executable/TGM/idle single-step gate')
    if not FRIDA.is_file():
        raise FileNotFoundError('Installed Frida Node binding required')
    config = dict(base=before['loaded_image_base'], runtime=before['runtime_contacts']['runtime'],
                  signatures=[dict(rva=rva, hex=code) for rva, code in
                              prefix_signatures() + ROW_SIGNATURES])
    source = Path(__file__).with_suffix('.js').read_text(encoding='utf-8')
    if source.count('const cfg=CONFIG') != 1:
        raise ValueError('Recorder insertion point')
    source = source.replace('const cfg=CONFIG', 'const cfg=' + json.dumps(config), 1)
    out.mkdir(parents=True)
    save(out / 'before.json', before)
    subprocess.run(['node', str(Path(__file__).with_name('capture_r1_broadphase_chain_bridge.mjs'))],
                   input=json.dumps(dict(pid=pid, script=source, out=str(out.resolve()),
                                         runtime=config['runtime'], timeout=timeout)),
                   text=True, check=True)
    observation = validate_directory(out, runtime=config['runtime'], base=config['base'])
    if sha(tgm.read_bytes()) != R1_SHA or sha(Path(before['source']).read_bytes()) != EXPECTED_SOURCE:
        raise ValueError('Source/TGM changed during capture')
    save(out / 'observation.json', observation)
    save(out / 'manifest.json', dict(pid=pid, source_sha256=EXPECTED_SOURCE,
         tgm_sha256=R1_SHA, static_gate=static, configuration=config,
         script_sha256=sha(source.encode()), observation=observation,
         limitations=['Read-only Frida hooks change timing',
                      'Same-call capture; candidate/admission and force replay still open',
                      'No native result or source parity before selected UI step']))
    return out


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pid', type=int)
    parser.add_argument('tgm', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--timeout', type=int, default=60)
    args = parser.parse_args()
    print(run(args.pid, args.tgm, args.out, timeout=args.timeout))
