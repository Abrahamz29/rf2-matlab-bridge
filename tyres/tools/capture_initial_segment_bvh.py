"""Capture one initial 504-segment BVH construction on an idle R1 TGM reload.

Arm after loading the exact R1 TGM, then reload that same file once in tTool.
No process attachment occurs on import or during ``verify-static``.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

from capture_rf2_qsa_snapshot import EXPECTED_SOURCE, capture

ANALYSIS = Path('tyres/output/reconstruction/modmode-runtime/modmode.analysis.pe')
ANALYSIS_SHA = 'f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa'
R1_SHA = 'df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1'
SIGNATURES = ((0xaabd70, '4c8bdc55535657498d6ba14881ec9800'),
              (0x9af965, 'e806c40f00498bcde88e'),
              (0xaac26d, 'e85ef7ffff488b4df74833cc'))
FRIDA = Path('C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js')
PHASE_RANGES = {
    'entry': (('container', 40), ('initial_segments', 504*48),
              ('entry_map0', 504*2), ('entry_map1', 504*2)),
    'return': (('container', 40), ('node_allocation', None),
               ('reordered_segments', 504*48), ('return_map0', 504*2),
               ('return_map1', 504*2)),
}


def verify_static(image=ANALYSIS):
    data = Path(image).read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != ANALYSIS_SHA:
        raise ValueError('Retained analysis PE SHA mismatch')
    pe = struct.unpack_from('<I', data, 0x3c)[0]
    if data[pe:pe+4] != b'PE\0\0':
        raise ValueError('Expected PE image')
    count, optional = struct.unpack_from('<H', data, pe+6)[0], struct.unpack_from('<H', data, pe+20)[0]
    offset = pe+24+optional
    sections = [struct.unpack_from('<4I', data, offset+40*i+8) for i in range(count)]
    for rva, signature in SIGNATURES:
        n = len(signature)//2
        found = [data[raw+rva-virtual:raw+rva-virtual+n].hex()
                 for _, virtual, raw_size, raw in sections
                 if virtual <= rva and rva+n <= virtual+raw_size]
        if found != [signature]:
            raise ValueError(f'Code signature mismatch at RVA {rva:#x}')
    return {'analysis_sha256': digest, 'signatures': len(SIGNATURES),
            'call_site': '9af965 -> aabd70, return 9af96a',
            'entry_budget': 26248, 'return_budget': 58472}


def _save(path, value):
    if path.exists():
        raise ValueError('Fresh output file required')
    temp = path.with_name(path.name+'.tmp')
    with temp.open('x', encoding='utf-8') as handle:
        json.dump(value, handle, indent=2, allow_nan=False)
        handle.write('\n')
    temp.rename(path)


def _container(raw):
    return dict(node=struct.unpack_from('<Q', raw, 0)[0],
                capacity=struct.unpack_from('<I', raw, 8)[0],
                count=struct.unpack_from('<I', raw, 12)[0],
                segments=struct.unpack_from('<Q', raw, 16)[0],
                map0=struct.unpack_from('<Q', raw, 24)[0],
                map1=struct.unpack_from('<Q', raw, 32)[0])


def _permutation(raw):
    return tuple(struct.unpack_from('<504H', raw))


def validate(directory, runtime, container, base):
    """Validate saved packet shape, identities and full two-way permutation."""
    directory = Path(directory)
    identity = None
    phases = {}
    for phase in ('entry', 'return'):
        meta = json.loads((directory / f'{phase}-ranges.json').read_text(encoding='utf-8'))
        raw = (directory / f'{phase}.bin').read_bytes()
        if meta.get('phase') != phase or meta.get('runtime') != runtime or meta.get('container') != container:
            raise ValueError('Packet phase/runtime/container mismatch')
        key = (meta.get('thread'), meta.get('return_address'))
        if not isinstance(key[0], int) or key[1] != hex(int(base, 16)+0x9af96a):
            raise ValueError('Caller/thread identity')
        if identity is not None and key != identity:
            raise ValueError('Entry/return invocation differs')
        identity = key
        if len(raw) != meta.get('total_bytes') or len(raw) > (26248 if phase == 'entry' else 58472):
            raise ValueError('Raw byte budget')
        if hashlib.sha256(raw).hexdigest() != meta.get('sha256'):
            raise ValueError('Raw SHA mismatch')
        expected = PHASE_RANGES[phase]
        ranges = meta.get('ranges')
        if not isinstance(ranges, list) or len(ranges) != len(expected):
            raise ValueError('Range count')
        cursor = 0
        chunks = {}
        for item, (label, size) in zip(ranges, expected):
            n = item.get('size')
            if item.get('label') != label or item.get('offset') != cursor or not isinstance(n, int):
                raise ValueError('Range layout')
            if size is not None and n != size:
                raise ValueError('Range byte count')
            if size is None and (n < 32 or n > 1007*32 or n % 32):
                raise ValueError('Node allocation bound')
            chunks[label] = raw[cursor:cursor+n]
            cursor += n
        if cursor != len(raw) or int(ranges[0]['address'], 16) != int(container, 16):
            raise ValueError('Container/range offset')
        fields = _container(chunks['container'])
        if fields['count'] != 504 or fields['segments'] != int(ranges[1 if phase == 'entry' else 2]['address'], 16):
            raise ValueError('Container segment/count')
        map0, map1 = _permutation(chunks[f'{phase}_map0']), _permutation(chunks[f'{phase}_map1'])
        if set(map0) != set(range(504)) or set(map1) != set(range(504)):
            raise ValueError('Incomplete BVH permutation')
        if phase == 'entry':
            if fields['node'] != 0 or map0 != tuple(range(504)) or map1 != tuple(range(504)):
                raise ValueError('Initial node/map state')
        else:
            if fields['node'] != int(ranges[1]['address'], 16) or fields['capacity']*32 != ranges[1]['size']:
                raise ValueError('Node pointer/capacity')
            if any(map0[map1[i]] != i for i in range(504)):
                raise ValueError('BVH maps are not inverse')
        phases[phase] = dict(fields=fields, ranges=ranges, sha256=meta['sha256'],
                             map0=map0, map1=map1)
    before, after = phases['entry'], phases['return']
    for name in ('map0', 'map1'):
        if before['fields'][name] != after['fields'][name]:
            raise ValueError('Map allocation changed')
    if before['fields']['segments'] == after['fields']['segments']:
        raise ValueError('Expected reordered segment allocation')
    completion = json.loads((directory / 'completion.json').read_text(encoding='utf-8'))
    if (completion.get('kind') != 'complete' or completion.get('runtime') != runtime or
        completion.get('container') != container or completion.get('thread') != identity[0] or
        completion.get('return_address') != identity[1] or
        completion.get('capacity') != after['fields']['capacity']):
        raise ValueError('Completion identity')
    return dict(runtime=runtime, container=container, thread=identity[0],
                capacity=after['fields']['capacity'], raw_sha256={p: phases[p]['sha256'] for p in phases},
                reordered_map0_prefix=after['map0'][:16], reordered_map1_prefix=after['map1'][:16],
                limits='One same-load initial builder return; no independent tree algorithm proved')


def run(pid, tgm, out, *, timeout=180):
    if type(pid) is not int or pid <= 0 or not 15 <= timeout <= 600:
        raise ValueError('Positive PID and timeout 15..600 required')
    out, tgm = Path(out), Path(tgm)
    if out.exists() or hashlib.sha256(tgm.read_bytes()).hexdigest() != R1_SHA:
        raise ValueError('Fresh directory and exact stock R1 TGM required')
    static = verify_static()
    before = capture(pid, tgm, runtime_contacts=True)
    controller = before['realtime_controller']
    if (before['source_sha256'] != EXPECTED_SOURCE or before['tgm_sha256'] != R1_SHA or
        before['nodes'] != 69 or before['runtime_contacts']['pool_count'] != 504 or
        any(before['ui_flags'].values()) or controller['test_mode'] > -2 or
        controller['pending_single_step'] or controller['sample_rate'] <= 0 or
        not math.isfinite(controller['single_step_dt'])):
        raise ValueError('EXE/TGM/idle runtime gate')
    base = before['loaded_image_base']
    runtime = before['runtime_contacts']['runtime']
    container = hex(int(runtime, 16)+0xde8)
    config = dict(base=base, runtime=runtime, container=container, controller=before['controller'],
                  signatures=[dict(rva=rva, hex=signature) for rva, signature in SIGNATURES])
    source = Path(__file__).with_suffix('.js').read_text(encoding='utf-8')
    if source.count('const cfg=CONFIG') != 1 or not FRIDA.is_file():
        raise ValueError('Recorder template or existing Frida binding unavailable')
    source = source.replace('const cfg=CONFIG', 'const cfg='+json.dumps(config), 1)
    out.mkdir(parents=True)
    _save(out/'before.json', before)
    request = dict(pid=pid, script=source, out=str(out.resolve()), runtime=runtime,
                   container=container, return_address=hex(int(base, 16)+0x9af96a), timeout=timeout)
    subprocess.run(['node', str(Path(__file__).with_name('capture_initial_segment_bvh_bridge.mjs'))],
                   input=json.dumps(request), text=True, check=True)
    observation = validate(out, runtime, container, base)
    after = capture(pid, tgm, runtime_contacts=True)
    if (after['source_sha256'] != EXPECTED_SOURCE or after['tgm_sha256'] != R1_SHA or
        after['runtime_contacts']['runtime'] != runtime or after['controller'] != before['controller'] or
        hashlib.sha256(tgm.read_bytes()).hexdigest() != R1_SHA):
        raise ValueError('Post-reload executable/TGM/runtime identity changed')
    _save(out/'after.json', after)
    _save(out/'observation.json', observation)
    _save(out/'manifest.json', dict(source_sha256=EXPECTED_SOURCE, tgm_sha256=R1_SHA,
          analysis_sha256=ANALYSIS_SHA, static_gate=static, configuration=config,
          script_sha256=hashlib.sha256(source.encode()).hexdigest(),
          raw_sha256=observation['raw_sha256'],
          limitations=['UI reload must select the same byte-identical R1 TGM; process geometry is checked before and after',
                       'The recorder observes one builder call and changes timing; no target writes',
                       'Node allocation may include unused trailing bytes; semantic tree rebuild remains unverified']))
    return out, observation


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('verify-static')
    item = commands.add_parser('capture')
    item.add_argument('pid', type=int)
    item.add_argument('tgm', type=Path)
    item.add_argument('--out', required=True, type=Path)
    item.add_argument('--timeout', type=int, default=180)
    args = parser.parse_args()
    print(json.dumps(verify_static() if args.command == 'verify-static' else
                     run(args.pid, args.tgm, args.out, timeout=args.timeout)[1], indent=2))
