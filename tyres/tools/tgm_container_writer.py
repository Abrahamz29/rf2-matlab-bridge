"""Serialize evidenced modern TGM containers; does not generate solver outputs.

ModMode writer 0x1409a97b0 and word encoder 0x140997ae0, captured-code
provenance in references/rf2-reconstruction/modmode-runtime-capture.json.
"""
from dataclasses import dataclass
import math
from tgm_container_schema import checksum, patch_checksum, native_bytes
from tgm_lookup_extract import encode_star85

PATCH_NAMES = ('MID','LGP','HGP','LCT','HCT','LRS','HRS','NFX','PFX','NFZ','PFZ')


def encoded_lines(key, payload):
    """25 uint32 words per line, matching native encoder's wrap count."""
    if len(payload) % 4:
        raise ValueError('Complete uint32 words required')
    encoded = encode_star85(native_bytes(payload))
    return [key+'='+encoded[i:i+125] for i in range(0,len(encoded),125)] or [key+'=']


def lookup_section(payload, *, nodes, axis_counts):
    if not isinstance(nodes,int) or nodes<2 or len(axis_counts)!=3:
        raise ValueError('Explicit node count and three axis counts required')
    if any(not isinstance(n,int) or n<1 for n in axis_counts):
        raise ValueError('Positive integer axis counts required')
    expected = math.prod(axis_counts)*(nodes+6)*32
    if len(payload)!=expected:
        raise ValueError('Lookup payload does not match declared shape')
    return '\n'.join(['[LookupV2]','Version=1.103',*encoded_lines('P',payload),
                      'Checksum='+str(checksum(payload)),''])+'\n'


@dataclass(frozen=True)
class PatchCase:
    name: str
    r: bytes
    d: bytes


def patch_section(cases, *, nodes, deflection_step):
    """Preserve either accepted v1.103 D shape without resampling values."""
    if not isinstance(nodes,int) or nodes<2:
        raise ValueError('Explicit node count required')
    if not math.isfinite(deflection_step) or deflection_step<=0:
        raise ValueError('Positive finite deflection step required')
    by_name={case.name:case for case in cases}
    if len(by_name)!=len(cases) or any(name not in PATCH_NAMES for name in by_name):
        raise ValueError('Duplicate or unknown patch case')
    if not cases:return ''
    lines=['[PatchV1]','Version=1.103','DeflectionStepSize='+repr(deflection_step)]
    for name in PATCH_NAMES:
        if name not in by_name:continue
        case=by_name[name]
        if len(case.r)!=128 or len(case.d) not in (nodes*12*7*4,nodes*12*13*4):
            raise ValueError('Patch payload does not match v1.103 shape')
        lines.extend([name+':',*encoded_lines('R',case.r),*encoded_lines('D',case.d),
                      f'C=({patch_checksum(case.r)},{patch_checksum(case.d)})'])
    return '\n'.join(lines+[''])+'\n'
