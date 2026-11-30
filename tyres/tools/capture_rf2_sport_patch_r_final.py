"""Read-only same-invocation Sport225 final Case-0 PatchR capture and audit.

Requires a fresh idle one-point tTool process. This does not start tTool.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import struct
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from capture_rf2_qsa_matrix import SOURCE_SHA as EXE_SHA, digest, save_json
from capture_rf2_qsa_snapshot import capture
from capture_rf2_sport_qsa_matrix_probe import AXES, NODES, PROBE_SHA, probe_record, validate_idle
from tyres.reconstruction.qsa_volume import patch_r_from_test_records

HEADER = 0xb8
TESTS = 10
PACKET = 0x80 + TESTS * HEADER + 4 * 8


def decode_packet(meta: dict, raw: bytes, before: dict) -> dict:
    if (meta.get('kind') != 'patch_r_final' or meta.get('test_id') != 14 or
            meta.get('case_index') != 0 or meta.get('qsa') != before['qsa'] or
            meta.get('controller') != before['controller'] or
            meta.get('sha256') != digest(raw) or meta.get('total_bytes') != PACKET or
            len(raw) != PACKET or type(meta.get('thread')) is not int or
            meta['thread'] <= 0):
        raise ValueError('Final PatchR packet identity/digest')
    qsa = int(before['qsa'], 16)
    record = int(meta['record_address'], 16)
    if record < 0x10000 or record >= 0x800000000000:
        raise ValueError('Final PatchR record pointer')
    r = struct.unpack_from('<16d', raw)
    headers = [raw[0x80+i*HEADER:0x80+(i+1)*HEADER] for i in range(TESTS)]
    if any(h[0x80] != 1 or struct.unpack_from('<Q', h, 0xa8)[0] -
           struct.unpack_from('<Q', h, 0xa0)[0] != NODES*13*0x20
           for h in headers):
        raise ValueError('Final PatchR source header gate')
    first = struct.unpack_from('<16d', headers[0])
    last = struct.unpack_from('<16d', headers[9])
    samples = [struct.unpack_from('<2d', h, 0x88) for h in headers]
    center = struct.unpack_from('<4d', raw, 0x80+TESTS*HEADER)
    if not all(math.isfinite(x) for x in (*r, *first, *last, *center,
                                         *(v for pair in samples for v in pair))):
        raise ValueError('Nonfinite PatchR source or output')
    source = patch_r_from_test_records(first, last, center[:2], center[2:], samples)
    predicted = source['patch_r16']
    exact = [struct.pack('<d', a) == struct.pack('<d', b)
             for a, b in zip(predicted, r)]
    return {'test_id': 14, 'case_index': 0, 'thread': meta['thread'],
            'qsa': hex(qsa), 'record_address': hex(record),
            'native_r16': r, 'source_r16': predicted,
            'exact_fields': sum(exact), 'field_count': 16,
            'exact_by_index': exact, 'native_r_sha256': digest(raw[:0x80]),
            'packet_sha256': digest(raw),
            'solver_status': source['volume_fit']['solve'].status,
            'middle_delta_m': source['middle_delta'],
            'limitation': 'Same-invocation serialization arithmetic over observed native test records; no independent contact-test generation.'}


def capture_probe(pid: int, tgm: Path, out: Path, *, timeout: int = 7200) -> Path:
    if out.exists() or not 1 <= timeout <= 7200:
        raise ValueError('Fresh output and bounded timeout required')
    compact = probe_record(tgm)
    before = capture(pid, tgm)
    validate_idle(before, pid)
    scheduler = before['automatic_scheduler']
    expected = {'previous_mean': 0.0, 'previous_previous_mean': 0.0,
                'reference_mean': 0.0, 'counter': 0, 'stagnant_samples': 0}
    if (scheduler['before']['adaptive_history'] != expected or
            scheduler['after']['adaptive_history'] != expected):
        raise ValueError('Require virgin scheduler')
    source = Path(before['source'])
    if digest(source.read_bytes()) != EXE_SHA:
        raise ValueError('Analyzed ModMode executable changed')
    template = Path(__file__).with_suffix('.js').read_text(encoding='utf-8')
    if template.count('const cfg=CONFIG') != 1:
        raise ValueError('Final PatchR hook template changed')
    cfg = {'base': before['loaded_image_base'], 'qsa': before['qsa'],
           'controller': before['controller'],
           'axes': [AXES['GaugePressure'], AXES['CarcassTemperature'],
                    AXES['RotationSquared']], 'compact_hex': compact.hex()}
    script = template.replace('const cfg=CONFIG', 'const cfg='+json.dumps(cfg), 1)
    out.mkdir(parents=True)
    save_json(out/'before.json', before)
    request = {'pid': pid, 'script': script, 'out': str(out.resolve()),
               'qsa': before['qsa'], 'controller': before['controller'],
               'timeout': timeout}
    bridge = Path(__file__).with_name('capture_rf2_sport_patch_r_final_bridge.mjs')
    subprocess.run(['node', str(bridge)], input=json.dumps(request), text=True, check=True)
    meta = json.loads((out/'patch-r-final.json').read_text(encoding='utf-8'))
    report = decode_packet(meta, (out/'patch-r-final.bin').read_bytes(), before)
    if digest(source.read_bytes()) != EXE_SHA or digest(tgm.read_bytes()) != PROBE_SHA:
        raise ValueError('Source/TGM changed during final PatchR capture')
    save_json(out/'comparison.json', report)
    save_json(out/'manifest.json', {'source_sha256': EXE_SHA,
              'tgm_sha256': PROBE_SHA, 'script_sha256': digest(script.encode()),
              'compact_lookup_sha256': digest(compact),
              'packet_sha256': report['packet_sha256']})
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pid', type=int)
    parser.add_argument('tgm', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--timeout', type=int, default=7200)
    args = parser.parse_args()
    print(capture_probe(args.pid, args.tgm, args.out, timeout=args.timeout))


if __name__ == '__main__':
    main()
