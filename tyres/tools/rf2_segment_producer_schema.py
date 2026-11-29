"""Strict offline decoder for one bounded 98f150 input/output pair."""
import hashlib
import math
import struct

from capture_runtime_force_phase import EpochMemory

INPUT_LAYOUT = (
    ('seven Runtime52 float32 profiles', 112),
    ('predicted frame position', 24),
    ('predicted frame orientation', 72),
    ('runtime710 depth', 8),
    ('fifth argument', 8),
    ('72 angle pairs in 432-double table', 3456),
    ('df8 and e00 pointers', 16),
    ('e00 uint16 permutation', 1008),
)
OUTPUT_LAYOUT = (('504 six-double df8 segments', 504 * 48),
                 ('df8 and e00 pointers', 16))


def _memory(metadata, raw, phase, layout):
    if metadata.get('phase') != phase or hashlib.sha256(raw).hexdigest() != metadata.get('sha256'):
        raise ValueError('Epoch phase/hash mismatch')
    if len(raw) != sum(size for _, size in layout) or metadata.get('total_bytes') != len(raw):
        raise ValueError('Epoch exact byte budget mismatch')
    ranges = metadata.get('ranges')
    if not isinstance(ranges, list) or len(ranges) != len(layout):
        raise ValueError('Epoch range count mismatch')
    offset = 0
    for row, (name, size) in zip(ranges, layout):
        if row.get('label') != name or row.get('size') != size or row.get('offset') != offset:
            raise ValueError('Epoch range layout mismatch')
        offset += size
    return EpochMemory(metadata, raw)


def decode_pair(input_meta, input_raw, output_meta, output_raw, *, runtime, base):
    """Decode explicitly captured ranges; reject cross-invocation substitution."""
    if any(m.get('runtime') != runtime for m in (input_meta, output_meta)):
        raise ValueError('Runtime identity mismatch')
    if tuple(input_meta.get(k) for k in ('thread', 'frame', 'stack')) != tuple(output_meta.get(k) for k in ('thread', 'frame', 'stack')):
        raise ValueError('Thread/frame/stack identity mismatch')
    if type(input_meta.get('thread')) is not int or input_meta['thread'] <= 0:
        raise ValueError('Invalid thread')
    if not isinstance(input_meta.get('stack'), str) or not isinstance(input_meta.get('frame'), str):
        raise ValueError('Missing predicted frame stack-object identity')
    r, f, s, b = (int(runtime, 16), int(input_meta['frame'], 16),
                  int(input_meta['stack'], 16), int(base, 16))
    if f != s + 0x2b8 or s < 0x10000:
        raise ValueError('Predicted frame stack-object address')
    mi = _memory(input_meta, input_raw, 'producer_input', INPUT_LAYOUT)
    mo = _memory(output_meta, output_raw, 'producer_output', OUTPUT_LAYOUT)
    reused = output_meta.get('fifth_argument_stack_reused')
    reused_byte = output_meta.get('first_reused_byte')
    if (type(reused) is not bool or type(reused_byte) is not int or
            (reused and not 0 <= reused_byte < 8) or
            (not reused and reused_byte != -1)):
        raise ValueError('Fifth-argument stack-reuse metadata')
    table = b + 0x1645b50
    header = r + 0xdf8
    addresses = (r + 0x1080, f + 0x40, f + 0x90, r + 0x710,
                 s + 0x5350, table, header)
    for row, address in zip(input_meta['ranges'][:7], addresses):
        if int(row['address'], 16) != address:
            raise ValueError('Input address provenance')
    segment_ptr, map_ptr = struct.unpack('<2Q', mi.read(header, 16, 'container pointers'))
    if (segment_ptr < 0x10000 or segment_ptr % 8 or segment_ptr + 504 * 48 >= 0x800000000000 or
            map_ptr < 0x10000 or map_ptr % 2 or map_ptr + 1008 >= 0x800000000000):
        raise ValueError('Segment/map pointer bounds')
    if int(input_meta['ranges'][7]['address'], 16) != map_ptr:
        raise ValueError('Input map pointer provenance')
    if [int(v['address'], 16) for v in output_meta['ranges']] != [segment_ptr, header]:
        raise ValueError('Output address provenance')
    if mo.read(header, 16, 'stable container') != mi.read(header, 16, 'input container'):
        raise ValueError('Container pointers changed')
    profiles = tuple(struct.unpack_from('<4f', mi.read(r + 0x1080, 112, 'profiles'), j * 16)
                     for j in range(7))
    position = struct.unpack('<3d', mi.read(f + 0x40, 24, 'position'))
    orientation = struct.unpack('<9d', mi.read(f + 0x90, 72, 'orientation'))
    depth = struct.unpack('<d', mi.read(r + 0x710, 8, 'runtime710'))[0]
    extension = struct.unpack('<d', mi.read(s + 0x5350, 8, 'fifth argument'))[0]
    all_angles = struct.unpack('<432d', mi.read(table, 3456, 'angle table'))
    angle_pairs = tuple((all_angles[(j // 9) * 54 + (j % 9) * 6],
                         all_angles[(j // 9) * 54 + (j % 9) * 6 + 1]) for j in range(72))
    mapping = struct.unpack('<504H', mi.read(map_ptr, 1008, 'e00 mapping'))
    if set(mapping) != set(range(504)):
        raise ValueError('Incomplete e00 permutation')
    values = (*[v for p in profiles for v in p], *position, *orientation, depth, extension,
              *[v for pair in angle_pairs for v in pair])
    if not all(map(math.isfinite, values)):
        raise ValueError('Nonfinite producer input')
    if any(abs(x) > 1e6 for x in position) or any(abs(x) > 2. for x in orientation):
        raise ValueError('Implausible predicted frame coordinate/basis')
    rows = (orientation[:3], orientation[3:6], orientation[6:9])
    if any(not 0.5 <= sum(x*x for x in row) <= 1.5 for row in rows):
        raise ValueError('Implausible predicted frame basis norm')
    if any(abs(sum(x*y for x,y in zip(rows[i],rows[j]))) > 0.25
           for i,j in ((0,1),(0,2),(1,2))):
        raise ValueError('Implausible predicted frame orthogonality')
    segment_raw = mo.read(segment_ptr, 504 * 48, '504 segments')
    segments = tuple((struct.unpack_from('<3d', segment_raw, j * 48),
                      struct.unpack_from('<3d', segment_raw, j * 48 + 24)) for j in range(504))
    if not all(math.isfinite(x) for row in segments for xyz in row for x in xyz):
        raise ValueError('Nonfinite native segment')
    return dict(profiles=profiles, position=position, orientation=orientation,
                angle_pairs=angle_pairs, depth=depth, extension=extension,
                mapping=mapping, segments=segments,
                fifth_argument_stack_reused=reused,
                first_reused_byte=reused_byte,
                input_sha256=input_meta['sha256'], output_sha256=output_meta['sha256'])
