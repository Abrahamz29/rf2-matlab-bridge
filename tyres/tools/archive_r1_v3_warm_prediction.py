"""Archive and byte-verify a prospective warm V3 source prediction."""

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
    raw_prediction = Path(prediction).read_bytes()
    frozen = json.loads(raw_prediction)
    if (frozen.get('status') !=
            'prospective_source_prediction_before_warm256_native' or
            frozen.get('steps') != 256 or
            frozen.get('native_capture_setup_read') is not False or
            frozen.get('native_step_outputs_read') is not False or
            len(frozen['source_sha256']) != frozen['source_module_count'] or
            frozen['source_module_count'] < 107):
        raise ValueError('Complete prospective 256-step source manifest required')
    combined = sha(''.join(f'{name} {digest}\n' for name, digest in
                          sorted(frozen['source_sha256'].items())).encode())
    if combined != frozen['loaded_local_python_digest']:
        raise ValueError('Source aggregate digest mismatch')
    entries = {'prediction.json': raw_prediction}
    for name, digest in frozen['source_sha256'].items():
        relative = Path(name)
        path = (ROOT / relative).resolve()
        if relative.is_absolute() or not path.is_relative_to(ROOT) or \
                path.suffix != '.py' or relative.as_posix() != name:
            raise ValueError('Expected normalized local Python path')
        content = path.read_bytes()
        if sha(content) != digest:
            raise ValueError(f'Bound source changed: {name}')
        entries[name] = content
    comparator = 'tyres/tools/compare_r1_engine_v3_native16.py'
    if sha(entries[comparator]) != frozen['comparison_tool_sha256']:
        raise ValueError('Bound comparator digest mismatch')
    for name, digest in frozen['ancillary_sha256'].items():
        if sha((ROOT / name).read_bytes()) != digest:
            raise ValueError(f'Bound ancillary resource changed: {name}')
    hashes = {name: sha(content) for name, content in entries.items()}
    entries['archive-sources.json'] = (json.dumps(dict(
        prediction_sha256=sha(raw_prediction),
        loaded_local_python_digest=combined, file_sha256=hashes,
        ancillary_sha256=frozen['ancillary_sha256']), indent=2) + '\n').encode()
    with zipfile.ZipFile(out, 'x', compression=zipfile.ZIP_DEFLATED) as bundle:
        for name, content in sorted(entries.items()):
            info = zipfile.ZipInfo(name, date_time=(2026, 12, 5, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            bundle.writestr(info, content)
    with zipfile.ZipFile(out) as bundle:
        if bundle.testzip() is not None or any(
                sha(bundle.read(name)) != digest for name, digest in hashes.items()):
            raise ValueError('Written archive failed byte verification')
    result = dict(status='archived_and_reread_verified',
                  prediction_sha256=sha(raw_prediction),
                  archive_sha256=sha(out.read_bytes()),
                  source_module_count=frozen['source_module_count'],
                  loaded_local_python_digest=combined,
                  ancillary_sha256=frozen['ancillary_sha256'],
                  file_sha256=hashes)
    manifest_path.write_text(json.dumps(result, indent=2) + '\n')
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('prediction', type=Path)
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    print(json.dumps({key: value for key, value in
                      archive(a.prediction, a.out).items()
                      if key in ('archive_sha256', 'prediction_sha256',
                                 'source_module_count')}))
