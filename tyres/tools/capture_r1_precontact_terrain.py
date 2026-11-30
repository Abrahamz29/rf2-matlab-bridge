"""One read-only R1 step: 9ac770 prefix and complete aac590 boundary."""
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
from capture_r1_precontact_frame import (ANALYSIS, FRIDA, R1_SHA, SIGNATURES as PRE_SIGNATURES,
                                         verify_static, validate_directory as validate_pre)
from capture_r1_terrain_producer import SIGNATURES as TERRAIN_SIGNATURES
from rf2_r1_terrain_producer_schema import validate_directory as validate_terrain
from tyres.reconstruction.runtime_grid_height_correction import (
    correct_grid_heights, helper_arguments,
)

EXTRA_SIGNATURES = (
    (0x99071f, 'e88cee6fff0f28f0'),
    (0x990724, '0f28f00f28d7f2'),
    (0x990737, 'e874ee6ffff3410f'),
    (0x99073c, 'f3410f59c3f30f58c6'),
    (0x990765, '488b87a80d0000482b87a00d0000'),
)


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def signatures():
    merged = {}
    for rva, code in PRE_SIGNATURES + TERRAIN_SIGNATURES + EXTRA_SIGNATURES:
        if rva in merged and merged[rva] != code:
            raise ValueError(f'Conflicting instruction signature at {rva:#x}')
        merged[rva] = code
    return tuple((rva, code) for rva, code in merged.items())


def verify_combined_static(image: Path = ANALYSIS) -> dict:
    prior = verify_static(image)
    data = Path(image).read_bytes()
    pe = struct.unpack_from('<I', data, 0x3c)[0]
    count = struct.unpack_from('<H', data, pe + 6)[0]
    section_base = pe + 24 + struct.unpack_from('<H', data, pe + 20)[0]
    sections = [struct.unpack_from('<4I', data, section_base + 40 * index + 8)
                for index in range(count)]
    for rva, signature in signatures():
        size = len(signature) // 2
        offsets = [raw + rva - start for _, start, extent, raw in sections
                   if start <= rva and rva + size <= start + extent]
        if len(offsets) != 1 or data[offsets[0]:offsets[0] + size].hex() != signature:
            raise ValueError(f'Combined code signature mismatch at {rva:#x}')
    return {**prior, 'combined_code_signatures': len(signatures())}


def _save(path: Path, obj: dict) -> None:
    if path.exists():
        raise ValueError('Fresh output path required')
    temp = path.with_name(path.name + '.tmp')
    with temp.open('x', encoding='utf-8') as handle:
        json.dump(obj, handle, indent=2, allow_nan=False)
        handle.write('\n')
    temp.rename(path)


def _validate_height_inputs(folder: Path, *, runtime: str, base: str,
                            pre: dict, terrain: dict, input_meta: dict,
                            primitive_raw: bytes, grid_raw: bytes,
                            corrected_raw: bytes) -> dict:
    meta = json.loads((folder / 'terrain_height_inputs-ranges.json').read_text(encoding='utf-8'))
    raw = (folder / 'terrain_height_inputs.bin').read_bytes()
    source_addresses = {'materials': hex(int(base, 16) + 0x1da12c8),
                        'pi': hex(int(base, 16) + 0x100b148),
                        'k': hex(int(base, 16) + 0x100a4b0)}
    material_base, pi, k, count = struct.unpack_from('<QdfI', raw) if len(raw) >= 24 else (0, 0., 0., 0)
    if (meta.get('kind') != 'snapshot' or meta.get('phase') != 'terrain_height_inputs' or
            meta.get('runtime') != runtime or meta.get('thread') != pre['thread'] or
            meta.get('frame') != terrain['frame'] or meta.get('terrain') != terrain['terrain'] or
            meta.get('caller_return') != pre['caller_return'] or
            meta.get('image_base') != input_meta.get('image_base') or
            meta.get('caller_r9') != input_meta.get('caller_r9') or
            meta.get('format') != 'header24_slots49x64' or
            meta.get('source_addresses') != source_addresses or
            meta.get('material_base') != hex(material_base) or
            len(raw) != 3160 or count != 49 or meta.get('total_bytes') != len(raw) or
            meta.get('sha256') != _sha(raw) or not math.isfinite(pi) or not math.isfinite(k)):
        raise ValueError('Combined height-input phase/identity/shape')
    primitive_base = int(input_meta['primitiveBase'], 16)
    primitive_end = primitive_base + input_meta['primitives'] * 24
    points = []
    material_ids = []
    returns = []
    amplitudes = {}
    frequencies = {}
    arg_words = []
    for slot in range(49):
        at = 24 + slot * 64
        pointer, material_id, amplitude, frequency, first, second, *args = struct.unpack_from(
            '<QIfdffdddd', raw, at)
        if raw[at:at + 8] != grid_raw[slot * 8:(slot + 1) * 8]:
            raise ValueError('Height-input grid pointer changed')
        points.append(struct.unpack_from('<3d', grid_raw, 392 + slot * 24))
        if pointer == 0:
            if raw[at:at + 64] != bytes(64):
                raise ValueError('Null height slot has material/helper data')
            material_ids.append(None)
            returns.append(None)
            arg_words.append(None)
            continue
        if (not 0x10000 <= material_base < 0x800000000000 or
                not primitive_base <= pointer < primitive_end or
                (pointer - primitive_base) % 24):
            raise ValueError('Height-input primitive/material allocation')
        primitive_index = (pointer - primitive_base) // 24
        if material_id != primitive_raw[primitive_index * 24 + 19]:
            raise ValueError('Height-input material ID differs from primitive')
        if not all(math.isfinite(value) for value in (amplitude, frequency, first, second, *args)):
            raise ValueError('Nonfinite height material/helper value')
        if (material_id in amplitudes and
                (struct.pack('<f', amplitudes[material_id]) != raw[at + 12:at + 16] or
                 struct.pack('<d', frequencies[material_id]) != raw[at + 16:at + 24])):
            raise ValueError('Height material record changed within call')
        amplitudes[material_id] = amplitude
        frequencies[material_id] = frequency
        material_ids.append(material_id)
        returns.append((first, second))
        arg_words.append(raw[at + 32:at + 64])
    nonnull = sum(material_id is not None for material_id in material_ids)
    if meta.get('nonnull_count') != nonnull:
        raise ValueError('Height-input nonnull count')
    expected_args = helper_arguments(points, material_ids, frequencies, pi_binary64=pi)
    helper_arg_exact = sum(
        expected is not None and struct.pack('<4d', *expected[0], *expected[1]) == word
        for expected, word in zip(expected_args, arg_words))
    calculated = correct_grid_heights(points, material_ids, amplitudes, returns,
                                      k_binary32=k)
    exact_heights = sum(
        struct.pack('<d', point[1]) == corrected_raw[392 + slot * 24 + 8:392 + slot * 24 + 16]
        for slot, point in enumerate(calculated))
    return dict(sha256=meta['sha256'], nonnull_slots=nonnull,
                helper_argument_exact_slots=helper_arg_exact,
                corrected_height_exact_slots=exact_heights,
                scope='Captured material constants, helper arguments/returns and caller arithmetic; helper body unresolved')


def validate_combined_directory(folder: Path, *, runtime: str, base: str) -> dict:
    folder = Path(folder)
    pre = validate_pre(folder, runtime=runtime, base=base)
    terrain = validate_terrain(folder, runtime=runtime)
    input_meta = json.loads((folder / 'terrain_input-ranges.json').read_text(encoding='utf-8'))
    input_raw = (folder / 'terrain_input.bin').read_bytes()
    material_meta = json.loads((folder / 'terrain_materials-ranges.json').read_text(encoding='utf-8'))
    material_raw = (folder / 'terrain_materials.bin').read_bytes()
    primitive_count = input_meta['primitives']
    primitive_start = 1816 + 32 * input_meta['nodes']
    primitive_raw = input_raw[primitive_start:primitive_start + 24 * primitive_count]
    material_count = max((primitive_raw[i * 24 + 19] + 1 for i in range(primitive_count)
                          if primitive_raw[i * 24 + 12] & 8), default=0)
    material_base = struct.unpack_from('<Q', material_raw, 0)[0] if len(material_raw) >= 8 else -1
    ranges = material_meta.get('ranges')
    expected_material_ranges = [
        ('material pointer', int(terrain['terrain'], 16) + 0xb0, 8, 0)]
    if material_count:
        expected_material_ranges.append(('material heights', material_base, 4 * material_count, 8))
    if (material_meta.get('kind') != 'snapshot' or material_meta.get('phase') != 'terrain_materials' or
            material_meta.get('runtime') != runtime or material_meta.get('thread') != terrain['thread'] or
            material_meta.get('frame') != terrain['frame'] or material_meta.get('terrain') != terrain['terrain'] or
            material_meta.get('caller_return') != pre['caller_return'] or
            material_meta.get('image_base') != input_meta.get('image_base') or
            material_meta.get('caller_r9') != input_meta.get('caller_r9') or
            material_meta.get('material_count') != material_count or
            material_meta.get('primitive_count') != primitive_count or
            material_meta.get('material_base') != hex(material_base) or
            (material_count and not 0x10000 <= material_base < 0x800000000000) or
            len(material_raw) != 8 + 4 * material_count or
            material_meta.get('total_bytes') != len(material_raw) or
            material_meta.get('sha256') != _sha(material_raw) or
            not isinstance(ranges, list) or len(ranges) != len(expected_material_ranges)):
        raise ValueError('Combined material phase/invocation/hash')
    for row, (label, address, size, offset) in zip(ranges, expected_material_ranges):
        if (row.get('label') != label or int(row.get('address', '0'), 16) != address or
                row.get('size') != size or row.get('offset') != offset):
            raise ValueError('Combined material range')
    meta = json.loads((folder / 'terrain_grid_output-ranges.json').read_text(encoding='utf-8'))
    raw = (folder / 'terrain_grid_output.bin').read_bytes()
    frame = int(terrain['frame'], 16)
    expected = [('post sample pointer grid', frame + 0xf0, 392, 0),
                ('post sample position grid', frame + 0x410, 1176, 392)]
    ranges = meta.get('ranges')
    if (pre['thread'] != terrain['thread'] or meta.get('kind') != 'snapshot' or
            meta.get('phase') != 'terrain_grid_output' or meta.get('runtime') != runtime or
            meta.get('thread') != pre['thread'] or meta.get('frame') != terrain['frame'] or
            meta.get('terrain') != terrain['terrain'] or
            meta.get('image_base') != input_meta.get('image_base') or
            meta.get('caller_r9') != input_meta.get('caller_r9') or
            meta.get('caller_return') != pre['caller_return'] or
            meta.get('total_bytes') != 1568 or len(raw) != 1568 or
            meta.get('sha256') != _sha(raw) or not isinstance(ranges, list) or
            len(ranges) != 2):
        raise ValueError('Combined grid phase/invocation/hash')
    for row, (label, address, size, offset) in zip(ranges, expected):
        if (row.get('label') != label or int(row.get('address', '0'), 16) != address or
                row.get('size') != size or row.get('offset') != offset):
            raise ValueError('Combined grid range')
    corrected_meta = json.loads((folder / 'terrain_grid_corrected-ranges.json').read_text(encoding='utf-8'))
    corrected_raw = (folder / 'terrain_grid_corrected.bin').read_bytes()
    corrected_expected = [('corrected pointer grid', frame + 0xf0, 392, 0),
                          ('corrected position grid', frame + 0x410, 1176, 392)]
    corrected_ranges = corrected_meta.get('ranges')
    if (corrected_meta.get('kind') != 'snapshot' or
            corrected_meta.get('phase') != 'terrain_grid_corrected' or
            corrected_meta.get('runtime') != runtime or
            corrected_meta.get('thread') != pre['thread'] or
            corrected_meta.get('frame') != terrain['frame'] or
            corrected_meta.get('terrain') != terrain['terrain'] or
            corrected_meta.get('caller_return') != pre['caller_return'] or
            corrected_meta.get('image_base') != input_meta.get('image_base') or
            corrected_meta.get('caller_r9') != input_meta.get('caller_r9') or
            corrected_meta.get('total_bytes') != 1568 or len(corrected_raw) != 1568 or
            corrected_meta.get('sha256') != _sha(corrected_raw) or
            not isinstance(corrected_ranges, list) or len(corrected_ranges) != 2):
        raise ValueError('Combined corrected-grid phase/invocation/hash')
    for row, (label, address, size, offset) in zip(corrected_ranges, corrected_expected):
        if (row.get('label') != label or int(row.get('address', '0'), 16) != address or
                row.get('size') != size or row.get('offset') != offset):
            raise ValueError('Combined corrected-grid range')
    if corrected_raw[:392] != raw[:392]:
        raise ValueError('Height correction changed grid pointers')
    changed_y = 0
    for i in range(49):
        a = raw[392 + i * 24:392 + (i + 1) * 24]
        b = corrected_raw[392 + i * 24:392 + (i + 1) * 24]
        if a[:8] != b[:8] or a[16:] != b[16:]:
            raise ValueError('Height correction changed grid X/Z')
        if not math.isfinite(struct.unpack_from('<d', b, 8)[0]):
            raise ValueError('Nonfinite corrected grid height')
        if raw[i * 8:(i + 1) * 8] == bytes(8) and a[8:16] != b[8:16]:
            raise ValueError('Null-pointer grid height changed')
        changed_y += a[8:16] != b[8:16]
    height = _validate_height_inputs(folder, runtime=runtime, base=base,
                                     pre=pre, terrain=terrain, input_meta=input_meta,
                                     primitive_raw=primitive_raw, grid_raw=raw,
                                     corrected_raw=corrected_raw)
    for phase in ('terrain_input', 'terrain_output'):
        phase_meta = json.loads((folder / (phase + '-ranges.json')).read_text(encoding='utf-8'))
        if phase_meta.get('caller_return') != pre['caller_return']:
            raise ValueError('Combined terrain caller changed')
    return dict(precontact=pre, terrain=terrain,
                material_count=material_count, material_sha256=material_meta['sha256'],
                grid_output_sha256=meta['sha256'],
                corrected_grid_sha256=corrected_meta['sha256'],
                corrected_y_count=changed_y,
                height_inputs=height,
                scope='One selected 9ac770 caller, 98f150 collision, aac590 terrain call and post-height grid')


def run(pid: int, tgm: Path, out: Path, *, timeout: int = 60) -> Path:
    if type(pid) is not int or pid <= 0 or not 1 <= timeout <= 120:
        raise ValueError('Positive PID and timeout 1..120 required')
    tgm, out = Path(tgm), Path(out)
    if out.exists() or _sha(tgm.read_bytes()) != R1_SHA:
        raise ValueError('Fresh output and exact stock R1 TGM required')
    static = verify_combined_static()
    before = capture(pid, tgm, runtime_contacts=True)
    ctrl = before['realtime_controller']
    if (before['source_sha256'] != EXPECTED_SOURCE or before['tgm_sha256'] != R1_SHA or
            before['nodes'] != 69 or before['runtime_contacts']['pool_count'] != 504 or
            any(before['ui_flags'].values()) or ctrl['test_mode'] > -2 or
            ctrl['pending_single_step'] or
            not math.isfinite(ctrl['sample_rate']) or ctrl['sample_rate'] <= 0 or
            not math.isfinite(ctrl['single_step_dt']) or
            ctrl['single_step_dt'] != 1. / ctrl['sample_rate']):
        raise ValueError('Executable/TGM/idle single-step gate')
    if not FRIDA.is_file():
        raise FileNotFoundError('Installed Frida Node binding required')
    config = dict(base=before['loaded_image_base'], runtime=before['runtime_contacts']['runtime'],
                  signatures=[dict(rva=rva, hex=code) for rva, code in signatures()])
    source = Path(__file__).with_suffix('.js').read_text(encoding='utf-8')
    if source.count('const cfg=CONFIG') != 1:
        raise ValueError('Combined recorder insertion point')
    source = source.replace('const cfg=CONFIG', 'const cfg=' + json.dumps(config), 1)
    out.mkdir(parents=True)
    _save(out / 'before.json', before)
    subprocess.run(['node', str(Path(__file__).with_name('capture_r1_precontact_terrain_bridge.mjs'))],
                   input=json.dumps(dict(pid=pid, script=source, out=str(out.resolve()),
                                         runtime=config['runtime'], timeout=timeout)),
                   text=True, check=True)
    observation = validate_combined_directory(out, runtime=config['runtime'], base=config['base'])
    if (_sha(tgm.read_bytes()) != R1_SHA or
            _sha(Path(before['source']).read_bytes()) != EXPECTED_SOURCE):
        raise ValueError('Source/TGM changed during capture')
    _save(out / 'observation.json', observation)
    _save(out / 'manifest.json', dict(pid=pid, source_sha256=EXPECTED_SOURCE,
        tgm_sha256=R1_SHA, static_gate=static, configuration=config,
        script_sha256=_sha(source.encode()), observation=observation,
        limitations=['Read-only Frida hooks change timing',
                     'One selected runtime invocation; no upstream dynamics or terrain generation',
                     'aac590 algorithm and full contact/force trajectory remain unvalidated']))
    return out


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pid', type=int)
    parser.add_argument('tgm', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--timeout', type=int, default=60)
    args = parser.parse_args()
    print(run(args.pid, args.tgm, args.out, timeout=args.timeout))
