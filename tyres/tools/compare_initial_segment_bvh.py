"""Compare source-only initial BVH builder with one same-load native packet."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tyres.reconstruction.runtime_initial_bvh import (
    build_initial_bvh, node_bytes, reordered_bytes,
)


def _range(meta, raw, label):
    found = [item for item in meta['ranges'] if item['label'] == label]
    if len(found) != 1:
        raise ValueError('Missing or duplicate packet range '+label)
    item = found[0]
    return raw[item['offset']:item['offset']+item['size']]


def _read_phase(folder, phase):
    raw = (folder / f'{phase}.bin').read_bytes()
    meta = json.loads((folder / f'{phase}-ranges.json').read_text(encoding='utf-8'))
    if hashlib.sha256(raw).hexdigest() != meta['sha256'] or len(raw) != meta['total_bytes']:
        raise ValueError('Native packet digest/size mismatch')
    return meta, raw


def _compare_words(expected, native, width, limit=8):
    if len(expected) != len(native) or len(native) % width:
        raise ValueError('Mismatched word-array length')
    errors = [i for i in range(len(native)//width)
              if expected[i*width:(i+1)*width] != native[i*width:(i+1)*width]]
    return dict(exact_words=len(native)//width-len(errors), words=len(native)//width,
                first_mismatch_indices=errors[:limit])


def compare(folder):
    folder = Path(folder)
    me, re = _read_phase(folder, 'entry')
    mr, rr = _read_phase(folder, 'return')
    if (me['runtime'], me['container'], me['thread'], me['return_address']) != (
            mr['runtime'], mr['container'], mr['thread'], mr['return_address']):
        raise ValueError('Native entry and return identity differs')
    initial = _range(me, re, 'initial_segments')
    native_nodes = _range(mr, rr, 'node_allocation')
    native_segments = _range(mr, rr, 'reordered_segments')
    native_map0 = _range(mr, rr, 'return_map0')
    native_map1 = _range(mr, rr, 'return_map1')
    if len(initial) != 504*48 or len(native_segments) != len(initial) or len(native_map0) != 1008 or len(native_map1) != 1008:
        raise ValueError('Unexpected native array shape')
    result = build_initial_bvh(initial)
    predicted_nodes = node_bytes(result['nodes'])
    predicted_segments = reordered_bytes(initial, result['slot_to_source'])
    predicted_map0 = struct.pack('<504H', *result['source_to_slot'])
    predicted_map1 = struct.pack('<504H', *result['slot_to_source'])
    node_count = len(native_nodes)//32
    if len(native_nodes) % 32 or len(predicted_nodes) != len(native_nodes):
        raise ValueError('Candidate/native node capacity differs')
    native_fields = tuple(struct.unpack_from('<6fII', native_nodes, i*32) for i in range(node_count))
    topology = dict(leaf_count=sum(node.leaf_count != 0 for node in result['nodes']),
                    native_leaf_count=sum(field[6] != 0 for field in native_fields),
                    exact_leaf_and_tail=sum((node.leaf_count, node.tail_word) == field[6:8]
                                            for node, field in zip(result['nodes'], native_fields)),
                    nodes=node_count)
    return dict(identity=dict(entry_sha256=me['sha256'], return_sha256=mr['sha256']),
                topology=topology,
                comparisons=dict(nodes=_compare_words(predicted_nodes, native_nodes, 4),
                                 segments=_compare_words(predicted_segments, native_segments, 48),
                                 source_to_slot=_compare_words(predicted_map0, native_map0, 2),
                                 slot_to_source=_compare_words(predicted_map1, native_map1, 2)),
                first_decisions=result['decisions'][:8],
                limitations=['One exact stock-R1 initial build; other tyres and degenerate/tie cases are untested',
                             'This builder comparison uses native-captured initial segments; the separate R1 TGM-to-segments replay is documented in r1-initial-segments-source-parity-20261130.md'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    if args.out.exists():
        parser.error('Fresh output file required')
    result = compare(args.capture)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False)+'\n', encoding='utf-8')
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
