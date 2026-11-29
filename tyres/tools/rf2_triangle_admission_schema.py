"""Decode only active pointers and candidate-pool fields of a late triangle."""
import hashlib
import struct


def decode_admission(meta, raw, candidates):
    phase = meta.get('phase')
    if phase not in ('admission_pre', 'admission_post') or hashlib.sha256(raw).hexdigest()!=meta.get('sha256'):
        raise ValueError('Admission phase/hash')
    if len(raw)<28 or len(raw)>33000 or meta.get('total_bytes')!=len(raw):
        raise ValueError('Admission byte bound')
    capacity,pool,active,list_pointer,unique=struct.unpack_from('<IQIQI',raw)
    expected_ids=list(dict.fromkeys(c['pool_index'] for c in candidates))
    if capacity!=504 or not 0<=active<=capacity or unique!=len(expected_ids) or unique>capacity:
        raise ValueError('Admission count/capacity')
    if meta.get('candidate_ids')!=expected_ids or meta.get('active_count')!=active:
        raise ValueError('Admission candidate identity')
    if len(raw)!=28+active*8+unique*52:
        raise ValueError('Admission exact size')
    if pool<0x10000 or pool+capacity*0x108>=0x800000000000 or pool%8:
        raise ValueError('Contact allocation pointer')
    if active and (list_pointer<0x10000 or list_pointer+active*8>=0x800000000000 or list_pointer%8):
        raise ValueError('Active list pointer')
    pointers=struct.unpack_from(f'<{active}Q',raw,28) if active else ()
    active_ids=[]
    for pointer in pointers:
        delta=pointer-pool
        if delta<0 or delta>=capacity*0x108 or delta%0x108:
            raise ValueError('Active pointer membership')
        active_ids.append(delta//0x108)
    if len(set(active_ids))!=active:
        raise ValueError('Duplicate active pointer')
    rows=[]
    for i,expected in enumerate(expected_ids):
        offset=28+active*8+i*52
        index,active_index=struct.unpack_from('<Hh',raw,offset)
        fields=struct.unpack_from('<6Q',raw,offset+4)
        if index!=expected or not -1<=active_index<active:
            raise ValueError('Candidate field/index bound')
        if active_index>=0 and active_ids[active_index]!=index:
            raise ValueError('Candidate active slot mismatch')
        rows.append(dict(pool_index=index,active_index=active_index,fields_bits=fields))
    return dict(phase=phase,active_pool_indices=active_ids,candidate_records=rows,
                contact_pool_address=pool,active_list_address=list_pointer)


def validate_pair(before, after):
    if before['phase']!='admission_pre' or after['phase']!='admission_post':
        raise ValueError('Admission phase order')
    if before['contact_pool_address']!=after['contact_pool_address']:
        raise ValueError('Contact pool changed')
    ids_before=before['active_pool_indices'];ids_after=after['active_pool_indices']
    if ids_after[:len(ids_before)]!=ids_before:
        raise ValueError('Admission removed/reordered active contact')
    candidates={r['pool_index'] for r in before['candidate_records']}
    if any(i not in candidates for i in ids_after[len(ids_before):]):
        raise ValueError('Noncandidate contact admitted')
    return dict(pre=before,post=after,new_active_pool_indices=ids_after[len(ids_before):])
