"""Binary-evidenced TGM containers for Dedicated 1.1.3.4; physical fields unnamed."""
import argparse
import json
import struct
from pathlib import Path
from tgm_lookup_extract import parse_sections, split_assignment, decode_star85, decode_lookup_v2, decode_lookup_data, parse_qsa_axes, grid_size

EVIDENCE = {'binary_sha256': '694a10e444e20a51f10c125c3cdd744c0c68426b1746ba992a013590e6099b66', 'reader': '0x1404f6300', 'decoder': '0x1404f93a0', 'checksum': '0x1400943f0', 'bundle': 'tyres/output/reconstruction/dedicated-reader-evidence.json'}


def native_bytes(transport):
    if len(transport) % 4:
        raise ValueError('Incomplete uint32 transport word')
    return b''.join(transport[i:i+4][::-1] for i in range(0,len(transport),4))


def checksum(payload):
    if len(payload) % 2:
        raise ValueError('Incomplete uint16 checksum word')
    weight, accumulator = 0x3b91, 0
    for value, in struct.iter_unpack('<H',payload):
        accumulator = (accumulator + value * weight) & 0xffffffff
        weight = (weight + 13) & 0x7fff
        if weight < 13:
            weight += 13
    return accumulator if accumulator < 0x80000000 else accumulator - 0x100000000


def patch_checksum(payload):
    """ModMode0x140997ae0; caller0x1409a97b0 writes C=(R,D)."""
    if len(payload)%2:raise ValueError('Incomplete uint16 patch checksum word')
    weight,accumulator=0x1e95,0x213
    for value, in struct.iter_unpack('<H',payload):
        accumulator=(accumulator+value*weight)&0xffffffff
        weight=(weight+0x11)&0x7fff
        if weight<0x11:weight+=0x11
    return accumulator if accumulator<0x80000000 else accumulator-0x100000000


def patch_d_samples(words, nodes, version):
    """Stored D section samples per profile-node/depth row, if supported.

    ModMode 0x1409a6550 expands seven-sample v1.103 input to thirteen on
    load. Its 0x1409a97b0 writer emits the working thirteen-sample vector
    without changing the v1.103 tag, so both shapes are valid for that tag.
    """
    if nodes < 1:
        raise ValueError('Positive profile-node count required')
    if version == '1.103' and words == nodes * 12 * 7:
        return 7
    if words == nodes * 12 * 13:
        return 13
    return None


def compact_legacy(payload, nodes, points, version):
    stride = nodes*320+192
    if len(payload) != points*stride:
        raise ValueError('Legacy length does not match declared grid and NumNodes')
    out=bytearray()
    for point in range(points):
        record=payload[point*stride:(point+1)*stride]
        header=bytearray(record[:192])
        if version < 1.102:
            header[72:96]=bytes(24)
        out.extend(header)
        for node in range(nodes):
            out.extend(record[192+node*320:192+node*320+32])
    return bytes(out)


def inspect(path):
    sections=parse_sections(path.read_text(encoding='utf-8',errors='replace'))
    qsa=sections.get('QuasiStaticAnalysis',[])
    nodes=int(next(value for line in qsa for key,value in [split_assignment(line)] if key=='NumNodes'))
    axes=parse_qsa_axes(qsa)
    if not all(axes.values()):
        raise ValueError('Missing QSA axes')
    points=grid_size(axes)
    kind='LookupV2' if 'LookupV2' in sections else 'LookupData'
    info=(decode_lookup_v2 if kind=='LookupV2' else decode_lookup_data)(sections[kind])
    payload=native_bytes(info['payload'])
    expected=points*(nodes*32+192 if kind=='LookupV2' else nodes*320+192)
    valid=len(payload)==expected
    compact=(payload if kind=='LookupV2' else compact_legacy(payload,nodes,points,float(info['version'] or 1.104))) if valid else None
    computed=checksum(payload) if kind=='LookupV2' else checksum(compact) if compact is not None else None
    result={'source':str(path.resolve()),'evidence':EVIDENCE,'lookup':{'format':kind,'nodes':nodes,'grid_points':points,'actual_bytes':len(payload),'expected_bytes':expected,'length_matches':valid,'axis_order':'GaugePressure -> CarcassTemperature -> RotationSquared','checksum_stored':info['checksum'],'checksum_computed':computed,'checksum_matches':info['checksum']==computed if info['checksum'] is not None and computed is not None else None,'checksum_scope':'compact record stream' if kind=='LookupData' else 'stored record stream','records':[]},'patch_cases':[]}
    if valid:
        stride=192+nodes*32
        for i in range(points):
            record=compact[i*stride:(i+1)*stride]
            result['lookup']['records'].append({'record_index':i,'compact_byte_offset':i*stride,'source_byte_offset':i*(stride if kind=='LookupV2' else nodes*320+192),'header_f64':list(struct.unpack('<24d',record[:192])),'node_f64x4':[list(struct.unpack_from('<4d',record,192+j*32)) for j in range(nodes)]})
    patch_version=next((value for line in sections.get('PatchV1',[]) for key,value in [split_assignment(line)] if key=='Version'),None)
    result['patch_version']=patch_version
    current=None
    for line in sections.get('PatchV1',[]):
        stripped=line.strip()
        if stripped.endswith(':') and '=' not in stripped:
            current={'name':stripped[:-1],'R':'','D':'','checksums_text':None}
            result['patch_cases'].append(current)
        elif current is not None:
            key,value=split_assignment(line)
            if key in ['R','D']: current[key]+=value
            elif key=='C': current['checksums_text']=value
    for case in result['patch_cases']:
        r=native_bytes(decode_star85(case.pop('R')))
        d=native_bytes(decode_star85(case.pop('D')))
        samples=patch_d_samples(len(d)//4,nodes,patch_version) if len(d)%4==0 else None
        case.update({'r_bytes':len(r),'r_expected_bytes':128,'r_f64':list(struct.unpack('<16d',r)) if len(r)==128 else None,'d_words':len(d)//4,'d_samples_per_row':samples,'d_expected_words':nodes*12*samples if samples is not None else None,'d_allowed_words':[nodes*12*13]+([nodes*12*7] if patch_version=='1.103' else []),'d_length_matches':samples is not None,'d_runtime_words':nodes*156,'r_checksum_computed':patch_checksum(r),'d_checksum_computed':patch_checksum(d),'checksum_status':'computed from ModMode writer0x140997ae0'})
        stored=case['checksums_text']
        if stored is not None:
            import re
            match=re.fullmatch(r'\(\s*([+-]?\d+)\s*,\s*([+-]?\d+)\s*\)',stored)
            if match is None:raise ValueError('Malformed Patch C pair')
            case['checksum_stored']=[int(match.group(1)),int(match.group(2))]
            case['checksum_matches']=case['checksum_stored']==[case['r_checksum_computed'],case['d_checksum_computed']]
        else:
            case['checksum_stored']=None;case['checksum_matches']=None
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('tgm',type=Path)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    result=inspect(args.tgm)
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(result,indent=2,allow_nan=False),encoding='utf-8')

if __name__=='__main__': main()
