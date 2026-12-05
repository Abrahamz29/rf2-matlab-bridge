"""Preserve the exact source bytes bound by a prospective R1 prediction."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[2]


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def archive(prediction: Path, out: Path) -> dict:
    manifest_path = out.with_suffix(out.suffix + '.manifest.json')
    if out.exists() or manifest_path.exists():
        raise FileExistsError('Fresh archive and manifest paths required')
    prediction_raw = prediction.read_bytes()
    frozen = json.loads(prediction_raw)
    if (frozen.get('status') != 'source_prediction_before_heldout_native_capture' or
            frozen.get('source_manifest_complete') is not True or
            len(frozen['source_sha256']) != frozen['loaded_local_python_modules']):
        raise ValueError('Complete prospective source manifest required')
    combined = sha(''.join(f'{name} {digest}\n' for name, digest in
                          sorted(frozen['source_sha256'].items())).encode())
    if combined != frozen['loaded_local_python_digest']:
        raise ValueError('Frozen source aggregate digest differs')
    entries = {}
    for name, digest in frozen['source_sha256'].items():
        relative = Path(name)
        path = (ROOT / relative).resolve()
        if relative.is_absolute() or not path.is_relative_to(ROOT) or \
                path.suffix != '.py' or relative.as_posix() != name:
            raise ValueError('Expected normalized workspace Python source path')
        raw = path.read_bytes()
        if sha(raw) != digest:
            raise ValueError(f'Frozen source changed before archiving: {name}')
        entries[name] = raw
    comparator = 'tyres/tools/compare_r1_heldout16.py'
    comparator_raw = (ROOT / comparator).read_bytes()
    if sha(comparator_raw) != frozen['comparison_tool_sha256']:
        raise ValueError('Frozen comparator changed before archiving')
    entries[comparator] = comparator_raw
    entries['prediction.json'] = prediction_raw
    archived_hashes = {name: sha(raw) for name, raw in sorted(entries.items())}
    entries['archive-sources.json'] = (json.dumps({
        'prediction_sha256': sha(prediction_raw),
        'loaded_local_python_digest': combined,
        'file_sha256': archived_hashes}, indent=2) + '\n').encode()
    with zipfile.ZipFile(out, 'x', compression=zipfile.ZIP_DEFLATED) as bundle:
        for name, raw in sorted(entries.items()):
            info = zipfile.ZipInfo(name, date_time=(2026, 12, 5, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            bundle.writestr(info, raw)
    with zipfile.ZipFile(out) as bundle:
        if bundle.testzip() is not None or any(
                sha(bundle.read(name)) != digest
                for name, digest in archived_hashes.items()):
            raise ValueError('Written source archive failed byte verification')
    result = {'schema': 1, 'kind': 'r1_prospective_prediction_source_archive',
              'prediction_sha256': sha(prediction_raw),
              'loaded_local_python_modules': frozen['loaded_local_python_modules'],
              'loaded_local_python_digest': combined,
              'archive_sha256': sha(out.read_bytes()),
              'file_sha256': archived_hashes,
              'scope': 'Exact Python bytes and comparator; the prior setup, '
                       'TGM, native helper binaries and capture remain separate inputs.'}
    manifest_path.write_text(json.dumps(result, indent=2) + '\n')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('prediction', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    result = archive(args.prediction, args.out)
    print(json.dumps({key: result[key] for key in
                      ('loaded_local_python_modules', 'archive_sha256')}))
