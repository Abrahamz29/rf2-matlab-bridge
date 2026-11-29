"""Pure offline admission checks for bounded native Fx matrix capture inputs."""
import hashlib
from pathlib import Path
try:
    from .prepare_qsa_fx_capture import POINTS, PREFERRED_BASE
except ImportError:
    from prepare_qsa_fx_capture import POINTS, PREFERRED_BASE

TEXT_SHA256='898974211881c8ec55aed4bb391bab6909b9fcb820a9d34f87865dd409474486'
TEXT_SIZE=13649134
TEXT_RVA=0x1000


def expected_signatures(text_path):
    """Hash-admit retained decrypted .text; return bounded 16-byte hook windows."""
    raw=Path(text_path).read_bytes()
    if len(raw)!=TEXT_SIZE or hashlib.sha256(raw).hexdigest()!=TEXT_SHA256:
        raise ValueError('Retained code image identity mismatch')
    result={}
    for name,va,_ in POINTS:
        offset=va-PREFERRED_BASE-TEXT_RVA
        if offset<0 or offset+16>len(raw):raise ValueError('Hook outside code image')
        result[name]={'rva':va-PREFERRED_BASE,'size':16,'hex':raw[offset:offset+16].hex()}
    return result


def validate_code_windows(observed, expected):
    """Observed bytes must be pre-hook bytes, supplied by an external recorder."""
    if set(observed)!=set(expected):raise ValueError('Missing or extra code windows')
    for name,spec in expected.items():
        if not isinstance(observed[name],bytes) or observed[name]!=bytes.fromhex(spec['hex']):
            raise ValueError('Code window differs: '+name)
    return True


def validate_lookup_record(*,allocation_start,allocation_end,nodes,counts,indices,
                           record_pointer,record_double_offset):
    """Validate RDI+8*R14 against an exact admitted LookupV2 allocation.

    counts/indices are P,T,R order; allocation bounds must be independently
    admitted by the caller, not manufactured from the candidate record pointer.
    """
    values=(allocation_start,allocation_end,nodes,record_pointer,record_double_offset,*counts,*indices)
    if len(counts)!=3 or len(indices)!=3 or any(type(v) is not int for v in values):
        raise ValueError('Integer P/T/R dimensions, indices and addresses required')
    if not 1<=nodes<=4096 or any(not 1<=n<=4096 for n in counts):
        raise ValueError('Offline node/axis ceiling exceeded')
    if any(not 0<=i<n for i,n in zip(indices,counts)):raise ValueError('Grid index outside axis')
    stride=(nodes+6)*32
    size=counts[0]*counts[1]*counts[2]*stride
    if size>1<<30:raise ValueError('Offline allocation ceiling exceeded')
    if not (0x10000<=allocation_start<allocation_end<0x0000800000000000) or allocation_start%8:
        raise ValueError('Invalid canonical aligned allocation')
    if allocation_end-allocation_start!=size:raise ValueError('Allocation length differs from exact grid size')
    index=(indices[0]*counts[1]+indices[1])*counts[2]+indices[2]
    offset=index*stride
    if record_double_offset!=offset//8 or record_pointer!=allocation_start+offset:
        raise ValueError('Native record pointer/offset differs from selected grid point')
    if record_pointer+stride>allocation_end:raise ValueError('Record outside allocation')
    return {'record_index':index,'record_stride':stride,'record_pointer':record_pointer,
            'baseline_range':(record_pointer+24,16),'inverse_header_range':(record_pointer+96,96)}


def validate_fx_events(events):
    """Admit one recorded Fx evaluation; does not authenticate recorder metadata.

    Each event carries name, invocation, thread, qsa and test_id. Solver returns
    additionally carry column/status. No incomplete or interleaved run is admitted.
    """
    names=['entry','completion_passed','fx_center_returned','fx_rotation_returned',
           'fx_matrix_written']+['solve_returned']*6+['header_written']
    if len(events)!=len(names) or [e.get('name') for e in events]!=names:
        raise ValueError('Incomplete or reordered Fx evaluation')
    first=events[0]
    for key in ('invocation','thread','qsa'):
        if type(first.get(key)) is not int or first[key]<=0:
            raise ValueError('Positive integer invocation/thread/QSA required')
    for event in events:
        if any(event.get(key)!=first[key] for key in ('invocation','thread','qsa')):
            raise ValueError('Mixed invocation/thread/QSA')
        if type(event.get('test_id')) is not int or event['test_id']!=1:
            raise ValueError('Only native Fx test1 admitted')
    for column,event in enumerate(events[5:11]):
        if type(event.get('column')) is not int or event['column']!=column:
            raise ValueError('Six ordered inverse columns required')
        if type(event.get('status')) is not int or event['status']!=0:
            raise ValueError('Failed native solve; header not admitted as inverse')
    return dict(invocation=first['invocation'],thread=first['thread'],qsa=first['qsa'],
                test_id=1,successful_solves=6)


def compare_fx_algebra(*,events,total_mass,baseline_header,center,rotation,matrix,final_header):
    """Compare prepared native Fx measurements using exact float64 bit patterns.

    Event/range/code provenance must be established separately. Full headers are
    required so writes outside12..23 cannot be silently accepted.
    """
    import math
    import struct
    from tyres.reconstruction.qsa_compliance import initial_compliance,invert_compliance
    admission=validate_fx_events(events)
    def finite(values,count,label):
        if len(values)!=count or any(type(x) not in (int,float) or not math.isfinite(x) for x in values):
            raise ValueError('Invalid '+label)
        return tuple(float(x) for x in values)
    before=finite(baseline_header,24,'baseline header')
    after=finite(final_header,24,'final header')
    c=finite(center,3,'center');r=finite(rotation,3,'rotation')
    captured=finite(matrix,36,'row-major matrix')
    if type(total_mass) not in (int,float) or not math.isfinite(total_mass) or total_mass<=0:
        raise ValueError('Positive finite total mass required')
    force=total_mass*40.0
    if not math.isfinite(force) or force==0:raise ValueError('Invalid force amplitude')
    expected=initial_compliance()
    expected[0][0]=(c[0]-before[3])*(1.0/force)
    expected[0][3]=(r[0]-before[4])*(1.0/force)
    if not all(math.isfinite(x) for row in expected for x in row):raise ValueError('Nonfinite derived matrix')
    reduction=invert_compliance(expected)
    def mismatch(actual,wanted):
        return [i for i,(a,b) in enumerate(zip(actual,wanted)) if struct.pack('<d',a)!=struct.pack('<d',b)]
    matrix_errors=mismatch(captured,[x for row in expected for x in row])
    unchanged_errors=mismatch(after[:12],before[:12])
    inverse_errors=None if reduction['status']!='solved' else mismatch(after[12:],reduction['header12_23'])
    return dict(admission=admission,force_amplitude=force,matrix_mismatch_indices=matrix_errors,
                unchanged_header_mismatch_indices=unchanged_errors,inverse_header_mismatch_indices=inverse_errors,
                reduction_status=reduction['status'],
                exact=(not matrix_errors and not unchanged_errors and inverse_errors==[]),
                scope='Fx intermediate algebra only; not full matrix, QSA trajectory or physical validation')
