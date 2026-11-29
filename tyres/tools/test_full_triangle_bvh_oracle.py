import hashlib
import json
from pathlib import Path
import struct
import tempfile
import unittest

from tyres.reconstruction.runtime_triangle_segment import triangle_segment_candidate
from tyres.tools.capture_full_triangle_bvh import validate_directory
from tyres.tools.compare_native_full_triangle_bvh import compare_records
from tyres.tools.rf2_full_triangle_bvh_schema import decode_full_tree,compact_observation


RUNTIME=0x100000
VERTICES=((0.,0.,0.),(1.,0.,0.),(0.,0.,1.))
SEGMENTS=(((.2,1.,.2),(.2,-1.,.2)),((.3,1.,.3),(.3,-1.,.3)))


def packet(phase,entries,**extra):
    raw=bytearray();ranges=[]
    for address,data,label in entries:
        ranges.append(dict(address=hex(address),offset=len(raw),size=len(data),label=label))
        raw.extend(data)
    meta=dict(phase=phase,runtime=hex(RUNTIME),thread=1,frame='0x200000',ordinal=0,
              primitive='0x700000',ranges=ranges,total_bytes=len(raw),
              sha256=hashlib.sha256(raw).hexdigest(),**extra)
    return meta,bytes(raw)


def fixture():
    root=0x300000;segment_base=0x400000;mapping=0x500000;allocation=0x800000
    header=struct.pack('<QIIQQQ',root,3,0,segment_base,0x600000,mapping)
    nodes=b''.join((struct.pack('<6fII',0.,-1.,0.,1.,1.,1.,0,64),
                    struct.pack('<6fII',0.,-1.,0.,1.,1.,1.,1,0),
                    struct.pack('<6fII',0.,-1.,0.,1.,1.,1.,1,1)))
    segment_bytes=bytearray(504*48)
    for i,(start,end) in enumerate(SEGMENTS):struct.pack_into('<6d',segment_bytes,i*48,*start,*end)
    pool_ids=bytearray(504*2);struct.pack_into('<2H',pool_ids,0,118,125)
    positions=[allocation+j*64+24 for j in range(3)]
    input_entries=[(RUNTIME+0xde8,header,'BVH container'),(root,nodes,'BVH nodes'),
                   (segment_base,segment_bytes,'prepared segments'),(mapping,pool_ids,'segment pool IDs')]
    for i,vertex in enumerate(VERTICES):input_entries.append((positions[i],struct.pack('<3d',*vertex),'triangle vertex '+str(i)))
    inp=packet('full_tree_input',input_entries,triangle_count=1,
               positions=[hex(p) for p in positions],vertex_indices=[0,1,2],
               vertex_allocation=hex(allocation),node_count=3)
    candidates=[triangle_segment_candidate(VERTICES,*SEGMENTS[i],pool_id) for i,pool_id in enumerate((118,125))]
    records=b''.join(struct.pack('<I4x7d',c['pool_index'],c['depth'],*c['point'],*c['normal']) for c in candidates)
    output_entries=[(RUNTIME+0xdb8,struct.pack('<2Q',0x900000,0x900000+len(records)),'candidate vector'),
                    (RUNTIME+0x700,struct.pack('<I',504),'pool count'),(0x900000,records,'candidate records')]
    out=packet('triangle_output',output_entries,record_count=2,triangle_count=1,
               positions=[hex(p) for p in positions],vertex_indices=[0,1,2],
               vertex_allocation=hex(allocation),node_count=3)
    return inp,out


class FullTreeOracleTests(unittest.TestCase):
    def test_fresh_directory_replays_complete_candidate_set(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)
            for phase,(meta,raw) in zip(('full_tree_input','triangle_output'),fixture()):
                (path/(phase+'.bin')).write_bytes(raw)
                (path/(phase+'-ranges.json')).write_text(json.dumps(meta))
            (path/'completion.json').write_text(json.dumps(dict(result='nonempty_triangle',empty_triangles=0)))
            decoded=validate_directory(path,hex(RUNTIME))
            report=compare_records(decoded)
            self.assertEqual((report['status'],report['exact_candidates'],report['exact_fields']),('exact',2,16))
            self.assertEqual(report['traversal']['visited_nodes'],3)
            self.assertNotIn('segments',compact_observation(decoded)['input'])

    def test_tampered_hash_and_pointer_provenance_fail(self):
        inp,_=fixture();meta,raw=inp
        with self.assertRaisesRegex(ValueError,'hash'):
            decode_full_tree(meta,raw[:-1])
        altered=dict(meta);altered['ranges']=[dict(x) for x in meta['ranges']]
        altered['ranges'][2]['address']='0x400008'
        with self.assertRaisesRegex(ValueError,'pointer provenance'):
            decode_full_tree(altered,raw)

    def test_native_output_bit_flip_is_detected(self):
        inp,out=fixture()
        from tyres.tools.capture_late_triangle import decode_epoch
        decoded=dict(result='nonempty_triangle',input=decode_full_tree(*inp),output=decode_epoch(*out))
        decoded['output']['candidates'][0]['normal']=(-0.0,1.,0.)
        self.assertEqual(compare_records(decoded)['first_divergence']['field'],'normal.x')

    def test_byte_budget_rejects_extra_input(self):
        meta,raw=fixture()[0]
        padded=raw+b'\x00'*(90849-len(raw))
        meta['total_bytes']=len(padded);meta['sha256']=hashlib.sha256(padded).hexdigest()
        with self.assertRaisesRegex(ValueError,'byte budget'):
            decode_full_tree(meta,padded)

    def test_exact_2048_node_ceiling_is_admitted(self):
        meta,raw=fixture()[0]
        extra=bytes((2048-3)*32)
        expanded=bytearray(raw[:40+3*32]+extra+raw[40+3*32:])
        struct.pack_into('<I',expanded,8,2048)
        meta['node_count']=2048;meta['total_bytes']=len(expanded)
        for row in meta['ranges'][2:]:row['offset']+=len(extra)
        meta['ranges'][1]['size']=2048*32
        meta['sha256']=hashlib.sha256(expanded).hexdigest()
        self.assertEqual(len(expanded),90848)
        self.assertEqual(decode_full_tree(meta,bytes(expanded))['node_count'],2048)


if __name__=='__main__':unittest.main()
