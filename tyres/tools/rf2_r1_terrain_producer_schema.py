"""Fresh raw-packet validation for the bounded R1 aac590 call boundary."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import struct


def _address(value):
    if not isinstance(value, str) or not value.startswith('0x'):
        raise ValueError('Hex pointer required')
    number = int(value, 16)
    if not 0x10000 <= number < 0x800000000000:
        raise ValueError('Pointer outside canonical user range')
    return number


def _phase(directory: Path, name: str, limit: int):
    meta = json.loads((directory / (name + '-ranges.json')).read_text(encoding='utf-8'))
    raw = (directory / (name + '.bin')).read_bytes()
    if (meta.get('kind') != 'snapshot' or meta.get('phase') != name or
            meta.get('total_bytes') != len(raw) or len(raw) > limit or
            hashlib.sha256(raw).hexdigest() != meta.get('sha256')):
        raise ValueError('Phase identity/hash/size')
    cursor = 0
    ranges = meta.get('ranges')
    if not isinstance(ranges, list):
        raise ValueError('Missing ranges')
    for row in ranges:
        size = row.get('size')
        if (type(size) is not int or not 0 < size <= 262144 or
                row.get('offset') != cursor or _address(row.get('address')) + size >= 0x800000000000):
            raise ValueError('Range size/address/order')
        cursor += size
    if cursor != len(raw):
        raise ValueError('Range coverage')
    return meta, raw


def _expect(rows, index, label, size, address):
    row = rows[index]
    if (row['label'] != label or row['size'] != size or
            _address(row['address']) != address):
        raise ValueError('Range label/length/provenance')


def validate_directory(directory, *, runtime):
    directory = Path(directory)
    begin, in_raw = _phase(directory, 'terrain_input', 430000)
    end, out_raw = _phase(directory, 'terrain_output', 50000)
    complete = json.loads((directory / 'completion.json').read_text(encoding='utf-8'))
    if (begin.get('runtime') != runtime or end.get('runtime') != runtime or
            type(begin.get('thread')) is not int or begin['thread'] != end.get('thread') or
            begin.get('frame') != end.get('frame') or begin.get('terrain') != end.get('terrain') or
            begin.get('image_base') != end.get('image_base') or
            begin.get('caller_r9') != end.get('caller_r9') or
            begin.get('resolution') != 7):
        raise ValueError('Cross-phase invocation identity')
    rt, frame, terrain = map(_address, (runtime, begin['frame'], begin['terrain']))
    image_base = _address(begin.get('image_base'))
    caller_r9 = int(begin.get('caller_r9'), 16)
    stack = _address(begin.get('stack'))
    xmm = begin.get('xmm3_low64')
    if not isinstance(xmm, str) or len(xmm) != 16 or any(c not in '0123456789abcdef' for c in xmm):
        raise ValueError('XMM3 scalar bytes')
    nodes, primitives, vertices = (begin.get(k) for k in ('nodes', 'primitives', 'vertices'))
    if (any(type(x) is not int for x in (nodes, primitives, vertices)) or
            not 1 <= nodes <= 2048 or not 1 <= primitives <= 4096 or
            not 3 <= vertices <= 4096 or len(in_raw) != 1816 + 32*nodes + 24*primitives + 64*vertices or
            len(begin['ranges']) != 8):
        raise ValueError('Input layout')
    node_base = _address(begin.get('nodeBase'))
    primitive_base = _address(begin.get('primitiveBase'))
    vertex_base = _address(begin.get('vertexBase'))
    if (begin.get('owner_mode') not in ('global-fallback', 'supplied') or
            (begin['owner_mode'] == 'global-fallback' and
             (caller_r9 != 0 or terrain != image_base + 0x4d3d8a0)) or
            (begin['owner_mode'] == 'supplied' and caller_r9 != terrain) or
            struct.unpack_from('<Q', in_raw, 0x68)[0] != node_base or
            struct.unpack_from('<I', in_raw, 0x70)[0] != nodes or
            struct.unpack_from('<Q', in_raw, 0x80)[0] != primitive_base or
            struct.unpack_from('<I', in_raw, 0x88)[0] != primitives or
            struct.unpack_from('<I', in_raw, 0x8c)[0] != vertices or
            struct.unpack_from('<Q', in_raw, 0x98)[0] != vertex_base):
        raise ValueError('Terrain owner/allocation header')
    for i, (label, size, addr) in enumerate((
            ('terrain header', 168, terrain), ('query', 64, stack + 0x40),
            ('sample pointer grid', 392, frame + 0xf0),
            ('sample position grid', 1176, frame + 0x410),
            ('triangle vector header', 16, rt + 0xda0),
            ('terrain BVH nodes', 32*nodes, node_base),
            ('terrain primitives', 24*primitives, primitive_base),
            ('terrain vertices', 64*vertices, vertex_base))):
        _expect(begin['ranges'], i, label, size, addr)
    pre_begin, pre_end = struct.unpack_from('<2Q', in_raw, 1800)
    if pre_begin != pre_end or (pre_begin != 0 and pre_begin < 0x10000):
        raise ValueError('Unreset triangle vector')
    if vertex_base != _address(end.get('vertex_base')):
        raise ValueError('Terrain vertex-base provenance')
    count = end.get('triangle_count')
    if (type(count) is not int or not 0 <= count <= 512 or
            len(out_raw) != 16 + 92 * count or len(end['ranges']) != 1 + (1 if count else 0) + 4*count or
            complete.get('kind') != 'complete' or complete.get('triangles') != count or
            complete.get('consumed') != count):
        raise ValueError('Output count/completion')
    out_begin, out_end = struct.unpack_from('<2Q', out_raw, 0)
    # A fresh runtime may allocate the vector during this call. In that case
    # its entry header is (0, 0), while the return header points to storage.
    if (out_begin < 0x10000 or
            (pre_begin != 0 and out_begin != pre_begin) or
            out_end != out_begin + count*8):
        raise ValueError('Output vector bounds')
    _expect(end['ranges'], 0, 'triangle vector header', 16, rt + 0xda0)
    rows = end.get('vertex_indices')
    pointers = end.get('primitives')
    if (not isinstance(rows, list) or len(rows) != count or
            not isinstance(pointers, list) or len(pointers) != count):
        raise ValueError('Primitive metadata')
    offset = 16
    if count:
        _expect(end['ranges'], 1, 'triangle pointers', count*8, out_begin)
        pointer_words = struct.unpack_from('<' + str(count) + 'Q', out_raw, offset)
        offset += count*8
    else:
        pointer_words = ()
    for i in range(count):
        p = _address(pointers[i])
        if p != pointer_words[i]:
            raise ValueError('Triangle pointer mismatch')
        base_index = 2 + 4*i
        _expect(end['ranges'], base_index, 'triangle indices ' + str(i), 12, p)
        decoded = struct.unpack_from('<3I', out_raw, offset)
        if (rows[i] != list(decoded) or any(v >= vertices for v in decoded)):
            raise ValueError('Triangle indices')
        offset += 12
        for j, index in enumerate(decoded):
            _expect(end['ranges'], base_index+j+1, 'triangle vertex ' + str(i) + '.' + str(j),
                    24, vertex_base + index*64 + 24)
            xyz = struct.unpack_from('<3d', out_raw, offset)
            if not all(map(math.isfinite, xyz)):
                raise ValueError('Nonfinite terrain vertex')
            offset += 24
    if offset != len(out_raw):
        raise ValueError('Unconsumed output bytes')
    return dict(status='captured', triangle_count=count, consumed=count,
                thread=begin['thread'], frame=begin['frame'], runtime=runtime,
                terrain=begin['terrain'], source='aac590 entry/return in one 98f150 invocation',
                raw_sha256={name: meta['sha256'] for name, meta in
                            (('terrain_input', begin), ('terrain_output', end))},
                limitations=['Captured populated terrain arrays are external inputs, not generated from TGM',
                             'Native triangle list is an oracle, not source-produced'])
