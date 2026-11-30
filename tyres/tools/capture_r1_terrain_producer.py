"""Bounded, read-only R1 aac590 entry/return recorder; no attach on import."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]
from capture_rf2_qsa_snapshot import capture, EXPECTED_SOURCE
from rf2_r1_terrain_producer_schema import validate_directory

SIGNATURES = ((0x98f150, '40555356574154415541564157488dac'),
              (0x9906b8, 'e8d3be1100488db518040000'),
              (0x9906bd, '488db5180400004c8db5f0000000'),
              (0x99117c, 'e88f9e11004533c9488b4308482b0348'))


def _save(path: Path, obj: dict) -> None:
    if path.exists():
        raise ValueError('Fresh file required')
    temp = path.with_name(path.name + '.tmp')
    with temp.open('x', encoding='utf-8') as handle:
        json.dump(obj, handle, indent=2, allow_nan=False)
        handle.write('\n')
    temp.rename(path)


def run(pid: int, tgm: Path, out: Path, *, timeout: int = 45) -> Path:
    if not 1 <= timeout <= 60:
        raise ValueError('Timeout 1..60 required')
    tgm, out = Path(tgm), Path(out)
    if out.exists():
        raise ValueError('Fresh output directory required')
    before = capture(pid, tgm, runtime_contacts=True)
    controller = before['realtime_controller']
    if (before['source_sha256'] != EXPECTED_SOURCE or
            hashlib.sha256(tgm.read_bytes()).hexdigest() != before['tgm_sha256']):
        raise ValueError('EXE/TGM identity gate')
    if (any(before['ui_flags'].values()) or controller['test_mode'] > -2 or
            controller['pending_single_step'] or controller['sample_rate'] <= 0 or
            controller['single_step_dt'] != 1. / controller['sample_rate']):
        raise ValueError('Idle/controller gate')
    config = dict(runtime=before['runtime_contacts']['runtime'],
                  base=before['loaded_image_base'],
                  signatures=[dict(rva=rva, hex=code) for rva, code in SIGNATURES])
    script = Path(__file__).with_suffix('.js').read_text(encoding='utf-8').replace(
        'const cfg=CONFIG', 'const cfg=' + json.dumps(config), 1)
    frida = Path('C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js')
    if not frida.is_file():
        raise FileNotFoundError('Existing Frida binding required')
    out.mkdir(parents=True)
    _save(out / 'before.json', before)
    subprocess.run(['node', str(Path(__file__).with_name('capture_r1_terrain_producer_bridge.mjs'))],
                   input=json.dumps(dict(pid=pid, script=script, out=str(out.resolve()),
                                         runtime=config['runtime'], timeout=timeout)),
                   text=True, check=True)
    observation = validate_directory(out, runtime=config['runtime'])
    if hashlib.sha256(tgm.read_bytes()).hexdigest() != before['tgm_sha256']:
        raise ValueError('TGM changed during capture')
    _save(out / 'manifest.json', dict(source_sha256=EXPECTED_SOURCE,
        tgm_sha256=before['tgm_sha256'], configuration=config, pid=pid,
        script_sha256=hashlib.sha256(script.encode()).hexdigest(), observation=observation,
        limitations=['The bounded populated terrain BVH, primitive and vertex arrays are captured as external inputs',
                     'This bounds the aac590 call and its output but does not replay aac590 yet',
                     'One invocation; no multi-step contact persistence or force prediction']))
    return out


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pid', type=int)
    parser.add_argument('tgm', type=Path)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--timeout', type=int, default=45)
    args = parser.parse_args()
    print(run(args.pid, args.tgm, args.out, timeout=args.timeout))
