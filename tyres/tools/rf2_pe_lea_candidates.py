"""Find RIP LEA byte candidates and PE runtime-function ranges, not decoded xrefs."""
import argparse
import json
import struct
from pathlib import Path
from rf2_binary_anchors import inspect


def candidates(path):
    inventory = inspect(path)
    data = path.read_bytes()
    targets = {int(h['rva'], 16): h['text'] for h in inventory['hits']}
    base = int(inventory['image_base'], 16)
    ranges = []
    for section in inventory['sections']:
        if section['name'] == '.pdata':
            for offset in range(section['raw'], section['raw']+section['rawsize']-11, 12):
                begin, end, unwind = struct.unpack_from('<III', data, offset)
                if 0 < begin < end:
                    ranges.append((begin, end, unwind))
    hits = []
    for section in inventory['sections']:
        if section['name'] != '.text':
            continue
        for offset in range(section['raw'], section['raw']+section['rawsize']-6):
            if data[offset] not in (0x48, 0x4c) or data[offset+1] != 0x8d or data[offset+2] & 0xc7 != 5:
                continue
            rva = offset-section['raw']+section['rva']
            target = rva+7+struct.unpack_from('<i', data, offset+3)[0]
            if target not in targets:
                continue
            owners = [dict(begin_va=hex(base+b), end_va=hex(base+e), unwind_rva=hex(u)) for b,e,u in ranges if b<=rva<e]
            hits.append(dict(instruction_va=hex(base+rva), target_va=hex(base+target),
                             text=targets[target], bytes=data[offset:offset+7].hex(), runtime_function_ranges=owners))
    return dict(source=inventory['source'], sha256=inventory['sha256'],
                method='RIP LEA byte-pattern candidates; instruction boundaries unverified; .pdata ranges are metadata, not proven function ownership',
                candidates=hits)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    result = candidates(args.binary)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(f"Found {len(result['candidates'])} candidates")
