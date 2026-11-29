"""Hash-bound plane consistency only; does not reconstruct aab010 candidates."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from capture_late_triangle import validate_directory, EXPECTED_SOURCE
from tyres.reconstruction.triangle_plane_consistency import candidate_plane_checks


def analyze(directory):
    directory = Path(directory)
    manifest = json.loads((directory / 'manifest.json').read_text())
    before = json.loads((directory / 'before.json').read_text())
    if manifest['source_sha256'] != EXPECTED_SOURCE or before['source_sha256'] != EXPECTED_SOURCE:
        raise ValueError('Source identity mismatch')
    if manifest['tgm_sha256'] != before['tgm_sha256']:
        raise ValueError('TGM identity mismatch')
    observation = json.loads(json.dumps(validate_directory(directory, manifest['configuration']['runtime'])))
    if observation != manifest['observation'] or observation != json.loads((directory / 'observation.json').read_text()):
        raise ValueError('Fresh raw decoding differs from stored observation')
    if observation['result'] != 'nonempty_triangle':
        raise ValueError('Nonempty triangle required for this analysis')
    inp, out = observation['epochs']
    checks = candidate_plane_checks(inp['vertices'], out['candidates'])
    return dict(capture=str(directory), source_sha256=EXPECTED_SOURCE,
                tgm_sha256=manifest['tgm_sha256'],
                files_sha256={name: hashlib.sha256((directory/name).read_bytes()).hexdigest()
                              for name in ('manifest.json','observation.json','triangle_input.bin','triangle_output.bin')},
                candidate_count=len(checks['rows']),
                exact_reverse_winding_normal_count=sum(r['exact_reverse_winding_normal'] for r in checks['rows']),
                max_abs_plane_residual=max(abs(r['plane_residual']) for r in checks['rows']),
                depth_range=[min(c['depth'] for c in out['candidates']), max(c['depth'] for c in out['candidates'])],
                checks=checks,
                missing_inputs=['runtime+de8 collision-geometry structure',
                                'segment endpoints and their mapping to returned pool indices',
                                'aab010 traversal/admission and winding algorithm'],
                limitation='No independently reconstructed depth, point or candidate membership; normals consistent with one explicit geometric winding only')


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('directory',type=Path)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    result=analyze(args.directory)
    with args.out.open('x') as stream:
        json.dump(result,stream,indent=2)
        stream.write('\n')
