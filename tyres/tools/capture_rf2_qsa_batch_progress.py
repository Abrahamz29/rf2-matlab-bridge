"""Bounded QSA Fy convergence-barrier capture from one ModMode process.

Opt-in native instrumentation; importing this module never attaches. The
result is a progress diagnostic, not a completed matrix or tyre-force proof.
"""
from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes as w
import hashlib
import json
import math
from pathlib import Path
import struct
import subprocess

from sample_rf2_qsa_progress import decode_force_norms, STATE_BYTES, module_for_pid

EXE_SHA = '0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460'
TGM_SHA = 'df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1'
GLOBALS = (('previous_mean', 0x4d1bfb0, '<d'), ('previous_previous_mean', 0x4d1bfb8, '<d'),
           ('reference_mean', 0x4d1bfc0, '<d'), ('counter', 0x4d1bfc8, '<I'),
           ('stagnant_samples', 0x4d1bfd0, '<I'))
LABELS = ('qsa_header', 'total_mass', 'states', *(x[0] for x in GLOBALS))
MAX_PACKET = 5_300_000
ORIGINAL_PROLOGUE = '488bc44c8940188950104889480855'
CONVERGENCE_PROLOGUE = '40534883ec30440fb6190f29742420'
CONVERGENCE_CALLSITE = 'e8943b0000660f2f0564a966'


def known_frida_jump(signature: str, loaded_base: int) -> bool:
    """Recognize only the observed E9 rel32 + 66 90 patch over seven bytes."""
    try:
        raw = bytes.fromhex(signature)
    except ValueError:
        return False
    original = bytes.fromhex(ORIGINAL_PROLOGUE)
    if len(raw) != len(original) or raw[0] != 0xe9 or raw[5:7] != b'\x66\x90' or raw[7:] != original[7:]:
        return False
    target = loaded_base + 0x99f260 + 5 + struct.unpack_from('<i', raw, 1)[0]
    return loaded_base - 0x200000 <= target < loaded_base


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def save_json(path: Path, value: object) -> None:
    if path.exists():
        raise FileExistsError(path)
    temporary = path.with_name(path.name + '.tmp')
    with temporary.open('x', encoding='utf-8') as out:
        json.dump(value, out, indent=2, allow_nan=False)
        out.write('\n')
    temporary.rename(path)


def decode_packet(meta: dict, raw: bytes, identity: dict, previous: dict | None = None) -> dict:
    if meta.get('kind') != 'batch' or len(raw) > MAX_PACKET or len(raw) != meta.get('total_bytes') or digest(raw) != meta.get('sha256'):
        raise ValueError('Fy batch packet kind/hash/budget')
    ordinal = meta.get('ordinal')
    if (type(ordinal) is not int or not 0 <= ordinal < 8 or meta.get('test_id') != 3
            or meta.get('barrier') != '9a46b0@return_9a0b1c'
            or type(meta.get('criterion_complete')) is not bool):
        raise ValueError('Fy batch test/order/barrier')
    qsa = int(identity['qsa'], 16)
    controller = int(identity['controller'], 16)
    base = int(identity['loaded_image_base'], 16)
    if meta.get('qsa') != hex(qsa) or meta.get('controller') != hex(controller) or type(meta.get('thread')) is not int:
        raise ValueError('Process/QSA/thread identity')
    ranges = meta.get('ranges', [])
    if [r.get('label') for r in ranges] != list(LABELS):
        raise ValueError('Packet range labels')
    spans = {}
    offset = 0
    for r in ranges:
        size = r.get('size')
        address = int(r['address'], 16)
        if type(size) is not int or size <= 0 or r.get('offset') != offset or address < 0x10000 or offset + size > len(raw):
            raise ValueError('Packet range bounds')
        spans[r['label']] = (address, raw[offset:offset + size])
        offset += size
    if offset != len(raw):
        raise ValueError('Trailing packet bytes')
    header_address, header = spans['qsa_header']
    mass_address, mass_raw = spans['total_mass']
    state_address, state_raw = spans['states']
    if header_address != qsa or len(header) != 0x2a0 or mass_address != qsa + 0xa88 or len(mass_raw) != 8:
        raise ValueError('QSA header/mass ranges')
    step = struct.unpack_from('<I', header, 4)[0]
    test = struct.unpack_from('<I', header, 0x258)[0]
    state_begin, state_end = struct.unpack_from('<QQ', header, 0x150)
    profile_begin, profile_end = struct.unpack_from('<QQ', header, 0x100)
    if (test != 3 or step != meta.get('step_counter') or header[0] != 0 or header[0x40] != 1
            or struct.unpack_from('<II', header, 0x118) != (2, 210)
            or state_address != state_begin or state_end - state_begin != STATE_BYTES
            or len(state_raw) != STATE_BYTES or profile_end - profile_begin != 69 * 0x2d0
            or meta.get('state_begin') != hex(state_begin) or meta.get('profile_begin') != hex(profile_begin)):
        raise ValueError('Fy state/header dimensions')
    if previous is not None:
        if ordinal != previous['ordinal'] + 1 or step != previous['step_counter'] + 100 or meta['thread'] != previous['thread']:
            raise ValueError('Nonconsecutive Fy batch')
        if previous['criterion_complete']:
            raise ValueError('Batch after completed criterion')
    total_mass = struct.unpack('<d', mass_raw)[0]
    if not math.isfinite(total_mass) or total_mass <= 0 or struct.unpack_from('<d', header, 0xd0)[0] != 40 * total_mass:
        raise ValueError('Fy load/mass')
    globals_ = {}
    for name, rva, fmt in GLOBALS:
        address, data = spans[name]
        if address != base + rva or len(data) != struct.calcsize(fmt):
            raise ValueError('Adaptive global range')
        value = struct.unpack(fmt, data)[0]
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError('Nonfinite adaptive global')
        globals_[name] = value
    forces = decode_force_norms(state_raw)
    threshold = (total_mass + 8.0) * 0.001
    percent = 100.0 if forces['max_plus_mean_n'] <= threshold else math.sqrt(threshold / forces['max_plus_mean_n']) * 100.0
    if meta['criterion_complete'] != (forces['max_plus_mean_n'] <= threshold):
        raise ValueError('Convergence criterion differs from captured force vector')
    user_dt_multiplier, ramp = struct.unpack_from('<2d', header, 0x10)
    damping = struct.unpack_from('<d', header, 0x28)[0]
    if not all(math.isfinite(x) for x in (user_dt_multiplier, ramp, damping)):
        raise ValueError('Nonfinite Fy integration control')
    return {'ordinal': ordinal, 'test_id': 3, 'step_counter': step,
            'criterion_complete': meta['criterion_complete'],
            'thread': meta['thread'],
            'user_dt_multiplier': user_dt_multiplier, 'ramp': ramp,
            'damping': damping,
            'total_mass_kg': total_mass,
            **forces, 'threshold_n': threshold, 'computed_percent_done': percent,
            'adaptive_history': globals_, 'raw_sha256': digest(raw)}


def live_gate(pid: int, identity: dict, matrix_identity_path: Path | None,
              expected_hook_prologue: str | None) -> str:
    """Read current code/vtable only; require exact separate hook and callsite bytes."""
    if matrix_identity_path is None or expected_hook_prologue is None:
        raise ValueError('Separate hook requires matrix identity and exact live prologue')
    if expected_hook_prologue is not None:
        if len(expected_hook_prologue) != 30 or any(c not in '0123456789abcdef' for c in expected_hook_prologue):
            raise ValueError('Expected hook prologue must be exactly fifteen lowercase hex bytes')
        if expected_hook_prologue == ORIGINAL_PROLOGUE:
            raise ValueError('Coexistence prologue must differ from original')
        if not known_frida_jump(expected_hook_prologue, int(identity['loaded_image_base'], 16)):
            raise ValueError('Expected hook is not the observed Frida jump form')
        matrix = json.loads(matrix_identity_path.read_text(encoding='utf-8'))
        for key in ('pid', 'source', 'source_sha256', 'loaded_image_base', 'controller',
                    'qsa', 'tgm', 'tgm_sha256', 'nodes', 'layers', 'sections'):
            if matrix.get(key) != identity.get(key):
                raise ValueError('Matrix recorder identity differs')
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    source, base, image_size = module_for_pid(k, pid)
    if (source.resolve() != Path(identity['source']).resolve()
            or base != int(identity['loaded_image_base'], 16)
            or image_size <= 0x9a46b0 + 15
            or hashlib.sha256(source.read_bytes()).hexdigest() != EXE_SHA):
        raise ValueError('Live ModMode source/base differs')
    k.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
    k.OpenProcess.restype = w.HANDLE
    k.ReadProcessMemory.argtypes = [w.HANDLE, ctypes.c_void_p, ctypes.c_void_p,
                                    ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
    h = k.OpenProcess(0x410, False, pid)
    if not h:
        raise ctypes.WinError(ctypes.get_last_error())
    def read(address: int, size: int) -> bytes:
        buf = ctypes.create_string_buffer(size)
        got = ctypes.c_size_t()
        if not k.ReadProcessMemory(h, address, buf, size, ctypes.byref(got)) or got.value != size:
            raise ctypes.WinError(ctypes.get_last_error())
        return buf.raw
    try:
        qsa, controller = int(identity['qsa'], 16), int(identity['controller'], 16)
        if qsa != controller + 0x16a8 or struct.unpack('<Q', read(controller, 8))[0] != base + 0xf9ba58:
            raise ValueError('Live controller/QSA identity differs')
        if struct.unpack('<I', read(qsa + 0x258, 4))[0] != 3 or read(controller + 0x23a4, 1)[0] != 1:
            raise ValueError('Live automated Fy test not active')
        signature = read(base + 0x99f260, 15).hex()
        convergence_signature = read(base + 0x9a46b0, 15).hex()
        callsite_signature = read(base + 0x9a0b17, 12).hex()
    finally:
        k.CloseHandle(h)
    if signature != expected_hook_prologue:
        raise ValueError('Matrix recorder hook changed')
    if convergence_signature != CONVERGENCE_PROLOGUE or callsite_signature != CONVERGENCE_CALLSITE:
        raise ValueError('Convergence function/callsite changed')
    return signature


def prepare(pid: int, identity_path: Path, out: Path, timeout: int,
            matrix_identity_path: Path | None = None,
            expected_hook_prologue: str | None = None) -> Path:
    if out.exists() or not 1 <= timeout <= 900:
        raise ValueError('Fresh output directory and timeout 1..900 required')
    identity = json.loads(identity_path.read_text(encoding='utf-8'))
    if identity.get('pid') != pid or identity.get('source_sha256') != EXE_SHA or identity.get('tgm_sha256') != TGM_SHA:
        raise ValueError('Exact earlier R1 process identity required')
    if (hashlib.sha256(Path(identity['source']).read_bytes()).hexdigest() != EXE_SHA
            or hashlib.sha256(Path(identity['tgm']).read_bytes()).hexdigest() != TGM_SHA
            or (identity['nodes'], identity['layers'], identity['sections']) != (69, 2, 210)
            or len(identity['profile']) != 69):
        raise ValueError('EXE/TGM/dimensions changed')
    active_signature = live_gate(pid, identity, matrix_identity_path, expected_hook_prologue)
    cfg = {'base': identity['loaded_image_base'], 'qsa': identity['qsa'],
           'controller': identity['controller'], 'outer_profile': [p['outer'] for p in identity['profile']],
           'existing_hook_prologue': active_signature}
    source = Path(__file__).with_suffix('.js').read_text(encoding='utf-8')
    if source.count('const cfg=CONFIG') != 1:
        raise ValueError('Recorder configuration anchor')
    script = source.replace('const cfg=CONFIG', 'const cfg=' + json.dumps(cfg), 1)
    out.mkdir(parents=True)
    bridge = Path(__file__).with_name('capture_rf2_qsa_batch_progress_bridge.mjs')
    request = {'pid': pid, 'script': script, 'out': str(out.resolve()), 'qsa': identity['qsa'],
               'controller': identity['controller'], 'timeout': timeout}
    subprocess.run(['node', str(bridge)], input=json.dumps(request), text=True, check=True)
    completion = json.loads((out / 'completion.json').read_text(encoding='utf-8'))
    if completion.get('kind') != 'complete' or type(completion.get('samples')) is not int or not 1 <= completion['samples'] <= 8:
        raise ValueError('Fy batch completion packet')
    observations = []
    for i in range(completion['samples']):
        meta = json.loads((out / f'batch{i}-ranges.json').read_text(encoding='utf-8'))
        raw = (out / f'batch{i}.bin').read_bytes()
        observations.append(decode_packet(meta, raw, identity, observations[-1] if observations else None))
    if observations[-1]['criterion_complete'] != completion['completed']:
        raise ValueError('Completed status mismatch')
    save_json(out / 'observation.json', {'source_sha256': EXE_SHA, 'tgm_sha256': TGM_SHA,
              'pid': pid, 'samples': observations, 'completed': completion['completed'],
              'scope': 'Eight consecutive Fy criterion barriers or earlier criterion satisfaction; no matrix parity'})
    save_json(out / 'manifest.json', {'source_sha256': EXE_SHA, 'tgm_sha256': TGM_SHA,
              'pid': pid, 'script_sha256': digest(script.encode()),
              'samples': completion['samples'], 'completed': completion['completed'],
              'pre_attach_prologue': active_signature,
              'coexisting_matrix_identity': str(matrix_identity_path) if matrix_identity_path is not None else None})
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('pid', type=int)
    p.add_argument('--identity', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--timeout', type=int, default=180)
    p.add_argument('--matrix-identity', type=Path,
                   help='Exact same-process identity from the already armed matrix recorder')
    p.add_argument('--expected-hook-prologue',
                   help='Fifteen live 99f260 bytes read before attach, lowercase hex')
    a = p.parse_args()
    print(prepare(a.pid, a.identity, a.out, a.timeout,
                  a.matrix_identity, a.expected_hook_prologue))


if __name__ == '__main__':
    main()
