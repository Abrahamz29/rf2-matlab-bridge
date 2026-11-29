"""Opt-in bounded native 98f150 segment producer capture; no attach on import.

`verify-static` checks the retained, SHA-bound code image without attaching.
`capture` requires an idle loaded TGM, then observes one explicit UI step.
Interceptor changes code/timing, but reads only bounded target memory.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import subprocess

from capture_rf2_qsa_snapshot import capture, EXPECTED_SOURCE
from rf2_segment_producer_schema import decode_pair

ANALYSIS_SHA = 'f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa'
ANALYSIS_IMAGE = Path('tyres/output/reconstruction/modmode-runtime/modmode.analysis.pe')
SIGNATURES = (
    (0x98f150, '40555356574154415541564157488dac'),
    (0x98f4a6, 'f2440f109d50530000f2450f59db'),
    (0x9904a5, 'f2440f10a720070000f20f10a728070000'),
)


def verify_static(image=ANALYSIS_IMAGE):
    image = Path(image)
    data = image.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != ANALYSIS_SHA:
        raise ValueError('Retained analysis image SHA mismatch')
    pe = struct.unpack_from('<I', data, 0x3c)[0]
    if data[pe:pe+4] != b'PE\0\0':
        raise ValueError('Expected PE image')
    count = struct.unpack_from('<H', data, pe + 6)[0]
    optional_size = struct.unpack_from('<H', data, pe + 20)[0]
    section_offset = pe + 24 + optional_size
    sections = []
    for i in range(count):
        o = section_offset + 40 * i
        virtual_size, rva, raw_size, raw_pointer = struct.unpack_from('<4I', data, o + 8)
        sections.append((rva, virtual_size, raw_size, raw_pointer))
    for rva, expected in SIGNATURES:
        size = len(expected) // 2
        hit = [(v, vs, rs, p) for v, vs, rs, p in sections if v <= rva and rva + size <= v + rs]
        if len(hit) != 1:
            raise ValueError('Signature RVA outside raw section')
        v, _, _, p = hit[0]
        if data[p + rva - v:p + rva - v + size].hex() != expected:
            raise ValueError(f'Static code signature mismatch at {rva:#x}')
    angle_rva = 0x1645b50
    if not any(v <= angle_rva and angle_rva + 3456 <= v + vs for v, vs, _, _ in sections):
        raise ValueError('Angle table outside declared virtual section')
    return dict(analysis_sha256=digest, code_signatures=len(SIGNATURES),
                input_budget=4704, output_budget=24208,
                angle_table_rva=hex(angle_rva),
                table_note='Virtual .data range; actual 432 doubles must be captured from running process')


def _save(path, obj):
    if path.exists():
        raise ValueError('Fresh output required')
    temp = path.with_name(path.name + '.tmp')
    with temp.open('x', encoding='utf-8') as file:
        json.dump(obj, file, indent=2, allow_nan=False)
        file.write('\n')
    temp.rename(path)


def run(pid, tgm, out, *, timeout=45):
    if type(pid) is not int or pid <= 0 or not 1 <= timeout <= 60:
        raise ValueError('Positive PID and timeout 1..60 required')
    out, tgm = Path(out), Path(tgm)
    if out.exists():
        raise ValueError('Fresh output directory required')
    static = verify_static()
    before = capture(pid, tgm, runtime_contacts=True)
    controller = before['realtime_controller']
    if (before['source_sha256'] != EXPECTED_SOURCE or
            hashlib.sha256(tgm.read_bytes()).hexdigest() != before['tgm_sha256']):
        raise ValueError('Executable/TGM gate')
    if (any(before['ui_flags'].values()) or controller['test_mode'] > -2 or
            controller['pending_single_step'] or controller['sample_rate'] <= 0 or
            not math.isfinite(controller['single_step_dt']) or
            controller['single_step_dt'] != 1. / controller['sample_rate']):
        raise ValueError('Idle single-step gate')
    if before['runtime_contacts']['pool_count'] != 504:
        raise ValueError('Expected 504-contact runtime allocation')
    config = dict(runtime=before['runtime_contacts']['runtime'], base=before['loaded_image_base'],
                  signatures=[dict(rva=r, hex=s) for r, s in SIGNATURES])
    source = Path(__file__).with_suffix('.js').read_text(encoding='utf-8')
    if source.count('const cfg=CONFIG') != 1:
        raise ValueError('Script configuration insertion point')
    source = source.replace('const cfg=CONFIG', 'const cfg=' + json.dumps(config), 1)
    binding = Path('C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js')
    if not binding.is_file():
        raise FileNotFoundError('Installed Frida Node binding required')
    out.mkdir(parents=True)
    _save(out / 'before.json', before)
    request = dict(pid=pid, script=source, out=str(out.resolve()),
                   runtime=config['runtime'], timeout=timeout)
    subprocess.run(['node', str(Path(__file__).with_name('capture_segment_producer_bridge.mjs'))],
                   input=json.dumps(request), text=True, check=True)
    mi = json.loads((out / 'producer_input-ranges.json').read_text(encoding='utf-8'))
    mo = json.loads((out / 'producer_output-ranges.json').read_text(encoding='utf-8'))
    decoded = decode_pair(mi, (out / 'producer_input.bin').read_bytes(),
                          mo, (out / 'producer_output.bin').read_bytes(),
                          runtime=config['runtime'], base=config['base'])
    if hashlib.sha256(tgm.read_bytes()).hexdigest() != before['tgm_sha256']:
        raise ValueError('TGM changed during capture')
    _save(out / 'manifest.json', dict(source_sha256=EXPECTED_SOURCE,
          tgm_sha256=before['tgm_sha256'], configuration=config, static_gate=static,
          script_sha256=hashlib.sha256(source.encode('utf-8')).hexdigest(),
          raw_sha256={'producer_input':decoded['input_sha256'],
                      'producer_output':decoded['output_sha256']},
          limitations=['Single 98f150 invocation; inputs are observed, not generated from TGM',
                       'Interceptor changes code/timing; bounded reads, no target writes',
                       'Instruction-ordered ranges are not process-wide atomic snapshots']))
    from compare_native_segment_producer import compare
    report = compare(out, tgm)
    _save(out / 'comparison.json', report)
    return out, report['status']


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('verify-static')
    c = commands.add_parser('capture')
    c.add_argument('pid', type=int)
    c.add_argument('tgm', type=Path)
    c.add_argument('--out', type=Path, required=True)
    c.add_argument('--timeout', type=int, default=45)
    args = parser.parse_args()
    if args.command == 'verify-static':
        print(json.dumps(verify_static(), indent=2))
    else:
        print(run(args.pid, args.tgm, args.out, timeout=args.timeout))
