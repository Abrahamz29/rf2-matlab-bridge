"""Read-only final Sport225 one-point Lookup/PatchR/PatchD snapshot.

Run only after the automated 115-test tTool run has ended and Root has turned
Run Automated/Run Physics off. This tool never calls a target function, hooks,
changes process memory, or controls the UI.
"""
from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
import hashlib
import json
import math
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tyres/tools'))

from capture_rf2_qsa_snapshot import capture
from capture_rf2_qsa_matrix import SOURCE_SHA as EXE_SHA, save_json
from capture_rf2_sport_qsa_matrix_probe import PROBE_SHA, NODES, LAYERS, SECTIONS, AXES

TGM = ROOT / 'tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm'
PRIOR = ROOT / 'tyres/output/reconstruction/sport225-patch-case7-first-20261205-run1/before.json'
COUNT = NODES * LAYERS * SECTIONS
R_CASES, TESTS = 11, 110
R_BYTES = R_CASES * 0x80
D_BYTES = NODES * 12 * 13 * 4
LOOKUP_BYTES = (24 + NODES * 4) * 8
TEST_BYTES = TESTS * 0xb8
QSA_HEADER_BYTES = 0xb60


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def f64_word(raw: bytes) -> dict:
    bits = struct.unpack('<Q', raw)[0]
    value = struct.unpack('<d', raw)[0]
    category = ('nan' if math.isnan(value) else
                'positive_infinity' if value == math.inf else
                'negative_infinity' if value == -math.inf else 'finite')
    return {'bits_le_hex': raw.hex(), 'bits_u64_hex': f'0x{bits:016x}',
            'classification': category,
            'value': value if category == 'finite' else None}


def f32_classes(raw: bytes) -> dict:
    counts = {'finite': 0, 'nan': 0, 'positive_infinity': 0,
              'negative_infinity': 0}
    unusual = []
    for index in range(len(raw) // 4):
        word = raw[index*4:index*4+4]
        value = struct.unpack('<f', word)[0]
        category = ('nan' if math.isnan(value) else
                    'positive_infinity' if value == math.inf else
                    'negative_infinity' if value == -math.inf else 'finite')
        counts[category] += 1
        if category != 'finite':
            unusual.append({'index': index, 'bits_le_hex': word.hex(),
                            'classification': category})
    return {'counts': counts, 'nonfinite_words': unusual}


def snapshot_identity(value: dict, prior: dict, pid: int) -> dict:
    fields = ('source_sha256', 'tgm_sha256', 'loaded_image_base',
              'controller', 'qsa', 'layers', 'sections', 'nodes')
    if (value.get('pid') != pid or prior.get('pid') != pid or
            any(value.get(key) != prior.get(key) for key in fields) or
            value['source_sha256'] != EXE_SHA or value['tgm_sha256'] != PROBE_SHA or
            (value['nodes'], value['layers'], value['sections']) !=
                (NODES, LAYERS, SECTIONS) or
            len(value['states']) != COUNT or
            any(value['ui_flags'].values()) or
            value['automatic_scheduler']['before']['adaptive_history'] !=
                value['automatic_scheduler']['after']['adaptive_history']):
        raise ValueError('Final idle Sport225 process identity/flags changed')
    return {key: value[key] for key in ('pid', *fields)} | {
        'step_counter': value['step_counter'],
        'ui_flags': value['ui_flags'],
        'adaptive_history': value['automatic_scheduler']['before']['adaptive_history'],
        'display_counter_observed': value['automatic_scheduler']['before']['display_counter'],
    }


class Reader:
    def __init__(self, pid: int):
        self.k = ctypes.WinDLL('kernel32', use_last_error=True)
        self.k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL,
                                       wintypes.DWORD]
        self.k.OpenProcess.restype = wintypes.HANDLE
        self.k.ReadProcessMemory.argtypes = [wintypes.HANDLE, ctypes.c_void_p,
                                              ctypes.c_void_p, ctypes.c_size_t,
                                              ctypes.POINTER(ctypes.c_size_t)]
        self.k.CloseHandle.argtypes = [wintypes.HANDLE]
        self.h = self.k.OpenProcess(0x410, False, pid)
        if not self.h:
            raise ctypes.WinError(ctypes.get_last_error())
        self.total = 0

    def close(self):
        if self.h:
            self.k.CloseHandle(self.h)
            self.h = None

    def read(self, address: int, size: int) -> bytes:
        if (not 0x10000 <= address < 0x7fffffffffff or
                not 0 < size <= 400000 or address + size > 0x800000000000 or
                self.total + size > 1500000):
            raise ValueError('Final snapshot bounded ReadProcessMemory range')
        out = ctypes.create_string_buffer(size)
        done = ctypes.c_size_t()
        if not self.k.ReadProcessMemory(self.h, address, out, size,
                                        ctypes.byref(done)) or done.value != size:
            raise ctypes.WinError(ctypes.get_last_error())
        self.total += size
        return out.raw


def _vector(header: bytes, offset: int, expected_size: int) -> int:
    begin, end = struct.unpack_from('<QQ', header, offset)
    if (begin < 0x10000 or begin & 7 or end < begin or
            end - begin != expected_size or end > 0x800000000000):
        raise ValueError(f'Native vector bound at QSA+0x{offset:x}')
    return begin


def read_once(reader: Reader, qsa: int) -> dict:
    header = reader.read(qsa, QSA_HEADER_BYTES)
    if (struct.unpack_from('<II', header, 0x118) != (LAYERS, SECTIONS) or
            struct.unpack_from('<I', header, 0xb40)[0] != NODES or
            header[0] != 0):
        raise ValueError('QSA final shape/mode changed')
    for offset, expected in zip((0xac8, 0xaf0, 0xb18),
                                (AXES['GaugePressure'],
                                 AXES['CarcassTemperature'],
                                 AXES['RotationSquared'])):
        address = _vector(header, offset, 16)
        if struct.unpack_from('<d', reader.read(address, 16))[0] != expected:
            raise ValueError('One-point QSA axis changed')
    records_address = _vector(header, 0x3d8, TEST_BYTES)
    d_addresses = [_vector(header, 0x978 + 0x18 * case, D_BYTES)
                   for case in range(R_CASES)]
    lookup_address = struct.unpack_from('<Q', header, 0xb48)[0]
    if not 0x10000 <= lookup_address < 0x800000000000:
        raise ValueError('Lookup pointer absent')
    test_headers = reader.read(records_address, TEST_BYTES)
    if any(test_headers[i*0xb8+0x80] != 1 for i in range(TESTS)):
        raise ValueError('All 110 Patch test headers must be complete')
    d_cases = [reader.read(address, D_BYTES) for address in d_addresses]
    return {'qsa_header': header,
            'patch_r': header[0x3f8:0x3f8+R_BYTES],
            'patch_d_cases': d_cases,
            'test_headers': test_headers,
            'lookup': reader.read(lookup_address, LOOKUP_BYTES),
            'addresses': {'qsa': qsa, 'lookup': lookup_address,
                          'test_headers': records_address,
                          'patch_d_cases': d_addresses},
            'automated_id_raw': struct.unpack_from('<I', header, 0x258)[0],
            'step_counter': struct.unpack_from('<I', header, 4)[0]}


def capture_final(pid: int, tgm: Path, prior_path: Path, out: Path) -> dict:
    if out.exists():
        raise FileExistsError('Fresh final output folder required')
    prior = json.loads(prior_path.read_text())
    if sha(tgm.read_bytes()) != PROBE_SHA:
        raise ValueError('Pinned one-point Sport225 TGM required')
    before = capture(pid, tgm)
    identity_before = snapshot_identity(before, prior, pid)
    qsa = int(before['qsa'], 16)
    reader = Reader(pid)
    try:
        first = read_once(reader, qsa)
        after = capture(pid, tgm)
        identity_after = snapshot_identity(after, prior, pid)
        second = read_once(reader, qsa)
    finally:
        reader.close()
    stable_before = {key: value for key, value in identity_before.items()
                     if key != 'display_counter_observed'}
    stable_after = {key: value for key, value in identity_after.items()
                    if key != 'display_counter_observed'}
    if (stable_before != stable_after or
            first['addresses'] != second['addresses'] or
            first['automated_id_raw'] != second['automated_id_raw'] or
            any(first[key] != second[key] for key in
                ('patch_r', 'lookup', 'test_headers')) or
            first['patch_d_cases'] != second['patch_d_cases']):
        raise RuntimeError('Final idle state changed across two bounded reads')
    out.mkdir(parents=True)
    (out / 'lookup_record.bin').write_bytes(first['lookup'])
    (out / 'patch_r11.bin').write_bytes(first['patch_r'])
    (out / 'patch_test_headers110.bin').write_bytes(first['test_headers'])
    for case, raw in enumerate(first['patch_d_cases']):
        (out / f'patch_d_case{case:02d}.bin').write_bytes(raw)
    header = first['lookup']
    lookup_words = [f64_word(header[8*i:8*i+8]) for i in range(24)]
    r_words = [[f64_word(first['patch_r'][case*0x80+i*8:
                                    case*0x80+i*8+8]) for i in range(16)]
               for case in range(R_CASES)]
    test_pairs = [[f64_word(first['test_headers'][i*0xb8+off:
                                          i*0xb8+off+8]) for off in (0x88, 0x90)]
                  for i in range(TESTS)]
    report = {
        'kind': 'sport225_final_idle_lookup_patch',
        'source_sha256': EXE_SHA, 'tgm_sha256': PROBE_SHA,
        'prior_snapshot_sha256': sha(prior_path.read_bytes()),
        'capture_tool_sha256': sha(Path(__file__).read_bytes()),
        'before': identity_before, 'after': identity_after,
        'read_process_memory_only': True,
        'two_read_identity_and_payload_exact': True,
        'automated_id_raw': first['automated_id_raw'],
        'step_counter': first['step_counter'],
        'addresses': {k: ([hex(x) for x in v] if isinstance(v, list) else hex(v))
                      for k, v in first['addresses'].items()},
        'lookup_record_sha256': sha(first['lookup']),
        'patch_r11_sha256': sha(first['patch_r']),
        'patch_test_headers110_sha256': sha(first['test_headers']),
        'patch_d_cases': [
            {'case': case, 'sha256': sha(raw), 'float32_count': len(raw)//4,
             'classification': f32_classes(raw)}
            for case, raw in enumerate(first['patch_d_cases'])],
        'lookup_header24': lookup_words,
        'patch_r11x16': r_words,
        'patch_test_load_volume110': test_pairs,
        'raw_bits_preserved': True,
        'nonfinite_json_policy': 'classification plus raw bit hex; JSON value null',
    }
    save_json(out / 'report.json', report)
    save_json(out / 'manifest.json', {
        'source_sha256': EXE_SHA, 'tgm_sha256': PROBE_SHA,
        'tool_sha256': report['capture_tool_sha256'],
        'report_sha256': sha((out / 'report.json').read_bytes()),
        'raw_files': {p.name: sha(p.read_bytes()) for p in sorted(out.glob('*.bin'))},
    })
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pid', type=int, required=True)
    parser.add_argument('--tgm', type=Path, default=TGM)
    parser.add_argument('--prior', type=Path, default=PRIOR)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--after-automated-finished', action='store_true',
                        help='Required: Root observed test115 complete and disabled automation')
    args = parser.parse_args()
    if not args.after_automated_finished:
        parser.error('Final capture requires explicit post-automation marker')
    report = capture_final(args.pid, args.tgm, args.prior, args.out)
    print(json.dumps({'automated_id_raw': report['automated_id_raw'],
                      'lookup_header9_11': report['lookup_header24'][9:12],
                      'r_cases': len(report['patch_r11x16']),
                      'd_cases': len(report['patch_d_cases']),
                      'test_pairs': len(report['patch_test_load_volume110'])}))


if __name__ == '__main__':
    main()
