"""Arm a bounded, read-only 256-step warm R1 recorder on an idle non-R1 tTool.

The operator loads R1 and enables physics only after the bridge prints ARMED.
This module never starts or controls tTool. The five observer signatures are
checked by the reused bundle before any hook is installed.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import struct
import subprocess

import capture_r1_linked_16 as original


PHASES = ('force_enter', 'force_leave', 'gas_leave', 'coupling_enter',
          'runtime_leave')


def build_script(before: dict, target_tgm: Path) -> str:
    script = original.build_script(before, target_tgm)
    base = before['loaded_image_base']
    runtime = hex(int(before['controller'], 16) + 0x1f8)
    config = dict(base=base, runtime=runtime,
                  target_filename='pTool\\' + target_tgm.name)
    old = original.source('capture_r1_linked_16_motion.js', config)
    new = original.source('capture_r1_linked_256_motion.js', config)
    if script.count(old) != 1:
        raise ValueError('Original signed motion observer slot changed')
    return script.replace(old, new, 1)


def run(pid: int, loaded_tgm: Path, target_tgm: Path, out: Path,
        *, timeout: int = 1200) -> Path:
    if type(pid) is not int or pid <= 0 or not 60 <= timeout <= 2400:
        raise ValueError('Positive PID and timeout 60..2400 seconds required')
    loaded_tgm, target_tgm, out = map(Path, (loaded_tgm, target_tgm, out))
    if out.exists() or original.sha(target_tgm.read_bytes()) != original.R1_SHA or \
            target_tgm.parent.name.lower() != 'ptool':
        raise ValueError('Fresh output and pinned pTool R1 target required')
    before = original.capture(pid, loaded_tgm)
    controller = before['realtime_controller']
    if (before['source_sha256'] != original.EXPECTED_SOURCE or
            before['tgm_sha256'] != original.sha(loaded_tgm.read_bytes()) or
            before['tgm_sha256'] == original.R1_SHA or
            before['nodes'] not in (31, 49, 69) or
            any(before['ui_flags'].values()) or
            controller['pending_single_step'] or
            not before['automatic_scheduler']['adaptive_history_stable']):
        raise ValueError('Pinned executable/non-R1/idle preflight failed')
    if not original.FRIDA.is_file():
        raise FileNotFoundError('Installed Frida binding missing')
    original.verify_static()
    script = build_script(before, target_tgm)
    out.mkdir(parents=True)
    (out / 'before.json').write_text(json.dumps({**before,
        'target_tgm': str(target_tgm.resolve()), 'target_tgm_sha256': original.R1_SHA},
        indent=2, allow_nan=False), encoding='utf-8')
    runtime = hex(int(before['controller'], 16) + 0x1f8)
    request = dict(pid=pid, script=script, out=str(out.resolve()), timeout=timeout,
                   frida=str(original.FRIDA), runtime=runtime)
    subprocess.run(['node', str(Path(__file__).with_name(
        'capture_r1_linked_256_bridge.mjs'))],
        input=json.dumps(request), text=True, check=True)
    (out / 'thermal' / 'before.json').write_bytes((out / 'before.json').read_bytes())
    thermal = original.validate_thermal(out / 'thermal',
        {**before, 'target_tgm': str(target_tgm.resolve())}, original.R1_SHA)
    terrain = original.validate_terrain(out / 'terrain', runtime=runtime,
                                        base=before['loaded_image_base'])
    late = original.validate_all_late(out / 'late', runtime)
    done = json.loads((out / 'motion/completion.json').read_text())
    if (done['runtime'] != runtime or done['result'] != 'fixed_256_steps' or
            done['runtime_steps'] != 256 or done['packets'] != 1280):
        raise ValueError('Motion completion identity/budget')
    hashes = {}
    for step in range(1, 257):
        for phase in PHASES:
            sub = out / 'motion' / f'{step:03d}'
            meta = json.loads((sub / f'{phase}-ranges.json').read_text())
            raw = (sub / f'{phase}.bin').read_bytes()
            if (meta['runtime'] != runtime or meta['thread'] != done['thread'] or
                    meta['step'] != step or meta['phase'] != phase or
                    meta['sha256'] != original.sha(raw) or
                    sum(r['size'] for r in meta['ranges']) != len(raw)):
                raise ValueError(f'Motion packet identity/hash/bound {step}/{phase}')
            if phase == 'force_enter':
                scratch = [r for r in meta['ranges'] if r['label'] == 'scratch_j1_entry']
                if len(scratch) != 1 or scratch[0]['size'] != 4 or \
                        meta.get('scratch_prolog_rva') != '0x989897':
                    raise ValueError('Post-prolog scratch slot')
            elif phase == 'force_leave':
                reads = meta.get('scratch_reads')
                if not isinstance(meta.get('scratch_j1_leave_value'), int) or \
                        not isinstance(reads, list) or len(reads) > 512 or any(
                            row.get('step') != step or
                            not 0 <= row.get('pool_index', -1) < 504 or
                            row.get('j') not in (0, 1) or
                            row.get('rax') not in (0, 1) or
                            not isinstance(row.get('value'), int)
                            for row in reads):
                    raise ValueError('Pre-epilog/removal scratch bound')
            hashes[f'{step:03d}/{phase}'] = meta['sha256']
    first_meta = json.loads((out / 'motion/001/force_enter-ranges.json').read_text())
    first_raw = (out / 'motion/001/force_enter.bin').read_bytes()
    header_row = [r for r in first_meta['ranges'] if r['label'] == 'runtime_header']
    if len(header_row) != 1 or header_row[0]['size'] != 0x1408:
        raise ValueError('Initial warm runtime header missing')
    initial_temperature_k = struct.unpack_from('<d', first_raw,
        header_row[0]['offset'] + 0x12c0)[0]
    if abs(initial_temperature_k - 363.15) > 1e-8:
        raise ValueError(f'Warm runtime gas temperature mismatch: '
                         f'{initial_temperature_k} K, expected 363.15 K')
    if original.sha(target_tgm.read_bytes()) != original.R1_SHA:
        raise ValueError('Target TGM changed')
    report = dict(status='captured', pid=pid, runtime=runtime,
                  thread=done['thread'], source_sha256=original.EXPECTED_SOURCE,
                  target_tgm_sha256=original.R1_SHA,
                  script_sha256=original.sha(script.encode()),
                  thermal=thermal, terrain=terrain, late=late,
                  motion=done, motion_raw_sha256=hashes,
                  first_force_gas_temperature_k=initial_temperature_k,
                  capture_boundary='256 ordered runtime steps; five bounded motion '
                      'snapshots per step, first-call terrain/admission/thermal/force; '
                      'read-only target observers')
    (out / 'manifest.json').write_text(json.dumps(report, indent=2,
        allow_nan=False), encoding='utf-8')
    return out


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('pid', type=int)
    p.add_argument('loaded_tgm', type=Path)
    p.add_argument('target_tgm', type=Path)
    p.add_argument('--out', required=True, type=Path)
    p.add_argument('--timeout', type=int, default=1200)
    a = p.parse_args()
    print(run(a.pid, a.loaded_tgm, a.target_tgm, a.out, timeout=a.timeout))
