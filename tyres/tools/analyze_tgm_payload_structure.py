"""Describe raw TGM payloads; statistical candidates are not semantic records."""
import argparse
import hashlib
import json
import math
import struct
from collections import Counter
from pathlib import Path
from tgm_lookup_extract import parse_sections, split_assignment, decode_lookup_v2, decode_lookup_data, decode_star85


def streams(path):
    sections = parse_sections(path.read_text(encoding='utf-8', errors='replace'))
    out = {}
    for name, decoder in [('LookupV2', decode_lookup_v2), ('LookupData', decode_lookup_data)]:
        if name in sections:
            out[name] = decoder(sections[name])['payload']
    for key in ['R', 'D']:
        encoded = ''.join(value for line in sections.get('PatchV1', []) for field, value in [split_assignment(line)] if field == key)
        if encoded:
            out['PatchV1.' + key] = decode_star85(encoded)
    return out


def swapped_word_doubles(payload):
    """Candidate: low 32-bit word first, each word stored big-endian."""
    if len(payload) % 8:
        raise ValueError('Incomplete double')
    return [struct.unpack('>d', payload[i+4:i+8] + payload[i:i+4])[0]
            for i in range(0, len(payload), 8)]


def describe(payload):
    if len(payload) % 4:
        raise ValueError('Incomplete word')
    words = [x[0] for x in struct.iter_unpack('>I', payload)]
    counts = Counter(words)
    floats = {}
    for order in ['>', '<']:
        values = [x[0] for x in struct.iter_unpack(order + 'f', payload)]
        finite = [x for x in values if math.isfinite(x)]
        floats['big' if order == '>' else 'little'] = {
            'finite': len(finite), 'nonfinite': len(values)-len(finite),
            'nonzero_subnormal': sum(0 < abs(x) < 2**-126 for x in finite),
            'abs_above_1e20': sum(abs(x) > 1e20 for x in finite),
        }
    # Equality at selected lags is an exploratory statistic, not a record boundary.
    candidates = []
    for width in [4, 8, 16, 32, 64, 128, 352, 728]:
        if len(words) < width*2:
            continue
        equal = sum(a == b for a,b in zip(words, words[width:]))
        candidates.append({'lag_words': width, 'equal_pairs': equal, 'compared_pairs': len(words)-width})
    doubles = swapped_word_doubles(payload) if len(payload) % 8 == 0 else []
    double_view = {
        'interpretation': 'hypothesis: low-word-first float64, BE bytes within words',
        'count': len(doubles), 'nonfinite': sum(not math.isfinite(v) for v in doubles),
        'abs_above_1e100': sum(abs(v) > 1e100 for v in doubles),
        'nonzero_abs_below_1e100_inverse': sum(0 < abs(v) < 1e-100 for v in doubles),
        'prefix': [{'byte_offset': i*8, 'word_index': i*2, 'value': v if math.isfinite(v) else None}
                   for i,v in enumerate(doubles[:32])],
    }
    return {'double_word_swap_hypothesis': double_view, 'bytes': len(payload), 'words': len(words), 'sha256': hashlib.sha256(payload).hexdigest(),
            'zero_words': counts[0], 'unique_words': len(counts), 'float_interpretations': floats,
            'most_common_words': [{'hex': f'{w:08x}', 'count': n} for w,n in counts.most_common(12)],
            'prefix': [{'word_index': i, 'byte_offset': i*4, 'hex': f'{w:08x}'} for i,w in enumerate(words[:32])],
            'lag_hypotheses': candidates}


def compare(left, right):
    size = min(len(left), len(right))
    changed = [i for i in range(size//4) if left[4*i:4*i+4] != right[4*i:4*i+4]]
    return {'left_bytes': len(left), 'right_bytes': len(right), 'compared_words': size//4,
            'changed_word_count': len(changed), 'changed_word_indices': changed,
            'unpaired_left_bytes': len(left)-size, 'unpaired_right_bytes': len(right)-size}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('paths', nargs='+', type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    report = {'schema_version': 1, 'interpretation': 'Raw observations; lag and float views are hypotheses, not physical field identities.', 'files': [], 'comparisons': []}
    all_streams = []
    for path in args.paths:
        decoded = streams(path)
        all_streams.append(decoded)
        report['files'].append({'path': str(path.resolve()), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'streams': {key: describe(value) for key,value in decoded.items()}})
    for i in range(len(args.paths)):
        for j in range(i+1,len(args.paths)):
            for key in all_streams[i].keys() & all_streams[j].keys():
                report['comparisons'].append({'left_file_index': i, 'right_file_index': j, 'stream': key, **compare(all_streams[i][key],all_streams[j][key])})
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
