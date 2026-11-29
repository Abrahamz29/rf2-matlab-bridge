"""Freshly decode and compare all 504 captured df8 segments bitwise."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'reconstruction'))
from runtime_segment_producer import produce_segments
from rf2_segment_producer_schema import decode_pair
from capture_rf2_qsa_snapshot import EXPECTED_SOURCE


def compare(directory, tgm):
    directory, tgm = Path(directory), Path(tgm)
    def read(name): return json.loads((directory / name).read_text(encoding='utf-8'))
    before, manifest, completion = (read(name) for name in
                                    ('before.json', 'manifest.json', 'completion.json'))
    if (before['source_sha256'] != EXPECTED_SOURCE or
            manifest['source_sha256'] != EXPECTED_SOURCE or
            not tgm.is_file() or
            hashlib.sha256(tgm.read_bytes()).hexdigest() != before['tgm_sha256']):
        raise ValueError('Executable/TGM identity mismatch')
    if manifest['tgm_sha256'] != before['tgm_sha256']:
        raise ValueError('TGM manifest identity mismatch')
    config = manifest['configuration']
    runtime, base = before['runtime_contacts']['runtime'], before['loaded_image_base']
    if config['runtime'] != runtime or config['base'] != base:
        raise ValueError('Runtime/image base mismatch')
    mi, mo = (read(name + '-ranges.json') for name in ('producer_input', 'producer_output'))
    bi, bo = ((directory / (name + '.bin')).read_bytes() for name in
              ('producer_input', 'producer_output'))
    decoded = decode_pair(mi, bi, mo, bo, runtime=runtime, base=base)
    if (completion.get('kind') != 'complete' or completion.get('runtime') != runtime or
            completion.get('thread') != mi['thread'] or completion.get('frame') != mi['frame'] or
            completion.get('stack') != mi['stack']):
        raise ValueError('Completion identity mismatch')
    if manifest['raw_sha256'] != {'producer_input': decoded['input_sha256'],
                                  'producer_output': decoded['output_sha256']}:
        raise ValueError('Manifest raw hash mismatch')
    predicted = produce_segments(decoded['profiles'], decoded['position'],
                                 decoded['orientation'], decoded['angle_pairs'],
                                 decoded['depth'], decoded['extension'], decoded['mapping'])
    first = None
    exact = 0
    for slot, (p, n) in enumerate(zip(predicted, decoded['segments'])):
        for endpoint, (pv, nv) in enumerate(zip(p, n)):
            for axis, (a, b) in enumerate(zip(pv, nv)):
                ab, bb = struct.pack('<d', a), struct.pack('<d', b)
                if ab == bb:
                    exact += 1
                elif first is None:
                    first = dict(slot=slot, endpoint=('start', 'end')[endpoint], axis='xyz'[axis],
                                 predicted=a, native=b, difference=a-b,
                                 predicted_bits=ab.hex(), native_bits=bb.hex())
    return dict(status='exact' if first is None else 'divergent', segment_count=504,
                exact_fields=exact, compared_fields=3024, first_divergence=first,
                fifth_argument_stack_reused=decoded['fifth_argument_stack_reused'],
                first_reused_byte=decoded['first_reused_byte'],
                source_sha256=EXPECTED_SOURCE, tgm_sha256=before['tgm_sha256'],
                raw_sha256=manifest['raw_sha256'],
                limitation='One prepared 98f150 invocation; upstream profiles/frame/angles/map remain captured inputs')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture_dir', type=Path)
    parser.add_argument('--tgm', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise ValueError('Fresh report path required')
    result = compare(args.capture_dir, args.tgm)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    print(json.dumps({k: result[k] for k in ('status', 'exact_fields', 'compared_fields', 'first_divergence')}))
