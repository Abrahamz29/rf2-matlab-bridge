"""Check per-cell compiled and wholemesh batch Case-4 source checkpoints."""
from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]
from capture_source_sport_case2_entry import sha


def load(report_path: Path) -> tuple[dict, dict, dict, dict]:
    report = json.loads(report_path.read_text())
    folder = report_path.with_suffix('.checkpoint')
    manifest = json.loads((folder / 'manifest.json').read_text())
    if (report['checkpoint_manifest_sha256'] != sha(folder / 'manifest.json') or
            manifest['state_sha256'] != sha(folder / 'state.json.gz') or
            manifest['control_sha256'] != sha(folder / 'control.json')):
        raise ValueError(f'Case-4 checkpoint digest {folder}')
    with gzip.open(folder / 'state.json.gz', 'rt') as stream:
        state = json.load(stream)
    control = json.loads((folder / 'control.json').read_text())
    return report, manifest, state, control


def compare(compiled: Path, batch: Path) -> dict:
    r0, m0, s0, c0 = load(compiled)
    r1, m1, s1, c1 = load(batch)
    p0, p1 = m0['provenance'], m1['provenance']
    if (p0['backend'] != 'compiled' or p1['backend'] != 'batch' or
            p0['tgm'] != p1['tgm'] or p0['executable'] != p1['executable'] or
            p0['entry_manifest_sha256'] != p1['entry_manifest_sha256'] or
            p0['firststep_manifest_sha256'] != p1['firststep_manifest_sha256'] or
            r0['steps'] != r1['steps'] or r0['latest'] != r1['latest'] or
            c0 != c1):
        raise ValueError('Case-4 backend identity/controller difference')
    differences = [key for key in s0 if key != 'settings_sha256' and s0[key] != s1[key]]
    if differences:
        raise ValueError(f'Case-4 physical checkpoint mismatch: {differences}')
    return dict(schema=1, kind='sport225_case4_batch_backend_parity',
                step=r0['steps'], scheduler=r0['global_scheduler_counter'],
                compiled_manifest_sha256=sha(compiled.with_suffix('.checkpoint') / 'manifest.json'),
                batch_manifest_sha256=sha(batch.with_suffix('.checkpoint') / 'manifest.json'),
                exact_physical_fields=[key for key in s0 if key != 'settings_sha256'],
                control_exact=True, residual_n=r0['latest']['combined_error'])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compiled', type=Path, required=True)
    parser.add_argument('--batch', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError('Fresh parity output required')
    result = compare(args.compiled, args.batch)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps({'step': result['step'], 'residual_n': result['residual_n'],
                      'exact_fields': len(result['exact_physical_fields'])}))


if __name__ == '__main__':
    main()
