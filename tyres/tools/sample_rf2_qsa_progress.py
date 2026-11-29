"""Read-only, bounded live QSA progress samples for the exact R1 ModMode process.

Uses the previously verified same-process identity file. No process writes,
function calls, suspension, hooks, UI input, or broad memory scan. A live read
is not atomic; each sample retains before/after epoch fields and marks races.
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
import time

from capture_rf2_loaded_text import MODULEENTRY32W

EXE_SHA = '0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460'
TGM_SHA = 'df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1'
NODES, LAYERS, SECTIONS, STRIDE = 69, 2, 210, 0xb0
STATE_COUNT = NODES * LAYERS * SECTIONS
STATE_BYTES = STATE_COUNT * STRIDE
GLOBALS = (('previous_mean', 0x4d1bfb0, '<d'),
           ('previous_previous_mean', 0x4d1bfb8, '<d'),
           ('reference_mean', 0x4d1bfc0, '<d'),
           ('counter', 0x4d1bfc8, '<I'),
           ('stagnant_samples', 0x4d1bfd0, '<I'))


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def decode_force_norms(raw: bytes) -> dict:
    if len(raw) != STATE_BYTES:
        raise ValueError('Exact R1 state length required')
    peak = total = 0.0
    for i in range(STATE_COUNT):
        x, y, z = struct.unpack_from('<3d', raw, i * STRIDE)
        if not all(map(math.isfinite, (x, y, z))):
            raise ValueError('Nonfinite native force')
        magnitude = math.sqrt((x * x + y * y) + z * z)
        peak = max(peak, magnitude)
        total += magnitude
    mean = total / STATE_COUNT
    return {'max_force_n': peak, 'mean_force_n': mean, 'max_plus_mean_n': peak + mean}


def module_for_pid(k, pid: int) -> tuple[Path, int, int]:
    k.CreateToolhelp32Snapshot.argtypes = [w.DWORD, w.DWORD]
    k.CreateToolhelp32Snapshot.restype = w.HANDLE
    k.Module32FirstW.argtypes = [w.HANDLE, ctypes.POINTER(MODULEENTRY32W)]
    k.Module32NextW.argtypes = k.Module32FirstW.argtypes
    k.CloseHandle.argtypes = [w.HANDLE]
    snap = k.CreateToolhelp32Snapshot(0x18, pid)
    if snap == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    item = MODULEENTRY32W()
    item.dwSize = ctypes.sizeof(item)
    found = []
    try:
        ok = k.Module32FirstW(snap, ctypes.byref(item))
        while ok:
            if item.szModule.lower() == 'rfactor2 mod mode.exe':
                found.append((Path(item.szExePath), ctypes.cast(item.modBaseAddr, ctypes.c_void_p).value, item.modBaseSize))
            ok = k.Module32NextW(snap, ctypes.byref(item))
    finally:
        k.CloseHandle(snap)
    if len(found) != 1:
        raise ValueError('Expected one exact ModMode module')
    return found[0]


def sample(pid: int, identity_path: Path, count: int, interval: float) -> dict:
    if not 1 <= count <= 8 or not 0 <= interval <= 60:
        raise ValueError('At most eight samples, interval 0..60 s')
    identity = json.loads(identity_path.read_text(encoding='utf-8'))
    if identity.get('pid') != pid or identity.get('source_sha256') != EXE_SHA or identity.get('tgm_sha256') != TGM_SHA:
        raise ValueError('Exact same-process identity required')
    tgm = Path(identity['tgm'])
    if digest(tgm) != TGM_SHA:
        raise ValueError('R1 TGM differs')
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    source, base, image_size = module_for_pid(k, pid)
    if digest(source) != EXE_SHA or base != int(identity['loaded_image_base'], 16) or image_size <= 0x4d1bfd4:
        raise ValueError('Loaded source identity differs')
    qsa, controller = int(identity['qsa'], 16), int(identity['controller'], 16)
    if qsa != controller + 0x16a8 or len(identity['profile']) != NODES:
        raise ValueError('QSA/profile identity differs')
    k.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
    k.OpenProcess.restype = w.HANDLE
    k.ReadProcessMemory.argtypes = [w.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
    h = k.OpenProcess(0x410, False, pid)
    if not h:
        raise ctypes.WinError(ctypes.get_last_error())

    def read(address: int, size: int) -> bytes:
        if not 0x10000 <= address < 0x800000000000 or not 0 < size <= STATE_BYTES or address + size >= 0x800000000000:
            raise ValueError('Bounded read required')
        buf = ctypes.create_string_buffer(size)
        got = ctypes.c_size_t()
        if not k.ReadProcessMemory(h, address, buf, size, ctypes.byref(got)) or got.value != size:
            raise ctypes.WinError(ctypes.get_last_error())
        return buf.raw

    def header() -> dict:
        data = read(qsa, 0x260)
        state_begin, state_end = struct.unpack_from('<QQ', data, 0x150)
        profile_begin, profile_end = struct.unpack_from('<QQ', data, 0x100)
        result = {'step_counter': struct.unpack_from('<I', data, 4)[0],
                  'test_id': struct.unpack_from('<I', data, 0x258)[0],
                  'axisymmetric': data[0], 'fixed_pressure': data[0x40],
                  'state_begin': state_begin, 'state_end': state_end,
                  'profile_begin': profile_begin, 'profile_end': profile_end,
                  'layers': struct.unpack_from('<I', data, 0x118)[0],
                  'sections': struct.unpack_from('<I', data, 0x11c)[0],
                  'run_automated': read(controller + 0x23a4, 1)[0],
                  'run_physics': read(controller + 8, 1)[0]}
        if (result['layers'], result['sections']) != (LAYERS, SECTIONS) or state_end - state_begin != STATE_BYTES or profile_end - profile_begin != NODES * 0x2d0:
            raise ValueError('R1 state/profile vector changed')
        if result['fixed_pressure'] != 1 or result['run_automated'] != 1 or result['test_id'] >= 410:
            raise ValueError('Not in the expected automated R1 test')
        return result

    samples = []
    try:
        if struct.unpack('<Q', read(controller, 8))[0] != base + 0xf9ba58:
            raise ValueError('Controller vtable changed')
        initial = header()
        for i in range(NODES):
            point = struct.unpack('<3d', read(initial['profile_begin'] + i * 0x2d0, 24))
            if point != tuple(identity['profile'][i]['outer']):
                raise ValueError('R1 profile changed')
        for index in range(count):
            if index:
                time.sleep(interval)
            before = header()
            raw = read(before['state_begin'], STATE_BYTES)
            forces = decode_force_norms(raw)
            globals_ = {name: struct.unpack(fmt, read(base + rva, struct.calcsize(fmt)))[0]
                        for name, rva, fmt in GLOBALS}
            after = header()
            stable = all(before[key] == after[key] for key in
                         ('step_counter', 'test_id', 'state_begin', 'state_end',
                          'profile_begin', 'profile_end', 'run_automated'))
            samples.append({'ordinal': index, 'before': before, 'after': after,
                            'epoch_stable_by_header': stable,
                            'force_read_sha256': hashlib.sha256(raw).hexdigest(),
                            **forces, 'adaptive_history': globals_})
    finally:
        k.CloseHandle(h)
    return {'pid': pid, 'source_sha256': EXE_SHA, 'tgm_sha256': TGM_SHA,
            'loaded_image_base': hex(base), 'qsa': hex(qsa), 'samples': samples,
            'limitations': ['ReadProcessMemory samples are not atomic; unchanged headers do not prove force-buffer stability',
                            'Live force norm is diagnostic and not a completed case marker',
                            'No target memory write, hook, call, suspension or UI action']}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('pid', type=int)
    p.add_argument('--identity', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--samples', type=int, default=3)
    p.add_argument('--interval', type=float, default=15.0)
    a = p.parse_args()
    if a.out.exists():
        raise FileExistsError('Fresh output file required')
    result = sample(a.pid, a.identity, a.samples, a.interval)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    print(a.out)


if __name__ == '__main__':
    main()
