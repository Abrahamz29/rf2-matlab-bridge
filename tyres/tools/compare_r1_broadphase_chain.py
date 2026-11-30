"""Compare six same-call R1 broadphase rows with source query/BVH/bucket rules.

The updated tree, corrected terrain grid and current segment records are
native inputs. This does not claim independent contact or force production.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tyres.reconstruction.runtime_collision_buckets import segment_row_buckets
from tyres.reconstruction.runtime_segment_broadphase import query_segment_bvh
from tyres.reconstruction.runtime_triangle_bvh import decode_nodes
from tyres.tools.capture_r1_broadphase_chain import validate_directory
from tyres.tools.capture_r1_precontact_frame import R1_SHA
from tyres.tools.capture_rf2_qsa_snapshot import EXPECTED_SOURCE


def _f32(value: float) -> float:
    if not math.isfinite(value):
        raise ValueError('Nonfinite corrected-grid coordinate')
    result = struct.unpack('<f', struct.pack('<f', value))[0]
    if not math.isfinite(result):
        raise ValueError('Unrepresentable query coordinate')
    return result


def query_bytes(grid: tuple, row: int) -> bytes:
    if len(grid) != 49 or not 0 <= row < 6:
        raise ValueError('49 grid slots and row 0..5 required')
    first, last = grid[7 * row], grid[7 * row + 13]
    heights = tuple(_f32(point[1]) for point in grid[7 * row:7 * row + 14])
    return struct.pack('<6f', _f32(first[0]), min(heights), _f32(first[2]),
                       _f32(last[0]), max(heights), _f32(last[2]))


class SparseSegments:
    def __init__(self, values: dict[int, tuple[float, ...]]):
        self.values = values

    def __len__(self):
        return 4096

    def __getitem__(self, index):
        if index not in self.values:
            raise ValueError('Source bucket needs an uncaptured segment')
        return self.values[index]


def compare(folder: Path, tgm: Path) -> dict:
    folder, tgm = Path(folder), Path(tgm)
    before = json.loads((folder / 'before.json').read_text(encoding='utf-8'))
    manifest_raw = (folder / 'manifest.json').read_bytes()
    manifest = json.loads(manifest_raw)
    if (hashlib.sha256(tgm.read_bytes()).hexdigest() != R1_SHA or
            manifest.get('source_sha256') != EXPECTED_SOURCE or
            manifest.get('tgm_sha256') != R1_SHA or
            before.get('source_sha256') != EXPECTED_SOURCE or
            before.get('tgm_sha256') != R1_SHA or
            manifest.get('configuration', {}).get('runtime') !=
            before['runtime_contacts']['runtime']):
        raise ValueError('R1 source/TGM/capture provenance')
    rt, base = manifest['configuration']['runtime'], manifest['configuration']['base']
    observation = validate_directory(folder, runtime=rt, base=base)
    if manifest.get('observation') != observation:
        raise ValueError('Native observation manifest differs from packets')
    grid_raw = (folder / 'terrain_grid_corrected.bin').read_bytes()
    grid = tuple(struct.unpack_from('<3d', grid_raw, 392 + i * 24)
                 for i in range(49))
    tree = json.loads((folder / 'segment_bvh-ranges.json').read_text(encoding='utf-8'))
    tree_raw = (folder / 'segment_bvh.bin').read_bytes()
    node_count = tree['node_count']
    nodes = decode_nodes(tree_raw[40:40 + node_count * 32], node_count)
    spacing = struct.unpack_from('<d', tree_raw, len(tree_raw) - 8)[0]
    rows = []
    for i in range(6):
        query = json.loads((folder / f'broadphase_query_{i}-ranges.json').read_text(encoding='utf-8'))
        query_raw = (folder / f'broadphase_query_{i}.bin').read_bytes()
        buckets = json.loads((folder / f'broadphase_buckets_{i}-ranges.json').read_text(encoding='utf-8'))
        buckets_raw = (folder / f'broadphase_buckets_{i}.bin').read_bytes()
        n = query['index_count']
        native_query = query_raw[:24]
        source_query = query_bytes(grid, i)
        bounds = struct.unpack('<6f', source_query)
        native_ids = struct.unpack_from(f'<{n}I', query_raw, 32)
        source_ids = query_segment_bvh(nodes, bounds[0], bounds[2], bounds[3], bounds[5])['segment_indices']
        references = {}
        for row in query['ranges'][2 + bool(n):]:
            index = int(row['label'].removeprefix('referenced segment '))
            references[index] = struct.unpack_from('<6d', query_raw, row['offset'])
        source_buckets = segment_row_buckets(
            SparseSegments(references), native_ids,
            row_origin_z=struct.unpack_from('<d', query_raw, 24)[0],
            inverse_spacing=spacing,
        )
        native_buckets = tuple(tuple(struct.unpack_from(
            f'<{row["size"] // 4}I', buckets_raw, row['offset']))
            if (row := next((r for r in buckets['ranges'][2:]
                             if r['label'] == f'ordered bucket {j}'), None)) else ()
            for j in range(6))
        rows.append(dict(row=i, native_query_hex=native_query.hex(),
                         source_query_hex=source_query.hex(),
                         query_exact=native_query == source_query,
                         native_indices=list(native_ids), source_indices=list(source_ids),
                         indices_exact=tuple(native_ids) == tuple(source_ids),
                         native_buckets=[list(values) for values in native_buckets],
                         source_buckets_given_native_indices=[list(values) for values in source_buckets],
                         buckets_exact_given_native_indices=native_buckets == source_buckets))
    return dict(status='exact' if all(row['query_exact'] and row['indices_exact'] and
                                      row['buckets_exact_given_native_indices'] for row in rows)
                else 'different',
                manifest_sha256=hashlib.sha256(manifest_raw).hexdigest(),
                tgm_sha256=R1_SHA, source_sha256=EXPECTED_SOURCE,
                nonempty_rows=sum(bool(row['native_indices']) for row in rows), rows=rows,
                scope='Same-call source row query, BVH traversal and buckets from native corrected grid, updated BVH and referenced segments; no upstream terrain or contact-force replay')


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('tgm', type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    result = compare(args.folder, args.tgm)
    if args.out:
        if args.out.exists():
            parser.error('Fresh output required')
        args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    print(json.dumps(dict(status=result['status'], nonempty_rows=result['nonempty_rows'])))


if __name__ == '__main__':
    main()
