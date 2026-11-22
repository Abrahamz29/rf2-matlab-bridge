"""Read-only PE ASCII anchor inventory; no instruction or behavior inference."""
import argparse
import hashlib
import json
import math
import re
import struct
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


def inspect(path):
    data = path.read_bytes()
    if data[:2] != b'MZ':
        raise ValueError('Expected DOS/PE header')
    pe = struct.unpack_from('<I', data, 60)[0]
    if data[pe:pe+4] != b'PE\0\0':
        raise ValueError('Expected PE signature')
    count = struct.unpack_from('<H', data, pe+6)[0]
    optional_size = struct.unpack_from('<H', data, pe+20)[0]
    if struct.unpack_from('<H', data, pe+24)[0] != 0x20b:
        raise ValueError('Only PE32+ supported')
    base = struct.unpack_from('<Q', data, pe+48)[0]
    sections = []
    for index in range(count):
        offset = pe+24+optional_size+40*index
        name = data[offset:offset+8].rstrip(b'\0').decode('ascii')
        _, rva, rawsize, raw = struct.unpack_from('<IIII', data, offset+8)
        section_bytes = data[raw:raw+rawsize]
        entropy = -sum((n/len(section_bytes))*math.log2(n/len(section_bytes))
                       for n in Counter(section_bytes).values()) if section_bytes else 0.0
        sections.append(dict(name=name, rva=rva, raw=raw, rawsize=rawsize,
                             entropy_bits_per_byte=entropy))
    keys = ('LookupV2','PatchV1','QuasiStaticAnalysis','DeflectionStepSize',
            'RotationSquared','CarcassTemperature','GaugePressure')
    hits = []
    for match in re.finditer(rb'[\x20-\x7e]{4,}', data):
        value = match.group().decode('ascii')
        if not any(key.lower() in value.lower() for key in keys):
            continue
        section = next((s for s in sections if s['raw'] <= match.start() < s['raw']+s['rawsize']), None)
        rva = match.start()-section['raw']+section['rva'] if section else None
        hits.append(dict(text=value, file_offset=hex(match.start()),
                         section=section['name'] if section else None,
                         rva=hex(rva) if rva is not None else None,
                         va=hex(base+rva) if rva is not None else None))
    return dict(source=str(path.resolve()), sha256=hashlib.sha256(data).hexdigest(),
                date=datetime.now(timezone.utc).date().isoformat(),
                method='ASCII byte scan and PE section mapping; strings do not establish function behavior',
                image_base=hex(base), sections=sections, hits=hits)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.resolve() == args.binary.resolve():
        parser.error('Output must not overwrite the binary input')
    result = inspect(args.binary)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(f"Found {len(result['hits'])} anchors; SHA256 {result['sha256']}")
