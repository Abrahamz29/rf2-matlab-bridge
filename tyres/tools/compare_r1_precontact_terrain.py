"""Verify a combined R1 capture, replay 9ac770 and inventory terrain oracles."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]
from capture_r1_precontact_terrain import (EXPECTED_SOURCE, R1_SHA, _sha,
    signatures, validate_combined_directory, verify_combined_static)
from capture_r1_precontact_frame import expected_config, instrumented_script
from compare_r1_precontact_samecall import compare as compare_precontact


def validate_combined_manifest(capture: Path) -> tuple[dict, dict]:
    capture = Path(capture)
    manifest = json.loads((capture / 'manifest.json').read_text(encoding='utf-8'))
    before = json.loads((capture / 'before.json').read_text(encoding='utf-8'))
    config = manifest.get('configuration')
    expected = dict(base=before['loaded_image_base'],
                    runtime=before['runtime_contacts']['runtime'],
                    signatures=[dict(rva=rva, hex=code) for rva, code in signatures()])
    source = Path(__file__).with_name('capture_r1_precontact_terrain.js').read_text(encoding='utf-8')
    if source.count('const cfg=CONFIG') != 1:
        raise ValueError('Combined hook insertion point changed')
    injected = source.replace('const cfg=CONFIG', 'const cfg=' + json.dumps(expected), 1)
    if (config != expected or manifest.get('pid') != before.get('pid') or
            manifest.get('source_sha256') != EXPECTED_SOURCE or
            before.get('source_sha256') != EXPECTED_SOURCE or
            manifest.get('tgm_sha256') != R1_SHA or
            before.get('tgm_sha256') != R1_SHA or
            manifest.get('static_gate') != json.loads(json.dumps(verify_combined_static())) or
            manifest.get('script_sha256') != _sha(injected.encode())):
        raise ValueError('Combined manifest runtime/base identity')
    observed = validate_combined_directory(capture, runtime=config['runtime'], base=config['base'])
    if manifest.get('observation') != observed:
        raise ValueError('Combined manifest observation differs from raw packets')
    return manifest, observed


def compare(capture: Path, tgm: Path, table_path: Path) -> dict:
    capture = Path(capture)
    manifest, observed = validate_combined_manifest(capture)
    # The original arithmetic and strict source/table gates operate on the
    # precontact packet hashes. Only the manifest shape is adapted in memory.
    standalone_config = expected_config(json.loads((capture / 'before.json').read_text(encoding='utf-8')))
    adapted = {**manifest, 'configuration': standalone_config,
               'script_sha256': hashlib.sha256(instrumented_script(standalone_config).encode()).hexdigest(),
               'raw_sha256': observed['precontact']['raw_sha256']}
    pre = compare_precontact(capture, tgm, table_path, manifest_override=adapted)
    if pre['identity']['thread'] != observed['terrain']['thread']:
        raise ValueError('Precontact/terrain comparison crossed threads')
    terrain = observed['terrain']
    return dict(status=pre['status'], precontact=pre,
                terrain_oracle=dict(status='captured_not_replayed',
                    triangle_count=terrain['triangle_count'],
                    raw_sha256=terrain['raw_sha256'],
                    material_count=observed['material_count'],
                    material_sha256=observed['material_sha256'],
                    grid_output_sha256=observed['grid_output_sha256'],
                    corrected_grid_sha256=observed['corrected_grid_sha256'],
                    corrected_y_count=observed['corrected_y_count'],
                    height_inputs=observed['height_inputs'],
                    thread=terrain['thread'], frame=terrain['frame']),
                scope='Source replay of 9ac770 entry to 98f150 collision entry; '
                      'same-call aac590 output captured; post-height caller arithmetic '
                      'checked from captured helper returns, not from a source helper')


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('tgm', type=Path)
    parser.add_argument('runtime_table', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error('Fresh output path required')
    result = compare(args.capture, args.tgm, args.runtime_table)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    print(json.dumps(dict(status=result['status'],
                          precontact_checks=result['precontact']['checks'],
                          terrain_oracle=result['terrain_oracle']), indent=2))


if __name__ == '__main__':
    main()
