"""Observe one R1 98f150→ab3790 ring-frame prediction, without target writes.

The opt-in capture records the full copied rigid body, native duration and
returned body in one nested call. Importing this module never attaches.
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
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]

from capture_rf2_qsa_snapshot import capture, EXPECTED_SOURCE
from capture_initial_segment_bvh import R1_SHA, ANALYSIS_SHA

ANALYSIS = ROOT / 'tyres/output/reconstruction/modmode-runtime/modmode.analysis.pe'
FRIDA = Path('C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js')
SIGNATURES = (
    (0x98f150, '40555356574154415541564157488dac'),
    (0x98f4a1, 'e8ea421200f2440f109d50530000'),
    (0xab3790, '488bc448895818574881ec10010000'),
    (0xab37fe, 'f20f595130f20f595938'),
    (0x9acbd6, 'e87525fefff20f10bfc0120000'),
)
PHASES = ('pre', 'dt', 'post')
BODY_START = 0x10
BODY_SIZE = 0x148
SIZES = {'pre': BODY_SIZE * 2, 'dt': 8, 'post': BODY_SIZE}


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def verify_static(image: Path = ANALYSIS) -> dict:
    data = Path(image).read_bytes()
    if _sha(data) != ANALYSIS_SHA:
        raise ValueError('Exact retained ModMode analysis PE required')
    pe = struct.unpack_from('<I', data, 0x3c)[0]
    if data[pe:pe+4] != b'PE\0\0':
        raise ValueError('Invalid analysis PE header')
    count = struct.unpack_from('<H', data, pe+6)[0]
    section_start = pe+24+struct.unpack_from('<H', data, pe+20)[0]
    sections = [struct.unpack_from('<4I', data, section_start+40*i+8)
                for i in range(count)]
    for rva, signature in SIGNATURES:
        size = len(signature)//2
        found = [(start, raw_pointer) for _, start, raw_size, raw_pointer in sections
                 if start <= rva and rva+size <= start+raw_size]
        if len(found) != 1:
            raise ValueError(f'Code RVA {rva:#x} outside unique raw section')
        start, raw_pointer = found[0]
        if data[raw_pointer+rva-start:raw_pointer+rva-start+size].hex() != signature:
            raise ValueError(f'Code signature mismatch at {rva:#x}')
    return dict(analysis_sha256=ANALYSIS_SHA, code_signatures=len(SIGNATURES),
                callsites=('9acbd6→98f150', '98f4a1→ab3790'),
                packet_budgets=SIZES)


def _json(path: Path):
    return json.loads(path.read_text(encoding='utf-8'))


def validate_directory(folder: Path, *, runtime: str, base: str,
                       require_positive_dt: bool = False, max_frame_calls: int = 1) -> dict:
    folder = Path(folder)
    identity = None
    ranges = {}
    hashes = {}
    for phase in PHASES:
        meta = _json(folder / f'{phase}-ranges.json')
        raw = (folder / f'{phase}.bin').read_bytes()
        if (meta.get('kind') != 'snapshot' or meta.get('phase') != phase or
                meta.get('runtime') != runtime or meta.get('total_bytes') != SIZES[phase] or
                len(raw) != SIZES[phase] or meta.get('sha256') != _sha(raw)):
            raise ValueError('Frame phase/hash/byte budget mismatch')
        key = (meta.get('thread'), meta.get('copy'), meta.get('caller_return'))
        if (type(key[0]) is not int or key[0] <= 0 or
                not isinstance(key[1], str) or not isinstance(key[2], str)):
            raise ValueError('Frame thread/copy/caller identity')
        if identity is None:
            identity = key
        elif identity != key:
            raise ValueError('Frame invocation changed')
        if int(key[2], 16) != int(base, 16)+0x9acbdb:
            raise ValueError('Frame caller address changed')
        copied = int(key[1], 16)
        if copied < 0x10000 or copied & 7 or copied + 0x158 >= 0x800000000000:
            raise ValueError('Copied frame body address')
        expected = {'pre': (('runtime_body', BODY_SIZE), ('copied_body', BODY_SIZE)),
                    'dt': (('drift_duration', 8),),
                    'post': (('predicted_body', BODY_SIZE),)}[phase]
        actual = tuple((r.get('label'), r.get('size')) for r in meta.get('ranges', ()))
        if actual != expected:
            raise ValueError('Frame range labels/sizes')
        offset = 0
        for row in meta['ranges']:
            if row.get('offset') != offset:
                raise ValueError('Frame range offsets')
            offset += row['size']
        if offset != len(raw):
            raise ValueError('Frame trailing bytes')
        expected_addresses = {'pre': (int(runtime, 16)+0xe20, copied+0x10),
                              'post': (copied+0x10,)}.get(phase)
        if expected_addresses is not None and tuple(int(r['address'], 16) for r in meta['ranges']) != expected_addresses:
            raise ValueError('Frame body range address')
        if phase == 'dt':
            stack_address = int(meta['ranges'][0]['address'], 16)
            if stack_address < 0x10000 or stack_address & 7 or stack_address+8 >= 0x800000000000:
                raise ValueError('Drift duration spill address')
        ranges[phase] = meta['ranges']
        hashes[phase] = meta['sha256']
    dt = struct.unpack('<d', (folder/'dt.bin').read_bytes())[0]
    if not math.isfinite(dt) or not 0 <= dt <= 0.1 or (require_positive_dt and dt == 0):
        raise ValueError('Native frame duration outside bounded domain')
    completion = _json(folder/'completion.json')
    if (completion.get('kind') != 'complete' or completion.get('runtime') != runtime or
            (completion.get('thread'), completion.get('copy'), completion.get('caller_return')) != identity):
        raise ValueError('Incomplete frame capture')
    calls = completion.get('frame_calls', 1)
    skipped = completion.get('skipped_zero', 0)
    if (type(calls) is not int or type(skipped) is not int or
            not 1 <= calls <= max_frame_calls or skipped < 0 or
            skipped != calls - 1 or (not require_positive_dt and skipped)):
        raise ValueError('Frame scan count/bound')
    return dict(runtime=runtime, thread=identity[0], copy=identity[1],
                caller_return=identity[2], duration=dt, frame_calls=calls,
                skipped_zero=skipped, raw_sha256=hashes,
                ranges=ranges, scope='One 98f150→ab3790 predicted frame; no terrain/contacts')


def _save(path: Path, obj) -> None:
    if path.exists():
        raise ValueError('Fresh output file required')
    temporary = path.with_name(path.name+'.tmp')
    with temporary.open('x', encoding='utf-8') as handle:
        json.dump(obj, handle, indent=2, allow_nan=False)
        handle.write('\n')
    temporary.rename(path)


def run(pid: int, tgm: Path, out: Path, *, timeout: int = 45,
        require_positive_dt: bool = False, max_frame_calls: int = 1) -> Path:
    if (type(pid) is not int or pid <= 0 or not 1 <= timeout <= 120 or
            type(max_frame_calls) is not int or not 1 <= max_frame_calls <= 256 or
            not require_positive_dt and max_frame_calls != 1):
        raise ValueError('Positive PID and timeout 1..120 seconds required')
    tgm, out = Path(tgm), Path(out)
    if out.exists() or _sha(tgm.read_bytes()) != R1_SHA:
        raise ValueError('Fresh output and exact stock R1 TGM required')
    static = verify_static()
    before = capture(pid, tgm, runtime_contacts=True)
    controller = before['realtime_controller']
    if (before['source_sha256'] != EXPECTED_SOURCE or before['tgm_sha256'] != R1_SHA or
            before['nodes'] != 69 or before['runtime_contacts']['pool_count'] != 504 or
            any(before['ui_flags'].values()) or controller['test_mode'] > -2 or
            controller['pending_single_step'] or
            not math.isfinite(controller['sample_rate']) or controller['sample_rate'] <= 0 or
            not math.isfinite(controller['single_step_dt']) or
            controller['single_step_dt'] != 1./controller['sample_rate']):
        raise ValueError('Executable/TGM/idle single-step gate')
    if not FRIDA.is_file():
        raise FileNotFoundError('Installed Frida Node binding required')
    config = dict(base=before['loaded_image_base'], runtime=before['runtime_contacts']['runtime'],
                  requirePositiveDt=require_positive_dt, maxFrameCalls=max_frame_calls,
                  signatures=[dict(rva=r, hex=s) for r, s in SIGNATURES])
    source = Path(__file__).with_suffix('.js').read_text(encoding='utf-8')
    if source.count('const cfg=CONFIG') != 1:
        raise ValueError('Frame recorder configuration insertion point')
    source = source.replace('const cfg=CONFIG', 'const cfg='+json.dumps(config), 1)
    out.mkdir(parents=True)
    _save(out/'before.json', before)
    request = dict(pid=pid, script=source, out=str(out.resolve()),
                   runtime=config['runtime'], timeout=timeout)
    subprocess.run(['node', str(Path(__file__).with_name('capture_r1_segment_frame_bridge.mjs'))],
                   input=json.dumps(request), text=True, check=True)
    result = validate_directory(out, runtime=config['runtime'], base=config['base'],
                                require_positive_dt=require_positive_dt,
                                max_frame_calls=max_frame_calls)
    if _sha(tgm.read_bytes()) != R1_SHA or _sha(Path(before['source']).read_bytes()) != EXPECTED_SOURCE:
        raise ValueError('Source identity changed during frame capture')
    _save(out/'observation.json', result)
    _save(out/'manifest.json', dict(pid=pid, source_sha256=EXPECTED_SOURCE,
          tgm_sha256=R1_SHA, static_gate=static, configuration=config,
          script_sha256=_sha(source.encode()), raw_sha256=result['raw_sha256'],
          limitations=['Read-only hook changes timing',
                       'One selected frame prediction; caller 9ac770 state preparation remains separate',
                       'Terrain/collision and multi-step force trajectories are not captured']))
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('verify-static')
    capture_command = commands.add_parser('capture')
    capture_command.add_argument('pid', type=int)
    capture_command.add_argument('tgm', type=Path)
    capture_command.add_argument('--out', type=Path, required=True)
    capture_command.add_argument('--timeout', type=int, default=45)
    capture_command.add_argument('--require-positive-dt', action='store_true')
    capture_command.add_argument('--max-frame-calls', type=int, default=1)
    args = parser.parse_args()
    if args.command == 'verify-static':
        print(json.dumps(verify_static(), indent=2))
    else:
        print(run(args.pid, args.tgm, args.out, timeout=args.timeout,
                  require_positive_dt=args.require_positive_dt,
                  max_frame_calls=args.max_frame_calls))


if __name__ == '__main__':
    main()
